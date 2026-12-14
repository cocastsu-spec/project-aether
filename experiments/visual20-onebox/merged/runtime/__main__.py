"""Aether runtime diagnostic commands. No command-execution gateway."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import tempfile
import threading
import time

from . import Fleet


def doctor():
    result = {'system':platform.system(), 'architecture':platform.machine(),
              'python':platform.python_version(),
              'executables':{k:shutil.which(k) for k in ('unshare','bwrap','ffmpeg','Xvfb','xdpyinfo')}}
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM):
            result['local_socket_created'] = True
    except OSError as exc:
        result.update(local_socket_created=False, socket_error=str(exc))
    if Path('/usr/bin/python3').is_file():
        cmd = ['/usr/bin/python3','-I','-c',
               'from PyQt5 import QtWidgets, QtTest, QtCore; print(QtCore.QT_VERSION_STR)']
        p = subprocess.run(cmd,capture_output=True,text=True,timeout=8)
        result['qt'] = p.stdout.strip() if p.returncode == 0 else None
    result['scope'] = 'Discovery only. Run smoke for two real cooperative Qt applications.'
    return result


def smoke(isolation='offline'):
    """Start two independent applications in parallel; keep evidence out of the guest."""
    from graphics import Computer

    barrier = threading.Barrier(2,timeout=25)
    with tempfile.TemporaryDirectory(prefix='aether-smoke-') as temp, Fleet(temp,isolation=isolation) as f:
        def check(label):
            t0=time.monotonic_ns()
            box=f.create(owner=label,task='smoke-'+label)
            try:
                box.start()
                with Computer(box) as screen:
                    start=time.monotonic_ns()
                    info=screen.describe()
                    if info['box_id'] != box.id:
                        raise RuntimeError('Incorrect worker binding')
                    x,y,w,h=info['rects']['entry']
                    barrier.wait()
                    t1=time.monotonic_ns()
                    screen.click(x+w//2,y+h//2)
                    screen.type_text('Note-'+label,interval=.018)
                    screen.press('Return')
                    t2=time.monotonic_ns()
                    png=screen.screen_png()
                    text=(box.path/'home'/'work-note.txt').read_text().strip()
                    if text != 'Note-'+label:
                        raise RuntimeError('Unexpected note contents')
                    row = dict(box_id=box.id, owner=box.owner, task=box.task, generation=box.generation,
                               supervisor_pid=screen.pid, guest_pid=info['pid'], ready_ms=(start-t0)/1e6,
                               from_ns=t1, to_ns=t2, sha256=hashlib.sha256(png).hexdigest(),
                               png_length=len(png), text=text)
            except BaseException:
                barrier.abort()
                raise
            finally:
                box.destroy()
            if box.path.exists() or box.state != 'destroyed':
                raise RuntimeError('Profile cleanup failed')
            return row

        with ThreadPoolExecutor(max_workers=2) as pool:
            rows=list(pool.map(check,('alpha','beta')))
        overlap=min(x['to_ns'] for x in rows)-max(x['from_ns'] for x in rows)
        if overlap <= 0 or any(len({r[k] for r in rows}) != 2
                               for k in ('supervisor_pid','box_id','sha256','text')) or f.list():
            raise RuntimeError('No overlap, distinct identities, distinct evidence, or cleanup')
        return dict(at=datetime.now(timezone.utc).isoformat(), isolation=isolation,
                    scope='Two application surfaces; interval overlap is controller-side only.',
                    controller_overlap_ms=round(overlap/1e6,3), profiles_removed=True, runs=rows)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    cmds=parser.add_subparsers(dest='cmd',required=True)
    cmds.add_parser('doctor',help='Discover Linux dependencies')
    p=cmds.add_parser('smoke',help='Run two local cooperative Qt applications')
    p.add_argument('--isolation',choices=['offline','trusted-process'],default='offline')
    args=parser.parse_args()
    print(json.dumps(doctor() if args.cmd=='doctor' else smoke(args.isolation),indent=2))


if __name__ == '__main__':
    main()
