import datetime as dt
import json
from pathlib import Path
from collections import defaultdict
import collector as c
import events
VOTER='0x838a33af756a6366f93e201423e1425f67ec0fa7'
POOL='0x6bee7ddab6c99d5b2af0554eaea484ce18f52631'
EXCHANGES={'0x9a107a75cff525b033a3e53cadafe3d193b570ec':'MEXC','0xf89d7b9c864f589bbf53a82105107622b35eaa40':'Bybit','0xab09dc129949ce099bbff61680771d9e99809b41':'Bitmart'}
DEX={'0xe4a763c9e9dc998d410ab998f994aa3a0c293e58','0xc6de3b8e4a9bf4a6756e60f5cb6705cb7d3c1649','0x654502e86bcd153f074fe534c817eb62fc7ef4c1','0x02bd3b2af4947feff5511ae343ec709e409803ad'}
SIG={v:k.split('(')[0] for k,v in json.loads(Path(__file__).with_name('signatures.json').read_text()).items()}
def block_at(n,stamp):
    # Ten-second nominal blocks, followed by exact bracketing across missed slots.
    h=c.request(c.NODE+'/blocks/'+str(n))
    while not 0<=stamp-h['timestamp']<10:
        delta=(stamp-h['timestamp'])//10
        other=c.request(c.NODE+'/blocks/'+str(max(0,h['number']+delta)))
        if other['number']>h['number'] and other['timestamp']>stamp and h['timestamp']<=stamp:
            lo,hi=h['number'],other['number']
            while hi-lo>1:
                mid=(lo+hi)//2; b=c.request(c.NODE+'/blocks/'+str(mid))
                if b['timestamp']<=stamp:lo=mid
                else:hi=mid
            return c.request(c.NODE+'/blocks/'+str(lo))
        h=other
    return h
def metric(s,k):
    if len(s['rows'])<k:return None
    return sum(int(r['combined_raw']) for r in s['rows'][:k])*100/int(s['supply_raw'])
def changes(s,days,history):
    stamp=int(dt.datetime.fromisoformat(s['timestamp']).timestamp())
    target=stamp-days*86400
    gap=lambda x:abs(dt.datetime.fromisoformat(x['timestamp']).timestamp()-target)
    old=min((x for x in history if gap(x)<=7200),key=gap,default=None)
    if old:
        h={'number':old['block'],'id':old['block_id'],'timestamp':int(dt.datetime.fromisoformat(old['timestamp']).timestamp())}
    else:h=block_at(s['block']-days*8640,target)
    new={r['address']:int(r['combined_raw']) for r in s['rows']}
    oldrows={r['address']:int(r['combined_raw']) for r in old['rows']} if old else {}
    # Include entrants AND exits; absent from the list never means zero.
    prior=dict(oldrows)
    for a,(b,v) in c.chain_balances(h,sorted(new.keys()-prior.keys())).items():
        if a==c.V:b-=c.call_batch((h['id'],[(c.V,'0x18160ddd')]))[0]
        prior[a]=b+v
    for a,(b,v) in c.chain_balances({'id':s['block_id']},sorted(prior.keys()-new.keys())).items():
        new[a]=b+v-(int(s['backing_raw']) if a==c.V else 0)
    deltas={a:str(new[a]-prior[a]) for a in new}
    order=sorted(deltas,key=lambda a:(int(deltas[a]),a))
    rankings={}
    if old:
        for k in (50,100,1000):
            if k>min(len(old['rows']),len(s['rows'])):continue
            prev={r['address'] for r in old['rows'][:k]};now={r['address'] for r in s['rows'][:k]}
            rankings[str(k)]={'entries':sorted(now-prev),'exits':sorted(prev-now),'concentration_delta_pp':metric(s,k)-metric(old,k)}
    return dict(days=days,block=h['number'],timestamp=dt.datetime.fromtimestamp(h['timestamp'],dt.timezone.utc).isoformat(),scope='Vereinigung beider Ranglisten' if old else 'Heutige Top-Adressen; historische Rangliste fehlt',gainers=[a for a in reversed(order) if int(deltas[a])>0][:10],decliners=[a for a in order if int(deltas[a])<0][:10],changes_raw=deltas,rank_changes=rankings,benchmark_rank_prior=old['benchmark_rank'] if old else None)
