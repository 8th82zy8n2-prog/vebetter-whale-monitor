"""Carry a certified address bound back across all token transfers in an interval."""
import datetime as dt
from collections import defaultdict
import collector as c
import events

def previous(current,proof,h):
    end=proof['anchor']
    live=events.between(end['number']+1,proof['end']['number'])
    known={r['address'].lower() for p in proof['pages'] for r in p['values']}|{a for e in live for a in e[3:5]}|{c.V}
    known.discard(c.ZERO)
    logs=events.between(h['number']+1,end['number'])
    delta=defaultdict(int)
    for _,_,t,src,dst,x,_,_ in logs:
        delta[src]-=x;delta[dst]+=x
    present=c.chain_balances({'id':current['block_id']},sorted(known))
    supply=c.call_batch((h['id'],[(t,'0x18160ddd') for t in c.TOKENS]))
    # For the wrapper subtract the backing at the historical point.
    projected={a:sum(v)-delta[a]-(supply[1] if a==c.V else 0) for a,v in present.items()}
    top=len(current['rows']);floor=sorted(projected.values(),reverse=True)[top-1]
    ceiling=int(current['unseen_upper_bound_raw'])
    if floor<=ceiling or floor<=0:raise ValueError('Historical threshold below discovery bound')
    extra={a for a,d in delta.items() if a not in known and a!=c.ZERO and ceiling-d>=min(floor,c.BENCH)}
    past=c.chain_balances(h,sorted(known|extra))
    rows=sorted(((a,b,v,b+v-(supply[1] if a==c.V else 0)) for a,(b,v) in past.items()),key=lambda r:(-r[3],r[0]))
    if any(projected[a]!=b+v-(supply[1] if a==c.V else 0) for a,(b,v) in past.items() if a in known):raise ValueError('Historical flow reconciliation failed')
    ignored=max([ceiling]+[ceiling-d for a,d in delta.items() if a not in past and a!=c.ZERO])
    if ignored>=min(rows[top-1][3],c.BENCH):raise ValueError('Historical cutoff not proven')
    result={k:v for k,v in current.items() if k not in ('witnesses','proof','rows','observation_end')}
    labels={r['address']:(r['label'],r['category']) for r in current['rows']}
    result.update(block=h['number'],block_id=h['id'],timestamp=dt.datetime.fromtimestamp(h['timestamp'],dt.timezone.utc).isoformat(),supply_raw=str(supply[0]),backing_raw=str(supply[1]),candidates=len(past),unseen_upper_bound_raw=str(ignored),event_count=len(logs),benchmark_rank=1+sum(r[3]>c.BENCH for r in rows),quality='Rückrechnung aus Referenzsnapshot; Transfer-Abgleich und balanceOf am historischen Block',reference_block=current['block_id'])
    result['rows']=[dict(rank=i,address=a,b3tr_raw=str(b),vot3_raw=str(v),combined_raw=str(z),label=labels.get(a,('Unbekannt','Unbekannt'))[0],category=labels.get(a,('Unbekannt','Unbekannt'))[1]) for i,(a,b,v,z) in enumerate(rows[:top],1)]
    return result
