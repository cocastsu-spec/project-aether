"""Rebuild latency tables only from recorded local monotonic clocks."""
from pathlib import Path
import json, math, hashlib, csv, io
PINS={'baseline':'40322e0fb3fe19ea1d0592892089dcec3e6e973747244006a2853073350a354b',
      'candidate':'48d3f6fb5334346ecd61ca5598e1323cf84a23eafad35718a582c8b6ac1457c7'}
PATCH='e7b9a07c3a64a2ef83b8a701a39cf376a358627b029a5e100c6ee147fa798925'
ORACLE='84c51d1dd2babfc9a1d7f3e62c130e4dc7e100495de730ffd0aaba9e65e6bcd1'
GROUPS=('png3','roi3','roi0','png0')
def check(ok,desc):
    if not ok: raise ValueError(str(desc))
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):return sha(p.read_bytes())
def read(path):return json.loads(path.read_text(encoding='utf-8'))
def lines(path):return [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines()]
def csv_bytes(rows):
    out=io.StringIO(newline='')
    w=csv.DictWriter(out,list(rows[0]),lineterminator='\n')
    w.writeheader();w.writerows(rows)
    return out.getvalue().encode()
def listing(base,filename='SHA256SUMS',strict=True):
    base=base.resolve();path=base/filename
    check(path.is_file() and not path.is_symlink(),filename)
    exp={}
    for row in path.read_text().splitlines():
        h,p=row.split('  ',1)
        name=p.removeprefix('./');f=base/name
        check(name not in exp and all(c not in ('','.','..') for c in name.split('/')) and chr(92) not in name and
              f.resolve()==f and f.is_relative_to(base) and f.is_file() and digest(f)==h,'Changed/missing: '+name)
        exp[name]=h
    if strict:
        for f in base.rglob('*'):
            check(not f.is_symlink(),f)
            if f==path or f.is_dir():continue
            check(f.relative_to(base).as_posix() in exp,'Extra: '+f.name)
    return exp
def percentile(arr,z):
    return sorted(arr)[math.ceil(z*len(arr))-1]

