import csv
import datetime as dt
import hashlib
import html
import io
import json
import os
from pathlib import Path
import tempfile
import analysis_data as analytics
import collector as c

ROOT=Path(__file__).resolve().parent/'dist'
PROMPT="""Öffne täglich die öffentliche Monitorseite {url} und folge dem Link zum Tagesbericht. Prüfe Snapshotdatum, Block-ID und Zahl der geprüften Adressen. Ist der letzte gültige Block älter als 36 Stunden oder der Monitor unerreichbar, melde die Datenlücke ohne einen alten Stand als neu auszugeben. Beim ersten gültigen Lauf nenne Stichtag, Abdeckung, Top-50-Konzentration und den hypothetischen Rang von 2.540.000 Token. Danach melde wesentliche Nettoveränderungen (ab 100.000 Token oder 10 % und mindestens 25.000 Token), Ein-/Austritte der Top 50/100, große Veränderungen der Top 1.000 sowie Änderungen des Vergleichsrangs. Nutze die Auswertungen für 24 Stunden, 7, 30 und 90 Tage, nenne die tatsächlichen Vergleichsblöcke und kennzeichne fehlende Ranghistorie. Begründe Aussagen über Käufe, Verkäufe, Rewards und Konversionen mit Transaktions-ID und zutreffender Belegkategorie. Behandle unbekannte Adressen als unbekannt und ordne den Vergleichsbestand keiner Person zu. Verlinke Bericht und CSV. Bei unverändertem Block oder ohne wesentliche Veränderung keine erneute Marktanalyse."""
def dumps(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n'
def fmt(raw):
    n=int(raw);sign='-' if n<0 else '';a,b=divmod(abs(n),c.UNIT)
    return sign+str(a)+(('.'+str(b).zfill(18).rstrip('0')) if b else '')
def de(raw):
    return f'{int(raw)/c.UNIT:,.2f}'.replace(',','_').replace('.',',').replace('_','.')
def contents(s,analysis):
    day=s['timestamp'][:10]
    buf=io.StringIO(newline='')
    fields=['timestamp','block','block_id','rank','address','b3tr','vot3','combined','label','category','source','quality']
    writer=csv.DictWriter(buf,fieldnames=fields);writer.writeheader()
    for r in s['rows']:
        writer.writerow({**{k:s[k] for k in ('timestamp','block','block_id','source','quality')},**{k:r[k] for k in ('rank','address','label','category')},**{k:fmt(r[k+'_raw']) for k in ('b3tr','vot3','combined')}})
    lines=['# B3TR/VOT3 Whale Monitor','',f"Stand {s['timestamp']} · Mainnet-Block {s['block']} · {len(s['rows'])} Adressen",s['block_id'],'',f"Hypothetischer Rang für 2.540.000 Token: {s['benchmark_rank']}.",
           'Top 50 / 100 / 1.000 als Anteil des wirtschaftlichen B3TR-Gesamtbestands: '+' / '.join(f'{analytics.metric(s,k):.2f} %' for k in (50,100,1000) if k<=len(s['rows']))+'.',
           f"Platz {len(s['rows'])}: {de(s['rows'][-1]['combined_raw'])}. Obergrenze außerhalb der Kandidaten: {de(s['unseen_upper_bound_raw'])}.",
           'Die Rangschranke verwendet die öffentlich gemeldeten Token-Ränge unter der Annahme, dass ihre Indexstände im geprüften Zeitfenster liegen. Alle veröffentlichten Beträge stammen aus balanceOf am selben Block.']
    for m in analysis.get('windows',[]):
        lines+=['',f"## {m['days']} Tage · Vergleichsblock {m['block']}",m['scope']]
        for k,label in [('gainers','Größte Zunahmen'),('decliners','Größte Abnahmen')]:
            lines.append(label)
            lines.extend(f"- {a}  {de(m['changes_raw'][a])}" for a in m[k][:3])
        for k,v in m['rank_changes'].items():
            lines.append(f"Top {k} · Eintritte {len(v['entries'])} · Austritte {len(v['exits'])} · Konzentration {v['concentration_delta_pp']:+.3f} Prozentpunkte")
    activity=analysis.get('activity',{})
    for m in activity.get('movements',[])[:5]:
        lines+=['',f"{m['kind']} · {de(m['amount_raw'])} {m['token']} · {m['tx']} · Clause {m['clause']}"]
    return {'snapshot.json':dumps(s),'snapshot.csv':buf.getvalue(),'analysis.json':dumps(analysis),'summary.md':'\n'.join(lines)+'\n'}
def atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as f:f.write(data)
    os.replace(f.name,path)
def save(s,analysis=None):
    day=s['timestamp'][:10]; archive=ROOT/'history'; archive.mkdir(parents=True,exist_ok=True)
    prev=sorted(archive.glob('*/snapshot.json'))
    target=archive/day
    current=ROOT/'snapshot.json'
    if current.exists():
        latest=json.loads(current.read_bytes())
        if latest['block_id']==s['block_id']:
            print('Live verification confirmed block', s['block'], flush=True)
            return
        if latest['block']>=s['block'] or latest['timestamp']>=s['timestamp']:
            raise ValueError('Non-monotonic live observation')
    if target.exists():
        target=target/'blocks'/str(s['block'])
        target.parent.mkdir(exist_ok=True)
    if target.exists():
        raise ValueError('Archive already exists')
    snapshots=prev+list(archive.glob('*/blocks/*/snapshot.json'))
    if analysis is None:
        history=sorted((json.loads(f.read_bytes()) for f in snapshots),key=lambda x:x['block'],reverse=True)
        windows=[analytics.changes(s,d,history) for d in (1,7,30,90)]
        analysis={'windows':windows,'activity':analytics.activity(s,windows[0]['block'])}
    s=s.copy()
    proof=s.pop('proof',None)
    import distribution
    archived={x["block"]:x for x in (json.loads(f.read_bytes()) for f in snapshots)}
    analysis=dict(analysis, distribution=distribution.describe(s,analysis["windows"],archived))
    files=contents(s,analysis)
    files['distribution.html']=distribution.charts(s,archived)
    if proof:files['proof.json']=dumps(proof)
    manifest={k:hashlib.sha256(v.encode()).hexdigest() for k,v in files.items()}
    files['sha256.json']=dumps(manifest)
    tmp=Path(tempfile.mkdtemp(dir=archive))
    for k,v in files.items():(tmp/k).write_text(v)
    os.rename(tmp,target)
    # A deployment publishes this entire directory as one revision.
    for k,v in files.items():
        if k!="proof.json":atomic(ROOT/k,v)
    days=[p.parent.name for p in sorted(archive.glob('*/snapshot.json'))]
    atomic(ROOT/'history.json',dumps(days))
    text=html.escape(files['summary.md'])
    body='<h1>VeBetter Whale Monitor</h1><nav>'+ ' · '.join('<a href="'+p+'">'+label+'</a>' for p,label in [('status.json','Laufstatus'),('summary.md','Tagesbericht'),('snapshot.csv','CSV'),('snapshot.json','Bestände als JSON'),('analysis.json','Analyse'),('distribution.html','Verteilung'),('history.json','Historie'),('source.zip','Quellcode')])+'</nav><pre>'+text+'</pre>'
    body+='<h2>Die größten Adressen</h2><table><tr><th>Rang</th><th>Adresse</th><th>Kombinierter Bestand</th></tr>'+''.join('<tr><td>'+str(r['rank'])+'</td><td>'+r['address']+'</td><td>'+de(r['combined_raw'])+'</td></tr>' for r in s['rows'][:50])+'</table>'
    atomic(ROOT/'index.html','<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>VeBetter Whale Monitor</title><style>body{font:16px/1.5 system-ui;max-width:70rem;margin:auto;padding:2rem;color:#142d2c}nav a{color:#075a52}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f2f7f6;padding:1rem}table{border-collapse:collapse;font:clamp(10px,2.4vw,15px) monospace}td,th{padding:.5rem;border-bottom:1px solid #ccc;text-align:left}</style>'+body+'</html>')
if __name__=='__main__':
    import witness
    s=witness.live()
    save(s)
