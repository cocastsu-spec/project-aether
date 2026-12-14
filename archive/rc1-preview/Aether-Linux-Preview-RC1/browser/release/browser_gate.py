#!/usr/bin/python3
"""Offline, display-free, two-Firefox feasibility gate. No network or browser automation port."""
import argparse, concurrent.futures, hashlib, json, os, secrets, signal, subprocess, tempfile, threading, time
from pathlib import Path
from PIL import Image

def require(value, message):
    if not value:
        raise RuntimeError(message)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def fixture(name, nonce, ink):
    # Only generated, trusted test content. Captured bits carry the JS interval and a box challenge.
    return ('''<!doctype html><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>Aether / @NAME@</title>
<style>
* {box-sizing:border-box} body{margin:0; background:#f1f4fa;color:#18283c;font:17px "DejaVu Sans",sans-serif}
main{padding:38px 48px;} small{font-size:13px;letter-spacing:2px;font-weight:bold;color:@INK@}
h1{margin:30px 0 10px;font-size:39px;letter-spacing:-1.4px} p{color:#455263}
#barcode{position:absolute;left:48px;top:332px} #plot{display:block;margin-top:25px}
</style><main><small>AETHER &nbsp; / &nbsp; OFFLINE BROWSER LAB</small>
<h1 id="heading">Script pending</h1><p id="check">No verified state</p>
<canvas id="plot" width="640" height="80"></canvas>
<canvas id="barcode" width="640" height="24"></canvas></main>
<script>
const first = Date.now(), epoch = performance.now(), nonce = '@NONCE@';
const plot = document.getElementById('plot').getContext('2d');
let checksum = 0; // Deliberate bounded CPU work; this is NOT a speed benchmark.
for (let n=0; n<100000 && performance.now()-epoch<420; n++){
  for(let i=0; i<20000; i++) checksum=(Math.imul(checksum,1664525)+1013904223)>>>0;
}
for (let j = 0; j<40; j++) {
  const height=15+Math.floor(58*(0.5+0.5*Math.sin(j*.33+parseInt(nonce[0],16))));
  plot.fillStyle='@INK@'; plot.fillRect(j*16,80-height,11,height);
}
document.getElementById('heading').textContent='Box @NAME@ · Firefox';
document.getElementById('check').textContent='Local HTML + JavaScript    /    '+nonce+'    /    '+checksum.toString(16);
const last=Date.now();
const bits=BigInt('0x'+nonce).toString(2).padStart(64,'0')+first.toString(2).padStart(48,'0')+last.toString(2).padStart(48,'0');
const ctx=document.getElementById('barcode').getContext('2d');
for(let i=0;i<bits.length;i++){ctx.fillStyle=bits[i]==='1'?'#102033':'#ffffff';ctx.fillRect(4*i,0,4,24)}
</script>''').replace('@NAME@',name).replace('@NONCE@',nonce).replace('@INK@',ink)

def command(binary, home):
    cmd=['/usr/bin/unshare','--user','--map-current-user','--net','--',
         '/usr/bin/bwrap','--unshare-user','--unshare-pid','--unshare-ipc','--unshare-uts',
         '--hostname','browser','--clearenv','--die-with-parent','--cap-drop','ALL',
         '--ro-bind','/usr','/usr','--ro-bind',str(binary),'/opt/gecko',
         '--symlink','usr/lib','/lib','--symlink','usr/lib64','/lib64','--symlink','usr/bin','/bin',
         '--ro-bind','/etc/fonts','/etc/fonts','--proc','/proc','--dev','/dev','--tmpfs','/tmp',
         '--perms','0700','--dir','/run/test','--bind',str(home),'/home/test','--chdir','/home/test']
    for k,v in dict(PATH='/usr/bin:/bin',LD_LIBRARY_PATH='/opt/gecko',LANG='C.UTF-8',
                    HOME='/home/test',XDG_RUNTIME_DIR='/run/test',TMPDIR='/tmp').items():
        cmd += ['--setenv',k,v]
    return cmd + ['/opt/gecko/firefox-esr','--headless','--no-remote','--profile','/home/test/profile',
           '--window-size','740,410','--screenshot','/home/test/result.png','file:///home/test/scene.html']