def rebuild(folder,n=108,groups=GROUPS):
    allrows=[];cold=[];rollup=[]
    for group in groups:
        source=folder/group;summary=read(source/'summary.json')
        mode=group[:3];offset=int(group[-1]);version='baseline' if mode=='png' else 'candidate'
        check(summary['source']==PINS[version] and summary['status']=='MEASURED_QT_VISUAL_ONLY' and
              (summary['mode'],summary['offset_ms'],summary['warmup_count'],summary['n'])==(mode,offset,6,n),group)
        check(summary['exit']==[0,0,0] and not summary['cleanup']['profiles'] and not summary['cleanup']['cleanup_pending']
              and not summary['cleanup']['ledger']['active_entries'],'cleanup')
        for path,stamp in summary['scripts'].items():
            check(path in ('loop.py','oracle.py','golden/catalog.json') and digest(folder/path)==stamp,path)
        for seat,item in summary['initial'].items():
            c=item['cold']
            check(c['t0']<=c['tx']<=c['rx']<=c['verified'],'cold order')
            cold.append(dict(group=group,seat=seat,provision_ms=summary['provision_ms'][seat],
                             cold_full_png_reply_ms=(c['rx']-c['t0'])/1e6,cold_full_png_checked_ms=(c['verified']-c['t0'])/1e6,
                             png_bytes=c['bytes'],png_sha256=c['sha256']))
        events=lines(source/'events.jsonl');epochs=lines(source/'epochs.jsonl')
        check(len(events)==summary['rows']==3*(n+6) and len(epochs)==n+6,'missing epochs')
        for i,epoch in enumerate(epochs):
            batch=events[i*3:i*3+3]
            by_role={x['a']['op']:x for x in batch}
            check(epoch['i']==i and set(by_role)=={'click','type','drag'} and {x['s'] for x in batch}==set('ABC'),'rotation')
            drag=by_role['drag']['events'];down=drag[0]['time_ns'];up=drag[-1]['time_ns']
            check(len(drag)==10 and up-down>=120000000 and (up-down)/1e6==epoch['hold_ms'],'drag hold')
            common=max(x['t']['tx'] for x in batch)<min(x['t']['next_sent'] for x in batch)
            inside=all(down<by_role[k]['t']['next_sent']<up for k in ('click','type'))
            check((common,inside)==(epoch['common'],epoch['both_next_sent_in_hold']),'overlap')
            for r in batch:
                a=r['a'];s=r['s'];role=a['op'];t=r['t'];op=r['receipt'];nxt=r['next_receipt'];callback=r['next_events'][0]
                g=summary['initial'][s]['grant']
                check(op['box_id']==nxt['box_id']==g['box_id'] and op['generation']==nxt['generation']==g['generation']
                      and op['state']==nxt['state']=='OBSERVED' and nxt['sequence']>op['sequence']
                      and op['op_id']==f'op-{s}-{i}' and nxt['op_id']==f'next-{s}-{i}','misassociated command')
                check(r['phase']==('sample' if i>=6 else 'warmup') and a['i']==i,'phase')
                check(callback['kind']=='press' and callback['widget']==r['next_command']['target']==('button' if role=='type' else 'entry'),'dependent callback')
                clock=[t['t0'],t['tx'],op['accepted_ns'],op['started_ns'],r['events'][-1]['time_ns']]
                if mode=='roi':clock.append(t['rendered'])
                clock.extend([op['finished_ns'],t['rx'],t['frame_rx'],t['verified_ready'],t['next_tx'],nxt['accepted_ns'],
                              nxt['started_ns'],callback['time_ns'],nxt['finished_ns'],t['next_rx']])
                check(clock==sorted(clock) and t['next_tx']<=t['next_sent']<=t['next_rx'],'clock')
                ms=lambda key:(t[key]-t['t0'])/1e6
                call=(callback['time_ns']-t['t0'])/1e6
                check(all(ms(k)==r['metrics'][k] for k in ('verified_ready','next_sent','next_tx','frame_rx','next_rx'))
                      and call==r['metrics']['next_app'],'disagrees with original')
                allrows.append(dict(group=group,phase=r['phase'],epoch=i,seat=s,action=role,next_target=callback['widget'],
                             prep_ns=t['t0'],last_input_ns=r['events'][-1]['time_ns'],checked_ns=t['verified_ready'],
                             next_write_start_ns=t['next_tx'],next_sent_ns=t['next_sent'],next_callback_ns=callback['time_ns'],
                             frame_received_ms=ms('frame_rx'),verified_ms=ms('verified_ready'),next_sent_ms=ms('next_sent'),
                             next_app_ms=call,next_reply_ms=ms('next_rx'),over10=int(ms('next_sent')>10),over20=int(ms('next_sent')>20),
                             drag_hold_ms=epoch['hold_ms'] if role=='drag' else '',release_to_next_sent_ms=(t['next_sent']-up)/1e6 if role=='drag' else '',both_peer_sends_inside_hold=int(inside),
                             common_interval=int(common),frame_sha256=r['frame']['sha256']))
        for role in ('click','type','drag'):
            q=[r for r in allrows if r['group']==group and r['action']==role and r['phase']=='sample']
            check(len(q)==n,'missing action')
            sent=[r['next_sent_ms'] for r in q]
            check(percentile(sent,.95)==summary['sample'][role]['next_sent']['p95'],'bad p95')
            if n<100:continue
            rollup.append(dict(group=group,action=role,offset_ms=offset,n=n,
                   verified_p95_ms=percentile([r['verified_ms'] for r in q],.95),next_sent_p50_ms=percentile(sent,.50),
                   next_sent_p95_ms=percentile(sent,.95),next_sent_p99_ms=percentile(sent,.99),next_sent_max_ms=max(sent),
                   next_sent_over10=sum(v>10 for v in sent),next_sent_over20=sum(v>20 for v in sent),
                   next_app_p95_ms=percentile([r['next_app_ms'] for r in q],.95),
                   next_reply_p95_ms=percentile([r['next_reply_ms'] for r in q],.95),
                   release_to_next_sent_p95_ms=percentile([r['release_to_next_sent_ms'] for r in q],.95) if role=='drag' else '',
                   both_peer_sends_inside_hold=sum(r['both_peer_sends_inside_hold'] for r in q),
                   common_interval=sum(r['common_interval'] for r in q)))
    result={'events.csv':csv_bytes(allrows),'cold.csv':csv_bytes(cold)}
    if rollup:result['timing.csv']=csv_bytes(rollup)
    return result
