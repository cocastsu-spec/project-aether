"""Entry point: python3 -m unittest discover -s runtime/tests -v"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import signal
import subprocess as sp
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from runtime import Fleet, LifecycleError, ResourceError, StaleLease, SurfaceUnavailable


def wait_for(fn, timeout=2):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        if fn():
            return
        time.sleep(.005)
    raise AssertionError('Condition not observed before timeout')


class Runtime(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        self.f=Fleet(self.path)
        self.addCleanup(self.f.close)

    def test_distinct_resources_and_environment(self):
        with patch.dict(os.environ,{'DISPLAY':':fake','SYNTHETIC_KEY':'redact-me','WAYLAND_DISPLAY':'wayland-test'}):
            a,b=[self.f.create(x,'identity').start() for x in ('a','b')]
            self.assertNotEqual(a.id,b.id)
            for x in (a,b):
                self.assertEqual(x.path.stat().st_mode & 0o777,0o700)
                self.assertEqual(x.env['AETHER_BOX_ID'],x.id)
                self.assertEqual(x.env['AETHER_GENERATION'],str(x.generation))
                self.assertNotIn('SYNTHETIC_KEY',x.env)
                self.assertNotIn('DISPLAY',x.env)
                self.assertNotIn('WAYLAND_DISPLAY',x.env)
                copy=x.env
                copy['HOME']='ignored'
                self.assertNotEqual(x.env['HOME'],'ignored')
            for name in ('XDG_CONFIG_HOME','HOME','TMPDIR','XDG_RUNTIME_DIR'):
                self.assertNotEqual(a.env[name],b.env[name])
            a.destroy()
            self.assertTrue(b.path.exists())
            self.assertFalse(a.path.exists())
            self.assertEqual(len(self.f.list()),1)
            b.destroy()
            self.assertEqual(self.f.list(),[])

    def test_authority_restart_and_transfer(self):
        a=self.f.create('alice','write').start()
        old=a.generation
        (a.path/'home'/'note').write_text('available to next owner')
        reader=self.f.attach(a.id,'alice',old)
        with self.assertRaises(StaleLease):
            self.f.attach(a.id,'bob')
        with self.assertRaises(LifecycleError):
            self.f.transfer(a.id,'alice','bob','read',generation=old)
        a.restart()
        self.assertGreater(a.generation,old)
        with self.assertRaises(StaleLease):
            reader.launch(['/usr/bin/true'])
        with self.assertRaises(StaleLease):
            self.f.attach(a.id,'alice',old)
        a.stop()
        b=self.f.transfer(a.id,'alice','bob','read',generation=a.generation)
        with self.assertRaises(StaleLease):
            a.start()
        self.assertEqual(b.start().env['AETHER_OWNER'],'bob')
        self.assertEqual((b.path/'home'/'note').read_text(),'available to next owner')
        b.destroy()

    def test_pause_resume_and_stop_while_paused(self):
        a=self.f.create('a','pause').start()
        p=a.launch(['/usr/bin/sleep','60'],primary=True)
        a.pause()
        wait_for(lambda:Path(f'/proc/{p.pid}/stat').read_text().split()[2]=='T')
        with self.assertRaises(LifecycleError):
            a.launch(['/usr/bin/true'])
        a.resume()
        wait_for(lambda:Path(f'/proc/{p.pid}/stat').read_text().split()[2]!='T')
        a.pause().stop()
        self.assertIsNotNone(p.poll())
        self.assertEqual(a.state,'stopped')
        self.assertEqual(a.snapshot()['pids'],[])
        a.stop().destroy()
        a.destroy()

    def test_failure_cannot_stop_peer_and_can_recover(self):
        a,b=[self.f.create(name,'observe').start() for name in ('a','b')]
        pa=a.launch(['/usr/bin/sleep','60'],primary=True)
        pb=b.launch(['/usr/bin/sleep','60'],primary=True)
        pa.kill()
        pa.wait(timeout=3)
        self.assertEqual(a.state,'failed')
        self.assertEqual(b.state,'running')
        self.assertIsNone(pb.poll())
        a.restart()
        self.assertEqual(a.state,'running')
        self.assertEqual(a.generation,2)
        self.assertIsNone(a.snapshot()['last_error'])
        a.destroy()
        self.assertIsNone(pb.poll())
        b.destroy()
        self.assertIsNotNone(pb.poll())

    def test_failed_display_start_reaps_children(self):
        class Fault:
            name='fixture'
            capabilities={}
            def start(self,env,path,width,height,spawn):
                self.proc=spawn(['/usr/bin/sleep','60'])
                raise RuntimeError('test fault')
        fault=Fault()
        with Fleet(self.path,drivers={'fixture':fault}) as fleet:
            a=fleet.create('a','fault',backend='fixture')
            with self.assertRaisesRegex(RuntimeError,'test fault'):
                a.start()
            self.assertIsNotNone(fault.proc.poll())
            self.assertEqual(a.state,'failed')
            self.assertEqual(json.loads((a.path/'state.json').read_text())['state'],'failed')
            a.destroy()

    def test_quit_closes_running_worker_and_prevents_relaunch(self):
        a=self.f.create('a','shutdown').start()
        p=a.launch(['/usr/bin/sleep','60'])
        self.f.close()
        self.assertIsNotNone(p.poll())
        with self.assertRaises(LifecycleError):
            a.start()
        with self.assertRaises(LifecycleError):
            self.f.create('b','new')
        a.destroy()

    def test_unavailable_x11_never_attaches_to_host(self):
        a=self.f.create('a','no-display',backend='xvfb')
        with patch('runtime.surfaces.socket.socket',side_effect=PermissionError('test: disallowed')):
            with self.assertRaises(SurfaceUnavailable):
                a.start()
        self.assertEqual(a.state,'failed')
        self.assertFalse((a.path/'run'/'Xauthority').exists())
        self.assertEqual(a.snapshot()['pids'],[])
        a.destroy()

    def test_multiple_parallel_profiles_cleanup(self):
        barrier=threading.Barrier(4,timeout=5)
        def run(label):
            a=self.f.create(str(label),'parallel').start()
            p=a.launch(['/usr/bin/sleep','60'])
            barrier.wait()
            pid=p.pid
            a.destroy()
            self.assertIsNotNone(p.poll())
            return (a.id,pid)
        with ThreadPoolExecutor(max_workers=4) as pool:
            rows=list(pool.map(run,range(4)))
        self.assertEqual(len({pid for _,pid in rows}),4)
        self.assertEqual(len({box for box,_ in rows}),4)
        self.assertEqual(self.f.list(),[])
        self.assertEqual(list(self.path.iterdir()),[])

    def test_lifecycle_validation_and_guarded_deletion(self):
        for arg in ('',None,123,'  ','bad\x00name'):
            with self.assertRaises(ValueError):
                self.f.create(arg,'test')
        for dim in (True,0,-1,4096.5,8193):
            with self.assertRaises(ValueError):
                self.f.create('a','bad',width=dim)
        a=self.f.create('a','check')
        with self.assertRaises(LifecycleError):
            a.launch(['/usr/bin/true'])
        a.start()
        with self.assertRaises(TypeError):
            a.launch('sleep 5')
        with self.assertRaises(LifecycleError):
            a.start()
        marker=a.path/'.aether'
        marker.write_text('wrong')
        with self.assertRaises(LifecycleError):
            a.destroy()
        self.assertTrue(a.path.is_dir())
        marker.write_text(a.id)
        a.destroy()

    def test_admission_denial_and_recovery(self):
        a=self.f.create('a','pressure')
        budget=dict(available_memory_bytes=1024,free_disk_bytes=1024,
                    available_fds=3,available_pids=3)
        with patch('runtime.resources.capacity',return_value=budget):
            with self.assertRaises(ResourceError):
                a.start()
        self.assertEqual(a.state,'created')
        self.assertEqual(a.generation,0)
        self.assertIsNone(a.snapshot()['advisory_budget'])
        a.start()
        self.assertFalse(a.snapshot()['advisory_budget']['hard_reservation'])
        a.stop()
        self.assertIsNone(a.snapshot()['advisory_budget'])
        a.destroy()

    def test_stop_despite_transition_write_failure(self):
        a=self.f.create('a','cleanup').start()
        p=a.launch(['/usr/bin/sleep','60'])
        with patch('runtime.fleet._write_json',side_effect=OSError('fixture write failure')):
            with self.assertRaises(OSError):
                a.stop()
        self.assertIsNotNone(p.poll())
        a.destroy()

    def test_events_record_provenance_not_parameters(self):
        a=self.f.create('alpha','provenance').start()
        p=a.launch(['/usr/bin/true','synthetic-argument-token'])
        p.wait(timeout=2)
        a.stop()
        raw=(a.path/'logs'/'events.jsonl').read_text()
        events=[json.loads(line) for line in raw.splitlines()]
        self.assertNotIn('synthetic-argument-token',raw)
        self.assertEqual([x['event'] for x in events],
                         ['created','starting','running','spawn','stopping','stopped'])
        self.assertTrue(all(x['box_id']==a.id and x['task']=='provenance' for x in events))
        a.destroy()


class Offline(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        probe=self.path/'probe.py'
        probe.write_text("""import os,json,sys
