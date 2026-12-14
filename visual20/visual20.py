#!/usr/bin/env python3
"""Visual20: offline comparison, adversarial fixtures and disposable local Qt replay."""
import os, sys, subprocess as sp, json, shutil, argparse, tempfile, zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from metrics import PINS, PATCH, ORACLE, GROUPS, listing, sha, digest, read, rebuild, check
SYS='/usr/bin/python3'
OPT=HERE/'opt'; QA=HERE/'qa'; STUDY=HERE/'measure'
def dump(path,obj):
    with path.open('x',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')
def run(script,*args):
    print('  '+script.name,flush=True,file=sys.stderr)
    py=sys.executable if script.parent==QA else SYS
    p=sp.run([py,'-I','-B',str(script),*map(str,args)],cwd=script.parent,capture_output=True,text=True,timeout=150)
    if p.returncode: raise RuntimeError(f'{script.name} failed ({p.returncode})\n{p.stdout[-200:]}\n{p.stderr[-2000:]}')
    return p.stdout
def integrity():
    hashes=listing(HERE)
    for name,h in PINS.items():
        check(digest(OPT/name/'SOURCE.sha256')==h,name)
        listing(OPT/name,'SOURCE.sha256')
    check(digest(OPT/'VISUAL20.patch')==PATCH,'Patch')
    check(digest(STUDY/'oracle.py')==digest(QA/'oracle.py')==ORACLE,'Oracle')
    listing(QA)
    return len(hashes)
def patch():
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)/'src'
        shutil.copytree(OPT/'baseline',dest)
        for direction,name in [('--forward','candidate'),('--reverse','baseline')]:
            p=sp.run(['patch','-p1','--batch',direction,'--fuzz=0','-i',str(OPT/'VISUAL20.patch')],cwd=dest,capture_output=True,timeout=20)
            check(not p.returncode and digest(dest/'SOURCE.sha256')==PINS[name],'Patch '+direction)
            check(listing(dest,'SOURCE.sha256')==listing(OPT/name,'SOURCE.sha256'),'Expected exactly '+name)
    return 'baseline -> candidate -> identical baseline'
def held(path):
    verdict=json.loads(run(QA/'replay.py',path))
    check(verdict['status']=='PASS_FINITE_COOPERATIVE_QT_ONLY' and verdict['sources']['visual20']==PINS['candidate'],'QA')
    q=verdict['cold_comparison']
    check((q['rgba_matches'],q['rendered_change'],q['unchanged'])==(18,15,3),'Full comparison')
    passed=sum(verdict[v]['confirmed_dependent_clicks'] for v in ('live','altered'))
    refused=[r for v in ('live','altered') for r in verdict[v]['terminal_refusals']]
    check(passed==27 and len(refused)==6 and not any(x['subsequent_calls'] for x in refused),'Successor gate')
    neg=verdict['held_out']
    check(neg['rejected']==36 and not neg['simulated_successors'],'Negative gate')
    return verdict
def fault(path):
    d=read(path);f=d['fault'];r=f['outcome']['receipt']
    check(d['manifest']==PINS['candidate'] and d['status']=='PASS_OFFLINE_QT_ONLY','fault pin')
    check(f['exit_code']==73 and r['state']=='UNKNOWN' and f['blocked']['error']=='quarantined'
          and not any('visual' in f[k] for k in ('outcome','blocked')),'success after unknown')
    check(r['started_ns']<=f['worker']['save_callback_ns']<=r['finished_ns'] and
          d['files']['B']['sha256']==f['worker']['sha256'],'simulated save')
    check(set(d['peers'])==set('AC') and all(p['receipt']['state']=='OBSERVED' for p in d['peers'].values()),'unaffected channels')
    for t in 'ABC':check(d['files'][t]['sha256']==sha(('Qt '+t+'\n').encode()),'file mismatch')
    check(not d['cleanup']['profiles'] and not d['cleanup']['ledger']['active_entries'] and not d['cleanup']['cleanup_pending'],'cleanup')
    return 'UNKNOWN, no frame, quarantined; both other channels continued'
def fifo(path):
    check(read(path/'summary.json')['source']==PINS['candidate'],'FIFO pin')
    rows=read(path/'probe.json')
    check(len(rows)==6,'FIFO cases')
    for r in rows:
        check(r['down']<r['capture_sent']<r['up']<=r['rendered_ns']<=r['drag_rx']<=r['full_rx']<=r['full_verified']
              and r['receipt']==r['capture']['last_receipt'],'FIFO ordering')
    return '6/6 same-box probes returned after release'
def audit():
    a=json.loads(run(OPT/'verify.py'))
    check(a==read(OPT/'integration-summary.json'),'opt review')
    h=held(QA)
    check(h==read(QA/'verdict.json'),'held-out review')
    for name,data in rebuild(STUDY).items():
        check(data==(HERE/name).read_bytes(),'CSV '+name)
    return dict(status='RECORDED_QT_ONLY',recorded_successors=1296,warmup_successors=72,
        timing_audit='Clocks and receipts only. To verify every image run evidence with the paired ZIP.',
        png_comparison=a['exact_reference_and_fresh_png'],held_out_successors=27,live_terminal_suppressions=6,
        rejected_fixtures=h['held_out']['rejected'],crash=fault(OPT/'runs/fault-visual.json'),fifo=fifo(STUDY/'fifo'))
