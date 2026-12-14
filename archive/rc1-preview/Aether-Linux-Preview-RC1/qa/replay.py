#!/usr/bin/env python3
"""Replay the gate over captured evidence; reject substituted captures or serial traces."""
from pathlib import Path
import argparse
import copy
import hashlib
import json
from gui_gate import GateFailure, events, expect, validate_drag, validate_peer, verify_marker


def replay(folder, *, negatives=False):
    folder=Path(folder)
    manifest=json.loads((folder/'sha256.json').read_text())
    expect(all(Path(k).name==k and hashlib.sha256((folder/k).read_bytes()).hexdigest()==v
               for k,v in manifest.items()),'evidence manifest mismatch')
    expect('report.json' in manifest,'missing report hash')
    r=json.loads((folder/'report.json').read_text())
    expect(r['status']=='PASS' and r['source']==r['source_after'],'run did not qualify')
    expect(not r['remaining_pids'] and not r['cleanup_errors'],'partial cleanup')
    expect(len(r['cycles'])==r['n']*r['rounds'] and r['n']>=2,'incomplete cycles')
    expect(len({box['pid'] for box in r['computers']})==r['n'],'reused process')
    probes={}
    for p in r['computers']:
        name=p['name']
        expect(name+'.jsonl' in manifest,'missing event log hash')
        log=[json.loads(b) for b in (folder/(name+'.jsonl')).read_text().splitlines()]
        expect(all(e['box']==p['box'] and e['task']==p['task'] for e in log),'bad event binding')
        expect(all(a['t']<=b['t'] for a,b in zip(log,log[1:])),'nonmonotonic app log')
        expect(len(p['frames'])==1+len(r['cycles'])+int('post_destroy' in p),'wrong frame count')
        for frame in p['frames']:
            expect(manifest.get(frame['file'])==frame['sha256'],'wrong capture hash')
            raw=(folder/frame['file']).read_bytes()
            state=[e for e in log if e['t']<=frame['captured_ns']][-1]
            verify_marker(raw,p['box'],p['task'],state)
        probes[name]=(p,log)
    expect(len(probes)==r['n'],'missing computer')
    def rejected(fn, *args):
        try:fn(*args)
        except GateFailure:return True
        raise GateFailure('negative control unexpectedly accepted')
    checks=[]
    for i,cycle in enumerate(r['cycles']):
        slices={}
        for name,(p,log) in probes.items():
            left=p['frames'][i]['captured_ns']
            right=p['frames'][i+1]['captured_ns']
            before=[e for e in log if e['t']<=left][-1]
            window=[e for e in log if left<e['t']<=right]
            slices[name]=(window,before)
        rows,past=slices.pop(cycle['holder'])
        start,end=validate_drag(rows,past)
        expect((start,end)==(cycle['first_slide_ns'],cycle['last_slide_ns']),'incorrect drag boundaries')
        expect(start<cycle['challenge_ns']<end,'bad challenge time')
        peers=[]
        expect(sorted(slices)==sorted(cycle['peers']),'missing peer')
        for name,(moves,last) in slices.items():
            token=cycle['peers'][name]['challenge']
            segment=validate_peer(moves,last,token,start,end)
            expect(cycle['challenge_ns']<segment['first_down_ns'],'input preceded the fresh challenge')
            peers.append(segment)
            if negatives:
                bad=copy.deepcopy(moves)
                events(bad,'key')[0]['value']='!'
                rejected(validate_peer,bad,last,token,start,end)
                checks.append('foreign-key')
                shifted=copy.deepcopy(moves)
                for rec in shifted:rec['t']+=end-start
                rejected(validate_peer,shifted,last,token,start,end)
                checks.append('serial-execution')
        left=max(t['first_down_ns'] for t in peers)
        right=min(t['last_edit_ns'] for t in peers)
        expect(left<right and any(left<e['t']<right for e in events(rows,'slid')),
               'no real slider motion while all peers interacted')
        if negatives:
            rejected(validate_drag,[e for e in rows if e['kind']!='slid'],past)
            checks.append('frozen-slider')
    for name,(p,log) in probes.items():
        if 'post_destroy' not in p:continue
        left=p['frames'][-2]['captured_ns']
        before=[e for e in log if e['t']<=left][-1]
        rows=[e for e in log if e['t']>left]
        post=p['post_destroy']
        validate_peer(rows,before,post['challenge'],post['destroyed_ns'],p['frames'][-1]['captured_ns'])
    expect(sum('post_destroy' in p for p,_ in probes.values())==r['n']-1,'missing survivors')
    if negatives:
        p,q=r['computers'][:2]
        raw=(folder/p['frames'][0]['file']).read_bytes()
        rejected(verify_marker,raw,q['box'],q['task'],q['frames'][0]['marker_state'])
        rejected(verify_marker,raw,p['box'],p['task'],p['frames'][1]['marker_state'])
        checks.extend(['wrong-box-frame','stale-frame'])
    return {'run':r['run'],'n':r['n'],'cycles':len(r['cycles']),'hashes_verified':len(manifest),
            'negative_controls_rejected':len(checks),'controls':sorted(set(checks)), 'status':'PASS'}


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('directories',nargs='+')
    parser.add_argument('--negatives',action='store_true')
    args=parser.parse_args()
    for folder in args.directories:
        print(json.dumps(replay(folder,negatives=args.negatives),sort_keys=True))
