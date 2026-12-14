"""Verify this snapshot and replay its only positive end-to-end result, offline."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib,json,zipfile,subprocess,sys
from collections import Counter
root=Path(__file__).resolve().parent
def need(x,s):
 if not x:raise ValueError(s)
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def j(name):return json.loads((root/'support'/name).read_text())
for line in (root/'SHA256SUMS').read_text().splitlines():
 path=root/line[66:];need(path.resolve()==path and path.is_relative_to(root) and h(path)==line[:64],line[66:])
rows=json.loads((root/'ledger.json').read_text())['tests']
need([r['id'] for r in rows]==['%02d'%i for i in range(1,11)],'test order')
for r in rows:
 need(r['status'] in {'PASS','BLOCKED','NOT TESTED','FAIL'} and r['proof_needed'] and r['reason'] and all((root/p).is_file() for p in r['evidence']),'coverage '+r['id'])
need([r['id'] for r in rows if r['status']=='PASS']==['06'],'positive evidence policy for this snapshot')
need(j('01-rc3.json')['checked_pngs']==11 and j('host-gate.json')['unix_stream']['symbol']=='EPERM','01')
caps=j('05-public.json')['rc3b']['capabilities']
need(not caps['desktop'] and not caps['browser'] and j('05-public.json')['status']=='BLOCKED','02 and 05')
need(j('test03.json')['driver']=='programmed local threads' and j('test03.json')['timings']['concurrent_typing_ns']>0,'03')
need(any(x['app_exit_code_before_cleanup']==101 and not x['webview_ready_observed'] for x in j('04-boot.json')) and all(x['cleaned'] for x in j('04-boot.json')),'04')
pack=root/'Aether-Test06-3Box.zip'
need(h(pack)=='b4ed0001fc8ca2e4454abb3196eb48be550284c55e53994e21c99b3fd16e41ef','06 archive')
with TemporaryDirectory(dir=root) as t:
 p=Path(t).resolve()
 with zipfile.ZipFile(pack) as z:
  need(not z.testzip() and all((p/n).resolve().is_relative_to(p) for n in z.namelist()),'06 paths')
  z.extractall(p)
 result=json.loads(subprocess.check_output([sys.executable,'-I','-B',str(p/'verify.py')]))
 need(result['result']=='PASS' and len(result['negative_controls'])==21 and sum(x['frame_count'] for x in result['series'].values())==84 and sum(len(x['images']) for x in result['series'].values())==12,'06 replay')
for filename,count,status in [('test07.json',4,'FAIL'),('regression.json',2,'PASS')]:
 obs=j(filename)
 need(len(obs)==count and all(v['exit']==73 and v['public_application_status']==status for v in obs.values()),'07 '+filename)
qt=j('08-qt.json');life=j('08-life.json')
need([v['n'] for v in qt]==[1,2,4,8,10,11] and [v['n'] for v in life]==[1,2,4,8,10],'08 ladder')
need(sum(v['recorded_frames'] for v in qt)+sum(v['frames'] for v in life)==1159,'08 number of frames')
need('FAIL' in (root/'support/TEST09.md').read_text() and 'smoke,compare' in (root/'support/cli-help.txt').read_text(),'09')
need(j('live01.json')['verdict']=='MATCHED_EXTERNAL_COPIES_AND_RELAYED_QT_ONLY','10')
print('06: replayed 12 images, 84 video frames and 21 negative controls. Other cases: evidence-summary checks only.')
print(dict(Counter(x['status'] for x in rows)))