def evidence(archive):
    pin=read(HERE/'inputs.json')['paired_timing_zip_sha256']
    check(digest(archive)==pin,'Wrong measurement archive')
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp).resolve()
        with zipfile.ZipFile(archive) as z:
            check(not z.testzip() and len(z.namelist())==len(set(z.namelist())),'Damaged archive')
            for n in z.namelist():
                f=dest/n
                check(f.is_relative_to(dest) and f==f.resolve() and chr(92) not in n and not n.startswith('/'),n)
            z.extractall(dest)
        listing(dest)
        result=json.loads(run(dest/'verify.py'))
        check(result==read(dest/'recheck.json'),'Reproduction differs')
        for group in GROUPS:
            for name in ('events.jsonl','epochs.jsonl','summary.json'):
                check(digest(dest/group/name)==digest(STUDY/group/name),'Foreign study')
        for k,content in rebuild(dest).items():check(content==(HERE/k).read_bytes(),k)
        count=sum(x['verified_images'] for x in result['runs'].values())
        check(count==1368 and len(result['blocked_negatives'])==33,'Study results')
        return dict(status='PAIRED_STUDY_VERIFIED',action_images=count,negative_controls=33)
def prepare(dest):
    check(sys.platform=='linux' and Path(SYS).is_file(),'Linux with /usr/bin/python3 required')
    check(not dest.exists() and not dest.is_symlink() and not dest.resolve().is_relative_to(HERE),'Choose a new output outside the source directory')
    dest=dest.resolve()
    dest.mkdir(mode=0o700,parents=True)
    return dest
def smoke(dest,full):
    dest=prepare(dest)
    base=OPT/'baseline';new=OPT/'candidate'
    run(QA/'reference.py',base,dest/'reference')
    run(QA/'cold_probe.py',new,dest/'reference',dest/'context')
    run(QA/'gate.py',new,dest/'reference',dest/'live','noop')
    run(QA/'gate.py',new,dest/'reference',dest/'altered','altered')
    verdict=held(dest)
    dump(dest/'verdict.json',verdict)
    print('Confirmed 27 actual dependent actions and 6 blocked cases.',file=sys.stderr,flush=True)
    # Copy developer fixtures to a disposable working tree: none may touch the package.
    kit=dest/'integration'
    shutil.copytree(OPT,kit,ignore=shutil.ignore_patterns('runs'))
    runs=kit/'runs';runs.mkdir()
    r=runs/'integration1'
    run(kit/'prove.py','baseline',r)
    run(kit/'prove.py','candidate',r)
    run(kit/'episode.py',r,runs/'demo1')
    run(kit/'fault_visual.py',r,runs/'fault-visual.json')
    fault_status=fault(runs/'fault-visual.json')
    if full:
        for mode in ('fault','control'):
            run(kit/'candidate/triad.py',runs/mode,*(['--exercise-fault'] if mode=='fault' else []))
        check(json.loads(run(kit/'verify.py'))==read(kit/'integration-summary.json'),'fresh reproduction')
    run(STUDY/'fifo.py',new,dest/'fifo')
    groups=GROUPS if full else ('roi0',)
    n=108 if full else 6
    for key in ('loop.py','oracle.py','golden/catalog.json'):
        path=dest/key;path.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(STUDY/key,path)
    for key in groups:
        print('Timing',key,n,'epochs plus 6 warmups',file=sys.stderr,flush=True)
        run(STUDY/'loop.py',new if key.startswith('roi') else base,dest/key,key[:3],n,int(key[-1]))
    for key,content in rebuild(dest,n,groups).items():(dest/key).write_bytes(content)
    report=dict(status='FRESH_QT_COMPARISON' if full else 'FUNCTIONAL_SMOKE_NOT_A_PERCENTILE',
         dependent_heldout_actions=27,live_suppressions=6,rejected_challenges=36,crash=fault_status,
         fifo=fifo(dest/'fifo'),groups=groups,timed_successors=n*3*len(groups),
         remarks='No frame during hold; no general desktop, model or remote latency claim.')
    dump(dest/'report.json',report)
    (dest/'SHA256SUMS').write_text(''.join(digest(f)+'  '+f.relative_to(dest).as_posix()+'\n' for f in sorted(dest.rglob('*')) if f.is_file()))
    listing(dest);integrity()
    return report
def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='cmd',required=True)
    for k in ('check','patch-test','audit'):sub.add_parser(k)
    p=sub.add_parser('evidence');p.add_argument('zip',type=Path)
    for k in ('smoke','compare'):
        p=sub.add_parser(k);p.add_argument('output',type=Path)
    a=parser.parse_args()
    count=integrity()
    if a.cmd=='check':print(count,'files checked. Integrity only; not a signature.')
    elif a.cmd=='patch-test':print(patch())
    else:
        data=audit() if a.cmd=='audit' else evidence(a.zip) if a.cmd=='evidence' else smoke(a.output,a.cmd=='compare')
        print(json.dumps(data,indent=2))
if __name__=='__main__':main()