def decode(path,nonce):
    with Image.open(path) as frame:
        require(frame.size==(740,410) and frame.format=='PNG','invalid screenshot dimensions or encoding')
        rgb=frame.convert('RGB')
        colors={(16,32,51):'1',(255,255,255):'0'}
        bits=''.join(colors[rgb.getpixel((50+4*i,343))] for i in range(160))
        require(int(bits[:64],2)==int(nonce,16),'missing or wrong per-box JS challenge')
        start,end=int(bits[64:112],2),int(bits[112:],2)
        require(0<end-start<10000,'invalid JS time span')
        return start,end

def run(name,ink,binary,out,barrier):
    nonce=secrets.token_hex(8)
    with tempfile.TemporaryDirectory(dir=out,prefix='.box-') as tmp:
        home=Path(tmp)
        (home/'profile').mkdir(mode=0o700)
        page=fixture(name,nonce,ink)
        (home/'scene.html').write_text(page,encoding='utf8')
        barrier.wait(timeout=8)
        t0=time.monotonic_ns(); wall=time.time_ns()//1_000_000
        with subprocess.Popen(command(binary,home),env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},
                              stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              start_new_session=True) as p:
            try:
                _,stderr=p.communicate(timeout=25)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid,signal.SIGKILL)
                p.communicate()
                raise
        t1=time.monotonic_ns(); exit_wall=time.time_ns()//1_000_000
        require(p.returncode==0,'browser exited '+str(p.returncode)+': '+stderr.decode(errors='replace')[:600])
        frame=out/(name+'.png')
        frame.write_bytes((home/'result.png').read_bytes())
        first,last=decode(frame,nonce)
        require(wall-2<=first<last<=exit_wall+2,'JS timing outside local process lifetime')
        wrong='0000000000000000' if int(nonce,16) else '0000000000000001'
        try: decode(frame,wrong)
        except RuntimeError: pass
        else: raise RuntimeError('negative challenge accepted')
        return dict(box=name,challenge=nonce,start_ns=t0,end_ns=t1,js_first_utc_ms=first,js_last_utc_ms=last,
                    png=frame.name,sha256=digest(frame),fixture_sha256=hashlib.sha256(page.encode()).hexdigest(),
                    browser_exit=p.returncode,mismatched_challenge_rejected=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firefox-dir',type=Path,default=Path('/usr/lib/firefox-esr'))
    parser.add_argument('--out',type=Path,required=True,help='New output directory, must not already exist')
    args=parser.parse_args()
    out=args.out.resolve(); out.mkdir(mode=0o700,parents=True,exist_ok=False)
    report=dict(scope='two independent offline Firefox command-line renders, not interactive browser control',
                status='BLOCKED_OR_FAILED',source_sha256=digest(Path(__file__)),utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
    try:
        binary=args.firefox_dir.resolve()
        require((binary/'firefox-esr').is_file(),'missing Firefox ESR binary')
        require(os.geteuid()!=0,'run this test unprivileged')
        report['binary_sha256']=digest(binary/'firefox-esr')
        barrier=threading.Barrier(2)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(run,n,i,binary,out,barrier) for n,i in [('A','#195caa'),('B','#126b5e')]]
            rows=[f.result() for f in futures]
        report['renders']=rows
        require(rows[0]['challenge']!=rows[1]['challenge'],'nonce collision')
        report['process_overlap_ms']=(min(r['end_ns'] for r in rows)-max(r['start_ns'] for r in rows))/1e6
        report['js_interval_overlap_ms']=min(r['js_last_utc_ms'] for r in rows)-max(r['js_first_utc_ms'] for r in rows)
        require(report['process_overlap_ms']>0 and report['js_interval_overlap_ms']>=20,'no JS overlap observed')
        require(not list(out.glob('.box-*')),'profile cleanup failed')
        report['status']='PASS_OFFLINE_HEADLESS_RENDER_ONLY'
    except Exception as e:
        report['error']=str(e)
    print(json.dumps(report,indent=2))
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    return 0 if report['status'].startswith('PASS_') else 2

if __name__=='__main__': raise SystemExit(main())
