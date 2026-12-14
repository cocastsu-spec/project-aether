"""Recompute quantiles and constraints from the bundled developer traces."""
from pathlib import Path
import json, math, hashlib
here=Path(__file__).resolve().parent
def quant(v):
    v=sorted(v)
    return dict(n=len(v),min=round(v[0],4),p50=round(v[math.ceil(.50*len(v))-1],4),
                p95=round(v[math.ceil(.95*len(v))-1],4),p99=round(v[math.ceil(.99*len(v))-1],4),max=round(v[-1],4),above30=sum(t>30 for t in v))
def require(ok):
    if not ok:raise ValueError('pin or observation mismatch')
out={}
for name,code,letter in [('baseline','base','a'),('candidate','new','b')]:
    base=here/name
    manifest=(base/'SOURCE.sha256').read_bytes()
    for row in manifest.decode().splitlines():
        pin,filename=row.split('  ')
        require(hashlib.sha256((base/filename).read_bytes()).hexdigest()==pin)
    version=hashlib.sha256(manifest).hexdigest()
    records=[]
    for suffix in ('','2','3'):
        report=json.loads((here/'runs'/f'{code}-warm{suffix}.json').read_text())
        require(report['manifest']==version and len(report['samples'])==324 and report['cleanup']['profiles']==report['cleanup']['ledger']['active_entries']==0)
        for row in report['samples']:
            require(row['receipt']['state']=='OBSERVED' and row['receipt']['box_id']==row['box'])
            require(row['send_ns']<=row['receipt']['accepted_ns']<=row['receipt']['started_ns']<=row['event']['time_ns']<=row['receipt']['finished_ns']<=row['ack_ns'])
            require(abs((row['event']['time_ns']-row['send_ns'])/1e6-row['send_to_app_ms'])<.00001)
            if row['action']=='drag':
                require(row['event']['kind']=='move' and row['event']['buttons']&1 and row['event']['x']!=row['first']['x'] and row['held_ms']>=120 and row['common_motion_ms']>0)
            if row['action']=='type':
                require(row['event']['text']==row['seat'])
        records.extend(report['samples'])
    out[name]={'sha256':version}
    for role in ['click','type','drag']:
        series=[row for row in records if row['action']==role]
        require(len(series)==324)
        out[name][role]={k:quant([row[k] for row in series]) for k in ['send_to_app_ms','send_to_reply_ms','send_to_actor_ms']+(['held_ms','common_motion_ms'] if role=='drag' else [])}
    sweeps=[]
    for i in (1,2):
        result=json.loads((here/'runs'/f'sweep-{letter}{i}.json').read_text())
        t=result['summary']
        require(t['source']==version and t['all_monotone'] and t['all_endpoints'] and t['every_triplet_overlapping'] and t['gestures']==42)
        by_duration={}
        for row in result['trace']:
            for r in row['records']:
                by_duration.setdefault(str(r['ms']),set()).add(r['count'])
                require(len(r['positions'])==r['count']+2 and r['positions']==sorted(r['positions'], reverse=r['target']==0))
                if name=='candidate': require(r['hold_ms']>=r['ms'])
        sweeps.append(dict(events_utf8_json_bytes=t['event_bytes'],moves=t['moves'],samples=t['gestures'],callback_count_by_duration={k:sorted(v) for k,v in by_duration.items()}))
    out[name]['sweeps']=sweeps
print(json.dumps(out,ensure_ascii=False,indent=2))
