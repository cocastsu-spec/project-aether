#!/usr/bin/env python3
"""Reconcile per-agent receipts with the independently observed application actions."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from prepare import ROLES, location


def check(ok, problem):
    if not ok:raise RuntimeError(problem)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_recording(folder, meta, box, task):
    check(meta['box_id']==box and meta['task']==task and meta['path']=='interaction.mp4',
          'foreign recording descriptor')
    local=folder/'interaction.mp4'
    check(meta['sha256']==digest(local),'recording checksum mismatch')
    check(json.loads(local.with_suffix('.json').read_text())==meta,'sample sidecar mismatch')
    raw=subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-threads','1','-i',str(local),
                      '-an','-filter_threads','1','-vf','crop=96:2:16:36,format=rgb24','-f','rawvideo','pipe:1'],
                     stdout=subprocess.PIPE,check=True,timeout=30).stdout
    size=96*2*3
    expected=hashlib.sha256(f'{box}/{task}'.encode()).digest()[:3]
    check(len(raw)==size*meta['frames'] and meta['frames']>=8,'invalid frame count')
    errors=[max(abs(a-b) for a,b in zip(raw[j+66:j+69],expected)) for j in range(0,len(raw),size)]
    check(max(errors)<=18 and max(errors)==meta['max_box_rgb_error'],'unbound image in video')
    check(len({tuple(v//20 for v in raw[j+210:j+213]) for j in range(0,len(raw),size)})>=2,
          'no visible change in video')


def audit(run,receipts):
    root=location(run)
    spec=json.loads((root/'campaign.json').read_text())
    for rel,expected in spec['source'].items():
        check(digest(root/'pinned'/rel)==expected,'changed pinned source')
    sys.path[:0]=[str(root/'pinned'),str(root/'pinned'/'qa')]
    from gui_gate import events, verify_marker, validate_drag
    check(len(set(spec['assignments'].values()))==3,'duplicate assigned agents')
    records={}
    logs={}
    receipts_expected={}
    clips={}
    for role in ROLES:
        folder=root/role
        manifest=json.loads((folder/'sha256.json').read_text())
        for rel,expected in manifest.items():
            check(Path(rel).name==rel and not (folder/rel).is_symlink() and digest(folder/rel)==expected,
                  'changed artifact '+role+' '+rel)
        check(set(manifest)>={'events.jsonl','result.json','before.png','after.png','interaction.mp4',
                               'interaction.json','ready.json','finished.json'},'missing evidence')
        r=json.loads((folder/'result.json').read_text())
        check(r['status']=='OPERATION_COMPLETE' and r['destroyed'],'incomplete or not cleaned up')
        check(r['run']==run and r['role']==role and r['agent']==spec['assignments'][role],
              'wrong owner or run')
        ready=json.loads((folder/'ready.json').read_text())
        check(all(r[k]==ready[k] for k in ['box','agent','role','choice']),'choice changed')
        desc=r['description']
        check(desc['backend']=='qt-offscreen' and desc['box_id']==r['box'] and desc['task']==r['task'],
              'surface identity mismatch')
        log=[json.loads(row) for row in (folder/'events.jsonl').read_text().splitlines()]
        check(all(e['box']==r['box'] and e['task']==r['task'] for e in log),'wrong app log')
        check(all(a['t']<=b['t'] for a,b in zip(log,log[1:])), 'unordered application log')
        check(log[-1]==r['last'] and log[0]['kind']=='ready','incomplete application log')
        check(log[0]['text']=='' and log[0]['clicks']==0 and log[0]['slider']==20,'unexpected initial state')
        check(log[1]['t']>r['barrier_ns'],'interaction before barrier')
        verify_marker((folder/'before.png').read_bytes(),r['box'],r['task'],log[0])
        verify_marker((folder/'after.png').read_bytes(),r['box'],r['task'],r['last'])
        verify_recording(folder,r['recording'],r['box'],r['task'])
        receipts_expected[role]=manifest['result.json']
        records[role]=r
        logs[role]=log
        clips[role]=r['recording']['frames']
    check(len({r['box'] for r in records.values()})==3,'reused GUI box')
    check(len({r['boot'] for r in records.values()})==1,'different kernel clock domains')
    offsets=[v for r in records.values() for v in (r['clock_offset_ns'],r['clock_end_offset_ns'])]
    drift=max(offsets)-min(offsets)
    check(drift<5_000_000,'cannot align monotonic clocks')
    slide=logs['slider']
    drag_start,drag_end=validate_drag(slide[1:],slide[0])
    check(abs(slide[-1]['slider']-records['slider']['choice']['target'])<=1,'wrong slider value')
    edits=logs['editor']
    expected=records['editor']['choice']['word']+spec['challenge']
    check(''.join(e['value'] for e in events(edits,'key','entry'))==expected,'unexpected key stream')
    check([e['text'] for e in events(edits,'edited')]==[expected[:i+1] for i in range(len(expected))],
          'wrong edit trajectory')
    check([e['widget'] for e in events(edits,'down')]==['entry'] and edits[-1]['text']==expected
          and not events(edits,'clicked') and not events(edits,'slid'),'foreign editor input')
    press=logs['clicker']
    count=records['clicker']['choice']['clicks']
    check([e['widget'] for e in events(press,'down')]==['button']*count and
          [e['widget'] for e in events(press,'up')]==['button']*count and
          [e['clicks'] for e in events(press,'clicked')]==list(range(1,count+1)) and
          not events(press,'key') and not events(press,'edited') and not events(press,'slid'),
          'wrong click count or foreign clicker input')
    action_start=events(press,'clicked')[0]['t']
    action_end=events(press,'clicked')[-1]['t']
    first_edit,last_edit=events(edits,'edited')[0]['t'],events(edits,'edited')[-1]['t']
    check(drag_start<first_edit<action_start<action_end<last_edit<drag_end,'serialized GUI actions')
    progress={'slider':sum(action_start<e['t']<action_end for e in events(slide,'slid')),
              'editor':sum(action_start<e['t']<action_end for e in events(edits,'edited'))}
    check(min(progress.values())>0,'other control froze during clicks')
    if receipts:check(list(receipts)==[receipts_expected[k] for k in ROLES],'agent receipts mismatch')
    answer={'status':'GUI_GATE_PASS','run':run,'scope':'cooperative Qt application surfaces, offline',
             'identities':{k:{'agent':r['agent'],'box':r['box'],'choice':r['choice']} for k,r in records.items()},
             'clock_offset_spread_ns':drift,'common_interval_ms':(action_end-action_start)/1e6,
             'during_click_sequence':progress,'frame_counts':clips,'receipts':receipts_expected,
             'separate_channel_receipts_match':True if receipts else None,
             'limitation':'Agent provenance requires coordinator confirmation; model identity is not inferred from files.'}
    (root/'verification.json').write_text(json.dumps(answer,indent=2)+'\n')
    return answer


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('run')
    p.add_argument('--receipts',nargs=3,help='operator result hashes, slider editor clicker')
    args=p.parse_args()
    print(json.dumps(audit(args.run,args.receipts),indent=2))
