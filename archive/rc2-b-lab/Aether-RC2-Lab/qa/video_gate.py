"""Decode a controlled fixture's recording and verify every frame's box marker."""
import hashlib
import json
from pathlib import Path
import subprocess


def validate_clip(meta, probe):
    box_id,task=str(probe.box.id),probe.task
    if meta['box_id']!=box_id or meta['task']!=task:raise ValueError('recording metadata mismatch')
    source=Path(meta['path'])
    local=probe.output/(probe.name+'.mp4')
    local.write_bytes(source.read_bytes())
    track=json.loads(source.with_suffix('.json').read_text())
    if {k:v for k,v in meta.items() if k!='path'}!={k:v for k,v in track.items() if k!='path'}:
        raise ValueError('sample manifest mismatch')
    offsets=meta['sample_offsets_ns']
    if not (len(offsets)==meta['frames'] and len(offsets)>=4 and all(a<b for a,b in zip(offsets,offsets[1:]))
            and offsets[-1]<=meta['elapsed_ns']):raise ValueError('invalid sample times')
    # Decode a thin strip through the center of both 36px watermarks. No frame rewriting.
    cmd=['ffmpeg','-nostdin','-loglevel','error','-threads','1','-i',str(local),'-an',
         '-filter_threads','1','-vf','crop=96:2:16:36,format=rgb24','-f','rawvideo','pipe:1']
    samples=subprocess.run(cmd,stdout=subprocess.PIPE,check=True,timeout=40).stdout
    n=96*2*3
    if len(samples)!=n*meta['frames']:raise ValueError('frame count mismatch')
    target=hashlib.sha256(f'{box_id}/{task}'.encode()).digest()[:3]
    error=[]
    states=set()
    for i in range(0,len(samples),n):
        observed=samples[i+22*3:i+22*3+3]
        error.append(max(abs(a-b) for a,b in zip(observed,target)))
        states.add(tuple(v//20 for v in samples[i+70*3:i+70*3+3]))
    if max(error)>18:raise ValueError('wrong box watermark in recording')
    if len(states)<4:raise ValueError('recording lacks changing widget states')
    report={**meta,'path':local.name,'max_box_rgb_error':max(error),'quantized_states':len(states),
            'sha256':hashlib.sha256(local.read_bytes()).hexdigest()}
    local.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n')
    return report
