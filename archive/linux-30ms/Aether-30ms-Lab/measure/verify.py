#!/usr/bin/env python3
"""Offline, standard-library replay of application event clocks and negative controls.
Works with compact evidence (four frames per role) or full raw images.
"""
import sys,json,math,hashlib,statistics,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parent
RUNS=['baseline120','candidate120','candidate120_sync','baseline120_sync']
SOURCE=['640aa51cd00a4ff68808189c5de709fb1565968a7f647a4d2d6c71445f0d8f6d','42888b669768ba89971918af35ce74b0075611fffc98f681113a1dc1f32d7931']
SCRIPT='257bbfdb373418b3cba186f090bd35a0d17a22108f3e41274106d8daff8c97c7'
def check(x,tag):
    if not x: raise ValueError(tag)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def pct(a):return tuple(round(sorted(a)[math.ceil(len(a)*q/100)-1],4) for q in (50,95,99,100))
def check_percentiles(s,a):
    check(pct(a)==tuple(s[k] for k in ('p50','p95','p99','max')),'quantiles')
    check(s['n']==len(a) and s['over30']==sum(x>30 for x in a),'denominators')
def replay(folder,mutate=None):
    s=json.loads((folder/'summary.json').read_text())
    rows=[json.loads(l) for l in (folder/'events.jsonl').read_text().splitlines()]
    epochs=[json.loads(l) for l in (folder/'epochs.jsonl').read_text().splitlines()]
    expected_source=SOURCE[int(folder.name.startswith('candidate'))]
    offset=0 if folder.name.endswith('_sync') else 10
    if mutate:mutate(rows)
    check(s['status']=='MEASURED_QT_ONLY' and s['test']==SCRIPT and s['source']==expected_source and s['offset_ms']==offset,'identity')
    check(len(rows)==342 and len(epochs)==114 and s['target_n']==108 and s['warmup']==6,'missing action')
    check(len({r['receipt']['op_id'] for r in rows})==342,'repeated action')
    check(s['duration_ms']==120 and s['client_exit_codes']==[0]*3 and s['cleanup']['profiles']==0 and s['cleanup']['ledger']['active_entries']==0,'not clean')
    check(len({v['grant']['box_id'] for v in s['initial'].values()})==3 and len({v['pid'] for v in s['initial'].values()})==3 and len({v['broker'] for v in s['initial'].values()})==1,'not identical setup')
    chars={k:'seat-'+k+'-' for k in 'ABC'}
    history={k:0 for k in 'ABC'}
    slider={k:0 for k in 'ABC'}
    lengths=[];metrics={k:{'event':[],'receipt':[],'png_after_action':[]} for k in ('type','click','drag')}
    count=0;skews=[];send=[];held=[];media=0
    for v in s['initial'].values():
        ref=v['init'];check(sha(folder/'frames'/ref['file'])==ref['sha256'],'initial png')
        media+=1
    for i in range(114):
        tim={};starts=[];tickets=[];ev={}
        for j,row in enumerate(rows[3*i:3*i+3]):
            seat=row['s']; cmd=row['a'];state=row['state']; rec=row['receipt']; role=cmd['op']
            grant=s['initial'][seat]
            check(seat=='ABC'[j] and cmd['i']==i and role==('click','type','drag')[(i+j)%3],'rotation')
            check(rec['state']=='OBSERVED' and rec['box_id']==grant['grant']['box_id'] and rec['generation']==1 and rec['broker_id']==grant['broker'],'wrong box/receipt')
            check(rec['op_id']==cmd['op_id']==f'op-{seat}-{i}' and rec['action']==role,'mismatched action')
            c=row['capture']; events=row['events']
            check(c['identity']==grant['init']['identity'],'wrong frame')
            frame=folder/'frames'/f'{seat}-{i}.png'
            check(c['file']==frame.name,'frame id')
            if i in (6,60,113) or frame.exists():
                check(sha(frame)==c['sha256'],'png')
                media+=1
            before,probe,after=state['sample']; tx,rx=row['tx'],row['rx']
            check(tx<=rec['accepted_ns']<=rec['started_ns']<=events[0]['time_ns']<=events[-1]['time_ns']<=before<=probe<=after<=rec['finished_ns']<=rx<=c['tx']<=c['rx']<=c['validated'],'clock order')
            check(all(a['time_ns']<=b['time_ns'] for a,b in zip(events,events[1:])),'events out of order')
            if role=='type':
                keys=[e for e in events if e['kind'] in ('input','key') and e.get('text')]
                check(len(keys)==1 and keys[0]['widget']=='entry' and keys[0]['text']==cmd['payload']['text']==chr(97+(7*i+3*j)%26),'keypress')
                chars[seat]+=keys[0]['text']
                target=keys[0]
            elif role=='click':
                check([(e['widget'],e['kind']) for e in events]==[('button','press'),('button','release')],'button')
                history[seat]+=1
                target=events[0]
            elif role=='drag':
                check(cmd['payload']['duration_ms']==120 and events[0]['kind']=='press' and events[-1]['kind']=='release','drag')
                drag0,drag1=events[0]['time_ns'],events[-1]['time_ns']
                check(drag1-drag0>=117000000,'shortened drag')
                moves=[e for e in events if e['kind']=='move' and e.get('buttons',0)&1 and e['widget']=='slider' and e['x']!=events[0]['x']]
                check(len(set(e['x'] for e in moves))>=2,'no distinct moves')
                slider[seat]=87 if slider[seat]<50 else 12
                check(cmd['payload']['value']==slider[seat],'slider')
                target=moves[0]
            check((state['text'],state['slider'],state['save_clicks'],state['saved_revision'])==(chars[seat],slider[seat],history[seat],history[seat]),'wrong state')
            target_ns=target['time_ns'];tim[role]=target_ns;starts.append(tx)
            tickets.append(cmd['release']-(0 if role=='drag' else offset*1000000))
            if i>=6:
                metrics[role]['event'].append((target_ns-tx)/1e6)
                metrics[role]['receipt'].append((rx-tx)/1e6)
                metrics[role]['png_after_action'].append((c['rx']-tx)/1e6)
        check(len(set(tickets))==1,'schedule')
        if i>=6:
            count+=int(drag0<tim['type']<drag1 and drag0<tim['click']<drag1)
            skews.append((max(tim.values())-min(tim.values()))/1e6)
            send.append((max(starts)-min(starts))/1e6)
            held.append((drag1-drag0)/1e6)
    for role in metrics:
        for name,seq in metrics[role].items():check_percentiles(s[role][name],seq)
    check(count==s['epochs']['both_peers_during_hold'],'bad overlap')
    check_percentiles(s['epochs']['event_skew'],skews);check_percentiles(s['epochs']['send_skew'],send);check_percentiles(s['epochs']['actual_hold'],held)
    return {'samples':sum(len(v['event']) for v in metrics.values()),'frames_checked':media,
            'inside_hold':count,'event_spread_ms_p95':pct(skews)[1],
            'event_ms_p50_p95_p99_max':{r:pct(z['event']) for r,z in metrics.items()}}
def main():
    check(sha(ROOT/'latency.py')==SCRIPT,'test version')
    print(json.dumps({run:replay(ROOT/run) for run in RUNS},indent=2))
    controls={'drop':lambda rows:rows.pop(),
              'duplicate':lambda rows:rows.__setitem__(1,rows[0]),
              'foreign':lambda rows:rows[0]['receipt'].update(box_id='not the owner'),
              'late':lambda rows:rows[20].update(tx=0),
              'wrong_text':lambda rows:rows[12]['state'].update(text='x'),
              'tap_only':lambda rows:rows[2]['events'].__setitem__(slice(1,-1),[]),
              'swapped_frame':lambda rows:rows[15]['capture'].update(identity=rows[16]['capture']['identity'])}
    for name,f in controls.items():
        try:replay(ROOT/'candidate120',f)
        except ValueError as err: print('Rejected negative control:',name, str(err))
        else:raise RuntimeError('Undetected '+name)
if __name__=='__main__':main()
