"""Describe the monitored addresses, using only observed ranks and block balances."""
import math
import statistics as st
from collections import Counter
from pathlib import Path
import json
import analysis_data as analytics
import collector

RANKS=(1,5,10,25,50,100,250,500,1000)
GROUPS=(10,25,50,100,250,500,1000)
LIMITS=(10_000_000,5_000_000,1_000_000,500_000,100_000,10_000,0)
NAMES=('Mega Whale','Large Whale','Whale','Shark','Dolphin','Fish','Shrimp')
def tier(x):
    return next(name for name,t in zip(NAMES,LIMITS) if x>=t)
def stats(values):
    x=sorted(values)
    if not x:return {}
    n=len(x);total=sum(x);mean=total/n
    def q(p):
        i=(n-1)*p/100
        return x[int(i)]+(x[math.ceil(i)]-x[int(i)])*(i%1)
    hhi=sum((v/total)**2 for v in x)
    return dict(n=n,total=total,min=x[0],max=x[-1],mean=mean,median=q(50),geometric=st.geometric_mean(x) if x[0]>0 else None,
                percentiles={p:q(p) for p in (5,10,25,50,75,90,95,99)},iqr=q(75)-q(25),sd=st.pstdev(x),cv=st.pstdev(x)/mean,
                mean_median=mean/q(50),gini=sum((2*i-n-1)*v for i,v in enumerate(x,1))/(n*total),hhi=hhi,effective=1/hhi,
                concentration={k:sum(x[-k:])/total for k in RANKS if k<=n},
                thresholds={k:x[-k] for k in GROUPS if k<=n})
def exclude(r):
    return (r['category'] in ('DAO','DAO-Treasury','DAO-Governance','Rewards','Tokenvertrag') or
            r['label']=='Bitrue' or 'B3TR/VET Contract' in r['label'] or '(VTHO/B3TR Pool)' in r['label'] or r['address'] in analytics.EXCHANGES or r['address'] in analytics.DEX or
            r['label']=='X Allocation Pool (VeBetterDAO)')
def describe(s,wins,history):
    out={}
    for name in ('raw','screened'):
        rows=[r for r in s['rows'] if name=='raw' or not exclude(r)]
        x={r['address']:int(r['combined_raw'])/collector.UNIT for r in rows}
        a=stats(x.values());a['classes']={};total=a['total']
        for t in NAMES:
            subset=[v for v in x.values() if tier(v)==t]
            a['classes'][t]=dict(n=len(subset),total=sum(subset),share=sum(subset)/total,mean=st.mean(subset) if subset else None,median=st.median(subset) if subset else None)
        a['bands']={};start=0
        for stop in GROUPS:
            vals=list(x.values())[start:stop]
            if vals:a['bands'][f'{start+1}-{min(stop,len(x))}']=stats(vals)
            start=stop
        a['windows']={}
        for w in wins:
            ds={k:int(w['changes_raw'][k])/collector.UNIT for k in x}
            base={k:x[k]-ds[k] for k in x}
            def breadth(keys):
                keys=list(keys);weight=sum(base[k] for k in keys)
                return dict(n=len(keys),delta=sum(ds[k] for k in keys),median_change=st.median(ds[k] for k in keys),
                            counts=[sum(test(ds[k]) for k in keys) for test in (lambda d:d>0,lambda d:d<0,lambda d:d==0)],
                            start_weight_shares=[sum(base[k] for k in keys if test(ds[k]))/weight if weight else None for test in (lambda d:d>0,lambda d:d<0,lambda d:d==0)])
            entry={'end_cohort':breadth(x),'end_cohorts':{k:breadth(list(x)[:k]) for k in GROUPS if k<=len(x)},
                   'transitions_end_cohort':dict(Counter(tier(base[k])+' -> '+tier(x[k]) for k in x)),
                   'fixed_end_class_deltas':{t:sum(ds[k] for k in x if tier(x[k])==t) for t in NAMES}}
            old=history.get(w['block'])
            if old:
                prev=[r for r in old['rows'] if name=='raw' or not exclude(r)]
                start={r['address']:int(r['combined_raw'])/collector.UNIT for r in prev}
                entry['previous_distribution']=stats(start.values());entry['start_cohorts']={}
                for k in GROUPS:
                    if k>min(len(prev),len(x)):continue
                    b=set(list(start)[:k]);e=set(list(x)[:k]);both=b&e
                    entry['start_cohorts'][k]=dict(entries=sorted(e-b),exits=sorted(b-e),jaccard=len(both)/len(b|e),fixed_start_delta=sum(int(w['changes_raw'][i])/collector.UNIT for i in b),retained_delta=sum(ds[i] for i in both),entrant_balance=sum(x[i] for i in e-b),exit_prior_balance=sum(start[i] for i in b-e))
            a['windows'][w['days']]=entry
        out[name]=a
    return out

def charts(s,history):
    import html
    from itertools import accumulate
    width,height=720,240
    series=sorted((v for v in history.values() if v['block']<s['block']),key=lambda v:v['block'])[-4:]+[s]
    data=[sorted(int(r['combined_raw'])/collector.UNIT for r in v['rows']) for v in series]
    palette=['#808080','#bd6208','#70559e','#2f7880','#193e6c'][-len(series):]
    logmin=min(math.log10(min(x)) for x in data)
    logmax=max(math.log10(max(x)) for x in data)
    figs=[]
    for title,kind in [('Bestand nach Rang · logarithmisch','rank'),('Lorenzkurve der erfassten Adressen','lorenz')]:
        image=[]
        def point(x,y):return f'{55+635*x:.2f},{207-180*y:.2f}'
        for i in range(5):
            y=i/4
            label=f'{10**(logmin+y*(logmax-logmin)):,.0f}' if kind=='rank' else f'{y:.0%}'
            image.append(f'<line x1="55" x2="690" y1="{207-180*y}" y2="{207-180*y}" stroke="#ddd"/><text x="51" y="{210-180*y}" text-anchor="end">{label}</text>')
        for x,color in zip(data,palette):
            points=[point(i/(len(x)-1),(math.log10(v)-logmin)/(logmax-logmin)) for i,v in enumerate(reversed(x))] if kind=='rank' else [point(0,0)]+[point(i/len(x),v/sumx) for sumx in [sum(x)] for i,v in enumerate(accumulate(x),1)]
            image.append('<polyline fill="none" stroke="'+color+'" stroke-width="1.6" points="'+' '.join(points)+'"/>')
        labels=('Rang 1','Rang 1.000') if kind=='rank' else ('0 % der Adressen','100 % der Adressen')
        figs.append('<h2>'+title+'</h2><svg viewBox="0 0 720 240" role="img" aria-label="'+title+'">'+''.join(image)+'<text x="55" y="230">'+labels[0]+'</text><text x="690" y="230" text-anchor="end">'+labels[1]+'</text></svg>')
    legend=' · '.join(f'<span style="color:{color}">{html.escape(v["timestamp"][:16])} UTC</span>' for color,v in zip(palette,series))
    return '<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Bestandsverteilung</title><style>body{font:16px system-ui;max-width:52rem;margin:2rem auto;padding:0 1rem}svg{width:100%;font:11px system-ui}</style><h1>Verteilung der Top 1.000</h1><p>Rohstichprobe einschließlich Verträgen, nach Abzug der VOT3-Deckung.</p><p>'+legend+'</p>'+''.join(figs)+'</html>'
