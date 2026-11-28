"""Fetch index candidates and verify balances at one finalized VeChainThor block."""
import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

B = '0x5ef79995fe8a89e0812330e4378eb2660cede699'
V = '0x76ca782b59c74d088c7d2cce2f211bc00836c602'
TOKENS = (B, V)
ZERO = '0x' + '0'*40
GRAPH = 'https://graph.vet/subgraphs/name/vebetter/dao'
NODE = os.environ.get('THOR_URL','https://mainnet.vechain.org').rstrip('/')
UNIT = 10**18
BENCH = 2540000*UNIT
CACHE = Path(os.environ.get('WHALE_CACHE',tempfile.gettempdir()+'/whale-cache'))
LABELS = {
 '0xd5903bcc66e439c753e525f8af2fec7be2429593': ('VeBetter Treasury','DAO-Treasury'),
 '0xdf94739bd169c84fe6478d8420bb807f1f47b135': ('VeBetter Emissions','DAO'),
 '0x1c65c25fabe2fc1bcb82f253fa0c916a322f777c': ('VeBetter B3TRGovernor','DAO-Governance'),
 '0x838a33af756a6366f93e201423e1425f67ec0fa7': ('VeBetter VoterRewards','Rewards'),
 '0x6bee7ddab6c99d5b2af0554eaea484ce18f52631': ('VeBetter X2EarnRewardsPool','Rewards'),
 V: ('VOT3','Tokenvertrag'), B: ('B3TR','Tokenvertrag'),
}
def request(url, body=None, immutable=False):
    data=json.dumps(body,separators=(',',':')) if body is not None else None
    key=hashlib.sha256((url+str(data)).encode()).hexdigest()
    path=CACHE/key
    if immutable and path.exists(): return json.loads(path.read_bytes())
    cmd=['curl','--silent','--show-error','--fail','--max-time','115','-H','Content-Type: application/json']
    if data is not None: cmd+=['--data-binary','@-']
    for attempt in range(3):
        try:
            raw=subprocess.check_output(cmd+[url],input=data.encode() if data else None)
            value=json.loads(raw)
            if isinstance(value,dict) and value.get('errors'): raise ValueError(str(value['errors'])[:360])
            if immutable:
                CACHE.mkdir(parents=True,exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=CACHE,delete=False) as f: f.write(raw)
                os.replace(f.name,path)
            return value
        except (subprocess.SubprocessError,ValueError) as exc:
            if attempt==2: raise
            print('Retry',url.split('?')[0],str(exc)[:100],flush=True)
            time.sleep(2**attempt)
def parallel(fn,items,workers=5):
    with concurrent.futures.ThreadPoolExecutor(workers) as pool: return list(pool.map(fn,items))
def graph(query,pinned=False):
    return request(GRAPH,{'query':query},pinned)['data']
def meta(block=''):
    return graph('{_meta'+block+'{block{number hash} hasIndexingErrors}}',bool(block))['_meta']
def choose():
    h,m=parallel(lambda fn:fn(),[lambda:request(NODE+'/blocks/finalized'),lambda:meta()])
    if m['hasIndexingErrors']: raise ValueError('Indexing error')
    n=min(h['number'],m['block']['number'])
    if n!=h['number']: h=request(NODE+'/blocks/'+str(n))
    proof=meta('(block:{hash:"'+h['id']+'"})')
    if proof['hasIndexingErrors'] or proof['block']['hash'] not in (None,h['id']) or proof['block']['number']!=n: raise ValueError('Block mismatch')
    if not -90<=time.time()-h['timestamp']<=6*3600: raise ValueError('Stale block')
    return h