from pathlib import Path
home=Path.home()
print(json.dumps(dict(
    netdev=[x.split(':')[0].strip() for x in Path('/proc/net/dev').read_text().splitlines()[2:]],
    ns={key:os.readlink('/proc/self/ns/'+key) for key in ('pid','user','net','mnt','ipc','uts')},
    identity=home.joinpath('sentinel').read_text(), workspace=Path('/workspace').exists(),
    home=str(home), root_files=sorted(os.listdir('/')), uid=os.getuid(),
    cap=[line.split()[1] for line in Path('/proc/self/status').read_text().splitlines()
         if line.startswith('CapEff:')][0])),flush=True)
sys.stdin.readline()
""")
        self.argv=['/usr/bin/python3','-I',str(probe)]
        self.f=Fleet(self.path/'profiles',isolation='offline',trusted_payloads=[probe])
        self.addCleanup(self.f.close)
        # Changes after registration must not affect the pinned copy.
        probe.write_text("raise SystemExit('unexpected unpinned script')")
        self.probe=probe

    def test_offline_denies_unknown_payloads_and_general_launch(self):
        a=self.f.create('a','negative').start()
        for argv in (['/bin/true'],['/usr/bin/python3','-I','/not-registered.py'],
                     self.argv+['extra'],['/usr/bin/python3','-c','print(1)']):
            with self.assertRaises(PermissionError):
                a.launch(argv)
        with self.assertRaises(ValueError):
            self.f.create('a','x',backend='xvfb')
        self.assertEqual(a.snapshot()['pids'],[])
        a.destroy()

    def test_two_live_offline_mounts_and_namespaces(self):
        children=[]
        reports=[]
        for owner in ('alpha','beta'):
            a=self.f.create(owner,'private').start()
            (a.path/'home'/'sentinel').write_text(owner)
            p=a.launch(self.argv,stdin=sp.PIPE,stdout=sp.PIPE,primary=True)
            children.append((a,p))
            reply=p.stdout.readline()
            if not reply:
                self.fail(next((a.path/'logs').glob('*.log')).read_text())
            report=json.loads(reply)
            sample=a.metrics()
            self.assertGreaterEqual(sample['process_count'],2)
            self.assertIn(p.pid,sample['pids'])
            self.assertGreater(sample['rss_bytes'],0)
            self.assertEqual(report['identity'],owner)
            self.assertEqual(report['netdev'],['lo'])
            self.assertEqual(report['home'],'/home/aether')
            self.assertFalse(report['workspace'])
            self.assertEqual(int(report['cap'],16),0)
            self.assertEqual(report['uid'],os.getuid())
            reports.append(report)
        self.assertTrue(all(p.poll() is None for _,p in children))
        for key in ('pid','user','net','mnt','ipc','uts'):
            namespaces={r['ns'][key] for r in reports}
            self.assertEqual(len(namespaces),2)
            self.assertNotIn(os.readlink('/proc/self/ns/'+key),namespaces)
        for a,p in children:
            a.destroy()
            self.assertIsNotNone(p.poll())
