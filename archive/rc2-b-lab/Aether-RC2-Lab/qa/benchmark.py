#!/usr/bin/env python3
"""Measure a bounded ramp and paired recording controls from one private source snapshot."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys

from gui_gate import ROOT, file_hashes, save_json
from replay import replay


def summarize(path):
    r=json.loads((path/'report.json').read_text())
    s={a['label']:a for a in r['samples']}
    summary=dict(id=path.name,n=r['n'],record_fps=r['record_fps'],status=r['status'],
                 leftovers=r['remaining_pids'],errors=r['cleanup_errors'])
    if summary['status']!='PASS':
        summary['reason']=r.get('error','source changed or cleanup failed')
        return summary
    summary['replay']=replay(path,negatives=True)
    delta=(s['challenge-end']['t']-s['challenge-start']['t'])/1e9
    cpu=s['challenge-end']['cpu_sec']-s['challenge-start']['cpu_sec']
    summary.update(
        elapsed_s=round(delta,4),cpu_s=round(cpu,3),
        worker_cpu_cores=round(cpu/delta,4),
        idle_pss_mib=s['idle']['pss']/2**20 if s['idle']['pss'] is not None else None,
        post_challenge_pss_mib=s['challenge-end']['pss']/2**20 if s['challenge-end']['pss'] is not None else None,
        app_ready_ms=statistics.median([b['worker_ready_ms'] for b in r['computers']]),
        input_ms=r['operation_ms']['click']['median'],
        png_ms=r['operation_ms']['screen_png']['median'],
        min_common_overlap_ms=min(c['all_peers_overlap_ms'] for c in r['cycles']),
        n_frames=sum(b.get('recording',{}).get('frames',0) for b in r['computers']))
    return summary


def run(out, pairs, ramp):
    out.mkdir(mode=0o700,exist_ok=False,parents=True)
    frozen=out/'snapshot'
    before=file_hashes()
    for name,expected in before.items():
        data=(ROOT/name).read_bytes()
        if hashlib.sha256(data).hexdigest()!=expected:raise ValueError('source changed while freezing')
        target=frozen/name
        target.parent.mkdir(mode=0o700,exist_ok=True,parents=True)
        target.write_bytes(data)
    if before!=file_hashes():raise ValueError('unstable source while freezing')
    save_json(out/'pinned.json',before)
    cases=[('ramp-2',2,0)]
    for i in range(pairs):
        for fps in ((0,10) if i%2==0 else (10,0)):
            cases.append((f'pair-{i+1}-fps-{fps}',3,fps))
    cases.extend((f'ramp-{n}',n,0) for n in ramp)
    rows=[]
    for name,n,fps in cases:
        folder=out/name
        proc=subprocess.run([sys.executable,'-B',str(frozen/'qa'/'gui_gate.py'),
                             '--mode','offline','--n',str(n),'--record',str(fps),'--out',str(folder)])
        row=summarize(folder)
        rows.append(row)
        save_json(out/'summary.json',rows)
        if proc.returncode or row['status']!='PASS':
            raise SystemExit('stopped after failed gate: '+name)
    print(json.dumps(rows,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--pairs',type=int,default=3)
    parser.add_argument('--ramp',type=int,nargs='*',default=[4])
    args=parser.parse_args()
    if args.pairs<1 or any(n<4 for n in args.ramp):parser.error('need >=1 pair; ramp starts above 3')
    run(args.out.resolve(),args.pairs,args.ramp)