def listed(args):
    token,block,depth=args
    rows=[]
    for skip in range(0,depth,1000):
        size=min(1000,depth-skip)
        query=('{erc20Contract(id:"%s",block:{number:%d}){symbol balances(first:%d,skip:%d,'
               'where:{account_not:null},orderBy:valueExact,orderDirection:desc){account{id} valueExact}}}')%(token,block,size,skip)
        page=graph(query,True)['erc20Contract']['balances']
        rows.extend((r['account']['id'].lower(),int(r['valueExact'])) for r in page)
        if len(page)<size: break
    if len(dict(rows))!=len(rows) or any(not re.fullmatch('0x[0-9a-f]{40}',a) or v<0 for a,v in rows) or any(b[1]>a[1] for a,b in zip(rows,rows[1:])): raise ValueError('Malformed holder page')
    return dict(rows),rows[-1][1] if len(rows)==depth else 0
def call_batch(pair):
    revision,calls=pair
    clauses=[{'to':token,'data':selector} for token,selector in calls]
    r=request(NODE+'/accounts/*?revision='+revision,{'clauses':clauses},True)
    if len(r)!=len(clauses) or any(x['reverted'] or x.get('vmError') or not re.fullmatch('0x[0-9a-fA-F]{64}',x['data']) for x in r): raise ValueError('Invalid contract call')
    return [int(x['data'],16) for x in r]
def chain_balances(h,addresses):
    calls=[(token,'0x70a08231'+a[2:].zfill(64)) for a in addresses for token in TOKENS]
    jobs=[(h['id'],calls[i:i+90]) for i in range(0,len(calls),90)]
    vals=[v for part in parallel(call_batch,jobs,6) for v in part]
    return {a:vals[i*2:i*2+2] for i,a in enumerate(addresses)}
def build(h,k):
    # Separate rankings provide upper bounds only. Complete both balances on-chain.
    depth=max(80,k); balances={}
    while depth<=16000:
        lists=parallel(listed,[(t,h['number'],depth) for t in TOKENS],2)
        addresses=sorted(({V}|set(lists[0][0])|set(lists[1][0]))-{ZERO})
        new=[a for a in addresses if a not in balances]
        print('Verifying',len(new),'addresses, depth',depth,flush=True)
        balances.update(chain_balances(h,new))
        for i,(ranked,cutoff) in enumerate(lists):
            for a in addresses:
                v=balances[a][i]
                if (a in ranked and v!=ranked[a]) or (a not in ranked and v>cutoff): raise ValueError('Index differs from contract '+a)
        supplies=call_batch((h['id'],[(t,'0x18160ddd') for t in TOKENS]))
        if balances[V][0]<supplies[1]: raise ValueError('Insufficient backing')
        # Preserve any surplus B3TR, and VOT3 held by the wrapper itself.
        ordered=sorted(((a,b,v,b+v-(supplies[1] if a==V else 0)) for a,(b,v) in balances.items()),key=lambda r:(-r[3],r[0]))
        ceiling=sum(c for _,c in lists)
        if len(ordered)>=k and ordered[k-1][3]>ceiling and BENCH>ceiling:
            break
        depth*=2
    else: raise ValueError('Cannot certify cutoff')
    def row(r,i):
        a,b,v,total=r
        return dict(rank=i,address=a,b3tr_raw=str(b),vot3_raw=str(v),combined_raw=str(total),label=LABELS.get(a,('Unbekannt','Unbekannt'))[0],category=LABELS.get(a,('Unbekannt','Unbekannt'))[1])
    return dict(schema=1,block=h['number'],block_id=h['id'],timestamp=dt.datetime.fromtimestamp(h['timestamp'],dt.timezone.utc).isoformat(),source=GRAPH+' + '+NODE,quality='Blockgebundener Index, balanceOf on-chain, strikte Rangschranke',decimals=18,rows=[row(r,i) for i,r in enumerate(ordered[:k],1)],benchmark_rank=1+sum(r[3]>BENCH for r in ordered),supply_raw=str(supplies[0]),backing_raw=str(supplies[1]),unseen_upper_bound_raw=str(ceiling),depth=depth,candidates=len(balances))
if __name__=='__main__':
    import publish
    parser=argparse.ArgumentParser()
    parser.add_argument('--top',type=int,default=1000,choices=[50,100,1000])
    args=parser.parse_args()
    h=choose()
    print('Finalized and indexed',h['number'],flush=True)
    publish.save(build(h,args.top))
