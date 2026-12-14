"""Independent QA runner for an authorized local Aether candidate.

Run only a trusted build. Never uses a host-display session, false DISPLAY,
external endpoint or fallback. No mutation of product code.
"""
from pathlib import Path
import argparse,subprocess as sp,os,shutil,time,hashlib,sys,platform,json
import psutil
H=Path(__file__).resolve().parent
PYTHON='/usr/bin/python3'
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def require(t,s):
    if not t:raise RuntimeError(s)
def inventory(src):
    rows=[]
    for p in sorted(src.rglob('*')):
        require(not p.is_symlink(),'unexpected symlink')
        if p.is_file():
            rows.append(sha(p.read_bytes())+'  '+p.relative_to(src).as_posix())
    return ('\n'.join(rows)+'\n').encode('utf8')
def command(args,cwd,env,stem,monitor=False):
    started=time.monotonic_ns()
    traces=[];seen={}
    with (cwd/(stem+'.stdout')).open('wb') as sout,(cwd/(stem+'.stderr')).open('wb') as serr:
        child=sp.Popen(args,cwd=cwd,env=env,stdin=sp.DEVNULL,stdout=sout,stderr=serr)
        if monitor:
            root=psutil.Process(child.pid)
            while child.poll() is None:
                group=[]
                try:group=root.children(recursive=True)
                except psutil.NoSuchProcess:pass
                t=time.monotonic_ns();samples=[]
                for proc in group:
                    try:
                        with proc.oneshot():
                            born=proc.create_time();name=proc.name()
                            seen[(proc.pid,born)]=proc
                            cpu=proc.cpu_times()
                            samples.append([proc.pid,born,name,proc.memory_info().rss,cpu.user+cpu.system])
                    except (psutil.NoSuchProcess,psutil.AccessDenied):pass
                traces.append(dict(t=t,children=samples))
                time.sleep(.05)
        code=child.wait()
    live=[]
    for (pid,birth),proc in seen.items():
        try:
            if proc.is_running():live.append([pid,birth,proc.name()])
        except psutil.NoSuchProcess:pass
    rec=dict(command=args,returncode=code,started_ns=started,finished_ns=time.monotonic_ns(),
             seen_descendants=len(seen),remaining=live,environment={k:v for k,v in env.items()})
    if monitor:
        rec.update(max_descendants=max([0]+[len(f['children']) for f in traces]),
                   max_sampled_tree_rss_bytes=max([0]+[sum(p[3] for p in v['children']) for v in traces]))
        path=cwd/(stem+'-tree.jsonl')
        path.write_text(''.join(json.dumps(v)+'\n' for v in traces));rec['samples']=len(traces)
    save(cwd/(stem+'.json'),rec)
    print(stem,code,'child identities',len(seen),'left',len(live),flush=True)
    require(not live,'remaining processes after GUI closed')
    return code
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('product',type=Path)
    ap.add_argument('out',type=Path,nargs='?')
    ap.add_argument('--sha256',help='Pin SHA256 of the complete file list from --identity')
    ap.add_argument('--identity',action='store_true')
    ap.add_argument('--mode',choices=['desktop','single','triad'],default='single')
    a=ap.parse_args();src=a.product.resolve(strict=True)
    files=inventory(src);pin=sha(files)
    print('inventory sha256',pin,flush=True)
    if a.identity:return
    require(pin==a.sha256,'unreviewed product pin')
    require(a.out is not None,'need a fresh output path')
    out=a.out.resolve()
    require(not out.is_relative_to(src),'output must not be inside source')
    out.mkdir(mode=0o700)
    root=out/'installed'
    shutil.copytree(src,root)
    require(inventory(root)==files,'copy mismatch')
    (out/'installed.sha256').write_bytes(files)
    need=['aether.py','core/SOURCE.sha256','desktop_provider.py','gui_service.py']
    require(all((root/q).is_file() for q in need),'incomplete application')
    manifest=root/'core'/'SOURCE.sha256'
    require(sha(manifest.read_bytes())=='46d97e82f56d11f2fd6da2626d7860a050863e209921c2e2fb16850049f9cb1e','unexpected baseline')
    for row in manifest.read_text().splitlines():
        digest,relative=row.split('  ',1)
        require(sha((manifest.parent/relative).read_bytes())==digest,'baseline hash '+relative)
    env=dict(PATH='/usr/bin:/bin',LANG='C.UTF-8',LC_ALL='C.UTF-8',TZ='UTC')
    for k in ['HOME','XDG_RUNTIME_DIR','XDG_STATE_HOME','XDG_CACHE_HOME','XDG_CONFIG_HOME','TMPDIR']:
        dest=out/('clean-'+k);dest.mkdir(mode=0o700);env[k]=str(dest)
    save(out/'environment.json',dict(system=platform.system(),release=platform.release(),arch=platform.machine(),
        installed_sha256=pin,files={q:sha((root/q).read_bytes()) for q in need},
        qa={q.name:sha(q.read_bytes()) for q in sorted(H.glob('*.py'))},mode=a.mode,
        python=sp.check_output([PYTHON,'--version'],text=True).strip(),psutil=psutil.__version__,
        ffprobe=sp.check_output(['/usr/bin/ffprobe','-version'],text=True).splitlines()[0]))
    launch=[str(root/'Aether')]
    code=command(launch,out,env,'normal',True)
    require(code==2 and 'BLOCKED' in (out/'normal.stderr').read_text() and not any((out/'clean-XDG_STATE_HOME').rglob('work-note.txt')),'normal mode should refuse on this host')
    if a.mode=='desktop':
        code=command(launch,out,{**env,'QT_QPA_PLATFORM':'offscreen'},'unapproved-headless',True)
        require(code==2 and 'BLOCKED' in (out/'unapproved-headless.stderr').read_text(),'silent fallback accepted')
    trial=out/'trial';trial.mkdir(mode=0o700)
    code=command([PYTHON,'-I','-B',str(H/'pilot.py'),str(root/'aether.py'),str(trial),a.mode],out,env,'pilot',True)
    require(inventory(root)==files,'product modified by execution')
    require(code==0,'pilot stopped, inspect pilot.stderr or trial/failure.txt')
    code=command([PYTHON,'-I','-B',str(H/'audit.py'),str(trial),a.mode],out,env,'audit')
    require(code==0,'audit failed; see audit.stderr')
    (out/'all.sha256').write_bytes(inventory(out))
    print('PASS within developer verification path only; native desktop BLOCKED')
if __name__=='__main__':main()
