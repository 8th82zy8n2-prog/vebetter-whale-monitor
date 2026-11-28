"""Certify the candidate cutoff against two public token-rank witnesses."""
import json
import os
import time
from decimal import Decimal,localcontext
from collections import defaultdict
import datetime as dt
import collector as c
import richlist
import events
def units(v):
    with localcontext() as ctx:
        ctx.prec=90
        n=Decimal(v)*c.UNIT
        if n!=int(n) or n<0:raise ValueError('Invalid amount')
        return int(n)
def head(revision='best'):
    return c.request(c.NODE+'/blocks/'+revision+'?monitor='+str(int(time.time()//10)))
def live_inputs():
    tok=richlist.session()
    pages=c.parallel(lambda kp:richlist.fetch(tok,*kp),[(k,p) for k in ('b3tr','vot3') for p in range(1,21)],4)
    return pages
def certify(h,pages,upper,top=1000):
    if not h.get('isTrunk') or not h.get('isFinalized') or not upper.get('isTrunk') : raise ValueError('Finalized anchor and canonical observation block required')
    if upper['timestamp']<max(p['meta']['timestamp'] for p in pages) or h['number']>=upper['number']:raise ValueError('Observation not bracketed')
    if min(p['meta']['timestamp'] for p in pages)<h['timestamp']:raise ValueError('Observation predates anchor')
    logs=events.between(h['number']+1,upper['number'])
    # Include every touched address: every remaining unobserved balance is constant.
    touched={a for e in logs for a in e[3:5]}-{c.ZERO}
    labels={};addresses=touched|{c.V}
    for p in pages:
        for r in p['values']:
            a=r['address'].lower()
            if not c.re.fullmatch('0x[0-9a-f]{40}',a):raise ValueError('Address')
            addresses.add(a)
            if r.get('alias') or r.get('contract'):labels[a]=(r.get('alias') or 'Unbekannt','Smart Contract' if r.get('contract') else 'Unbekannt')
    balances=c.chain_balances(h,sorted(addresses-{c.ZERO}))
    supplies=c.call_batch((h['id'],[(t,'0x18160ddd') for t in c.TOKENS]))
    if balances[c.V][0]<supplies[1]:raise ValueError('Backing deficit')
    running={a:v.copy() for a,v in balances.items()}
    minima={a:v.copy() for a,v in balances.items()}
    maxima={a:v.copy() for a,v in balances.items()}
    for _,_,t,src,dst,value,_,_ in logs:
        i=c.TOKENS.index(t)
        for a,d in ((src,-value),(dst,value)):
            if a==c.ZERO:continue
            running[a][i]+=d
            if running[a][i]<0:raise ValueError('Invalid event replay')
            minima[a][i]=min(minima[a][i],running[a][i])
            maxima[a][i]=max(maxima[a][i],running[a][i])
    # Reconcile every replayed balance against an independent state read.
    end=c.chain_balances(upper,sorted(touched))
    if any(end[a]!=running[a] for a in end):raise ValueError('Transfer replay differs from block state')
    bounds=[]
    for i,name in enumerate(('b3tr','vot3')):
        # Validate all public page balances fall within the observed on-chain envelope.
        subset=[p for p in pages if p['token']==name]
        if sorted(p['meta']['page'] for p in subset)!=list(range(1,21)):raise ValueError('Missing page')
        for p in subset:
            for r in p['values']:
                a=r['address'].lower();v=units(r['balance'])
                if not minima[a][i]<=v<=maxima[a][i]:raise ValueError('Outside time envelope '+name+' '+a)
        witnesses=[]
        for p in subset:
            for r in p['values']:
                n=int(r['rank']);v=units(r['balance'])
                witnesses.append((v,n,r['address'].lower(),p['meta']['timestamp']))
        for v,n,a,stamp in sorted(witnesses):
            # The witness itself may tie with peers. Use strict comparisons.
            if sum(m[i]>v for m in minima.values())==n-1:
                bounds.append(dict(token=name,rank=n,address=a,raw=str(v),reported_at=stamp));break
        else:raise ValueError('No rank witness')
    limit=sum(int(b['raw']) for b in bounds)
    ordered=sorted(((a,b,v,b+v-(supplies[1] if a==c.V else 0)) for a,(b,v) in balances.items()),key=lambda r:(-r[3],r[0]))
    if len(ordered)<top or ordered[top-1][3]<=limit or c.BENCH<=limit:raise ValueError('Insufficient rank proof')
    rows=[]
    for rank,(a,b,v,total) in enumerate(ordered[:top],1):
        label,category=c.LABELS.get(a,labels.get(a,('Unbekannt','Unbekannt')))
        rows.append(dict(rank=rank,address=a,b3tr_raw=str(b),vot3_raw=str(v),combined_raw=str(total),label=label,category=category))
    current=c.request(c.NODE+'/blocks/'+str(upper['number'])+'?confirm='+str(int(time.time()//60)))
    if not current or current['id']!=upper['id'] or not current['isTrunk']:raise ValueError('Observation chain changed')
    return dict(proof={'anchor':h,'end':upper,'pages':pages},schema=1,block=h['number'],block_id=h['id'],timestamp=dt.datetime.fromtimestamp(h['timestamp'],dt.timezone.utc).isoformat(),source=richlist.ROOT+'/rich-list/ + '+c.NODE,quality='On-chain verifiziert; Rangschranke aus öffentlichem Index und Transfer-Abgleich',decimals=18,rows=rows,benchmark_rank=1+sum(r[3]>c.BENCH for r in ordered),supply_raw=str(supplies[0]),backing_raw=str(supplies[1]),unseen_upper_bound_raw=str(limit),witnesses=bounds,observation_end=upper['id'],event_count=len(logs),candidates=len(balances))
def live():
    pages=live_inputs()
    first=min(p['meta']['timestamp'] for p in pages);last=max(p['meta']['timestamp'] for p in pages)
    if time.time()-first>3600:raise ValueError('Stale ranking source')
    upper=head()
    for _ in range(25):
        if upper['timestamp']>=last:break
        time.sleep(30);upper=head()
    if upper['timestamp']<last:raise ValueError('Finality delayed')
    # Include a 90-minute lookback to account for upstream index refresh lag.
    n=upper['number']-max(1,(upper['timestamp']-first+5400)//10)
    n=min(n,head('finalized')['number'])
    h=c.request(c.NODE+'/blocks/'+str(n))
    if h['timestamp']>first-4800 or not h.get('isTrunk'):raise ValueError('Invalid anchor')
    return certify(h,pages,upper)