def classify(e):
    n,idx,t,src,dst,amount,tx,clause=e
    receipt=c.request(c.NODE+'/transactions/'+tx+'/receipt',immutable=True)
    if receipt['reverted'] or receipt['meta']['blockNumber']!=n:raise ValueError('Receipt mismatch')
    logs=receipt['outputs'][clause]['events']
    def legs():
        for x in logs:
            topic=x['topics']
            if len(topic)==3 and topic[0]==events.TRANSFER:
                yield (x['address'].lower(),'0x'+topic[1][-40:].lower(),'0x'+topic[2][-40:].lower(),int(x['data'],16))
    transfers=list(legs())
    if (t,src,dst,amount) not in transfers:raise ValueError('Transfer absent in receipt')
    kind='Token-Transfer';detail='Wirtschaftlicher Zweck unbekannt'
    if t==c.B and ((dst==c.V and (c.V,c.ZERO,src,amount) in transfers) or (src==c.V and (c.V,dst,c.ZERO,amount) in transfers)):
        kind='B3TR/VOT3-Konversion';detail='Deckung und Mint/Burn in derselben Clause'
    elif t==c.V and ((src==c.ZERO and (c.B,dst,c.V,amount) in transfers) or (dst==c.ZERO and (c.B,c.V,src,amount) in transfers)):
        kind='B3TR/VOT3-Konversion';detail='Mint/Burn und Deckung in derselben Clause'
    elif src in EXCHANGES or dst in EXCHANGES:
        kind='Börsentransfer' if src in EXCHANGES and dst in EXCHANGES else ('Börseneinzahlung' if dst in EXCHANGES else 'Börsenauszahlung')
        detail=EXCHANGES.get(src,EXCHANGES.get(dst))+' (öffentliches VeChainStats-Label)'
    elif any(c.LABELS.get(a,('',''))[1].startswith('DAO') for a in (src,dst)):
        kind='DAO-/Treasury-Transfer';detail='Bekannter DAO-Vertrag beteiligt'
    for x in logs:
        ts=x['topics'];em=x['address'].lower()
        if not ts:continue
        sig=SIG.get(ts[0])
        if t==c.B and em==src==VOTER and sig in ('RewardClaimed','RewardClaimedV2') and len(ts)>2 and '0x'+ts[2][-40:]==dst and int(x['data'][2:66],16)==amount:
            kind='Vote2Earn-Reward';detail=sig
        if t==c.B and em==src==POOL and sig=='RewardDistributed' and len(ts)>2 and any('0x'+z[-40:]==dst for z in ts[2:]) and int(x['data'][2:66],16)==amount:
            kind='Sonstiger Reward';detail=sig
        if em in DEX and em in (src,dst):
            if sig=='Swap':
                trader=dst if em==src else src
                counter=any(token!=t and ((fr==trader and to==em) if em==src else (fr==em and to==trader)) for token,fr,to,_ in transfers)
                kind=('DEX-Kauf' if em==src else 'DEX-Verkauf') if counter else 'DEX-Swap (Poolseite)'
                detail='Swap-Event und '+('Gegenleistung derselben Adresse' if counter else 'Tokenbewegung am gelabelten Pool')
            elif sig in ('Mint','Burn'):
                kind='Liquiditätsbewegung';detail=sig+' am gelabelten Pool'
    return dict(block=n,log_index=idx,clause=clause,token='B3TR' if t==c.B else 'VOT3',sender=src,recipient=dst,amount_raw=str(amount),tx=tx,kind=kind,evidence=detail)
def activity(s,previous_block):
    logs=events.between(previous_block+1,s['block'])
    whales={r['address'] for r in s['rows']}
    largest=sorted((e for e in logs if e[3] in whales or e[4] in whales),key=lambda e:(-e[5],e[0],e[1]))[:20]
    return {'event_count':len(logs),'scope':'20 größte Transfer-Logs mit Beteiligung heutiger Top-Adressen; eine Transaktion kann mehrere Logs enthalten','movements':c.parallel(classify,largest,4)}
