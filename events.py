from collections import defaultdict
import collector as c
TRANSFER='0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
def fetch_range(pair):
    lo,hi=pair
    body={'range':{'unit':'block','from':lo,'to':hi},'criteriaSet':[{'address':t,'topic0':TRANSFER} for t in c.TOKENS],'order':'asc','options':{'offset':0,'limit':1000,'includeIndexes':True}}
    out=[]
    while True:
        page=c.request(c.NODE+'/logs/event',body,True)
        if not isinstance(page,list) or len(page)>1000:raise ValueError('Malformed event page')
        for e in page:
            m=e['meta']
            if not lo<=m['blockNumber']<=hi or e['address'].lower() not in c.TOKENS or len(e['topics'])!=3 or e['topics'][0]!=TRANSFER: raise ValueError('Unexpected event')
            out.append((m['blockNumber'],m['logIndex'],e['address'].lower(),'0x'+e['topics'][1][-40:].lower(),'0x'+e['topics'][2][-40:].lower(),int(e['data'],16),m['txID'],m['clauseIndex']))
        if len(page)<1000:break
        body['options']['offset']+=len(page)
    if len({(e[0],e[1]) for e in out})!=len(out):raise ValueError('Duplicate log')
    return out
def between(lo,hi):
    chunks=[(n,min(n+119,hi)) for n in range(lo,hi+1,120)]
    return sorted(e for part in c.parallel(fetch_range,chunks,4) for e in part)
