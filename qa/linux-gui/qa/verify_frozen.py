"""Replay an actual archive and all three scoped UI cases. Never runs unpinned code."""
from pathlib import Path,PurePosixPath
import json,hashlib,tarfile,subprocess as sp,sys,os
sys.path.insert(0,str(Path(__file__).resolve().parent))
from journey import sha,inventory,save,H,require
ZIP='3999249ad6aa908d96d9ba69c83e8fdb8b4b9c10ce14adc6ef7da0ff35d42425'
SOURCE='92d9b89af18d16090e2a97eb4dcca91fabf14d328186e0e58a1fa8e3c2343f8f'
def replay(archive,out):
    archive=archive.resolve(strict=True);out=out.resolve()
    require(sha(archive.read_bytes())==ZIP,'not the tested archive')
    out.mkdir(mode=0o700,exist_ok=False)
    with tarfile.open(archive,'r:gz') as tar:
        names=set()
        for m in tar:
            p=PurePosixPath(m.name)
            require(m.isfile() and not p.is_absolute() and '..' not in p.parts and p.parts[0]=='Aether' and m.name not in names,'unexpected product member')
            names.add(m.name)
        tar.extractall(out,filter='data')
    src=out/'Aether'
    require(sha(inventory(src))==SOURCE,'unrecognized extraction')
    report=dict(archive_sha256=ZIP,inventory_sha256=SOURCE,files=len(names),native='BLOCKED',operator='scripted Qt Test',cases={})
    for mode in ['desktop','single','triad']:
        key=out/mode
        cmd=[sys.executable,'-I','-B',str(H/'journey.py'),str(src),str(key),'--mode',mode,'--sha256',SOURCE]
        rc=sp.run(cmd).returncode
        if rc!=0:
            report['cases'][mode]=dict(status='FAIL',rc=rc)
            save(out/'results.json',report)
            raise SystemExit(rc)
        summary=json.loads((key/'trial'/'audit.json').read_bytes())
        report['cases'][mode]=dict(status=summary['scope'],rendered_operator_frames=summary['window_snapshots'],
            app_receipts=summary['app_actions'],descendants=summary['observed_descendants'],remaining=summary['remaining'],
            artifact_frames=[v['media_frames'] for v in summary['boxes'].values()],rejected_controls=len(summary['negatives']),
            hold_intersection_ms=summary.get('hold_intersection_ms'),peak_sampled_tree_rss_mib=summary['peak_sampled_tree_rss_mib'])
        save(out/'results.json',report)
    require(sha(inventory(src))==SOURCE,'extraction changed')
    (out/'SHA256SUMS').write_bytes(inventory(out))
    print(json.dumps(report,indent=2))
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('usage: verify_frozen.py TESTED.tar.gz NEW_DIRECTORY')
    replay(*map(Path,sys.argv[1:]))
