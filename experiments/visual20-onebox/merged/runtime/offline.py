"""Opt-in local Qt launcher, without any guest-selected mount or host network."""
from __future__ import annotations

from contextlib import ExitStack
import os
from pathlib import Path
import subprocess as sp


class OfflineLauncher:
    """Pin Python application bytes at setup; isolate each launch separately.

    This is defense in depth for approved cooperative workloads, not a VM.
    No arbitrary command line, user-chosen mount or host process/environment.
    The controller remains trusted. Never give a guest this object's authority.
    """
    def __init__(self, trusted_payloads=()):
        self.worker = (Path(__file__).resolve().parents[1]/'graphics'/'_qt_worker.py').resolve()
        paths = [Path(x).resolve(strict=True) for x in trusted_payloads]
        if self.worker.is_file():
            paths.append(self.worker)
        self.helpers = {}
        if self.worker.is_file():
            recorder = self.worker.with_name('_record.py')
            if recorder.is_file():
                self.helpers['/app/_record.py'] = recorder.read_bytes()
        self.code = {}
        for path in paths:
            if path.suffix != '.py' or not path.is_file():
                raise ValueError('Allowlisted payload must be a Python file')
            self.code[path] = path.read_bytes()

    def __call__(self, argv, **opts):
        if (argv[:2] != ['/usr/bin/python3', '-I'] or len(argv) not in (3,4)
                or opts.get('pass_fds') or not opts.get('start_new_session')):
            raise PermissionError('Offline mode requires an approved isolated Python payload')
        payloads = [Path(x) for x in argv[2:]]
        if (any(p not in self.code for p in payloads) or
                (len(payloads) == 2 and payloads[0] != self.worker)):
            raise PermissionError('Offline payload not authorized')
        for stream in ('stdin','stdout','stderr'):
            value = opts[stream]
            if value is None or isinstance(value,int) and value >= 0:
                raise PermissionError('Offline mode disallows inherited descriptor numbers')
        host = opts['env']
        if host.get('QT_QPA_PLATFORM') != 'offscreen' or 'DISPLAY' in host:
            raise PermissionError('Offline profile requires a cooperative Qt application')
        home = Path(host['HOME'])
        if home.is_symlink() or home.resolve(strict=True) != home:
            raise PermissionError('Profile home cannot be redirected')
        inner = {k:v for k,v in host.items() if k.startswith('AETHER_') or k.startswith('QT_')}
        inner.update(PATH='/usr/bin:/bin', LANG='C.UTF-8', HOME='/home/aether',
                     XDG_RUNTIME_DIR='/run/aether', TMPDIR='/tmp')
        # Dedicated Debian/glibc Qt workers: return large, short-lived
        # screenshot allocations to the OS rather than growing the heap.
        # No host-provided environment, isolation or capture changes.
        if payloads[0] == self.worker:
            inner.update(MALLOC_MMAP_THRESHOLD_='131072', MALLOC_TRIM_THRESHOLD_='131072',
                         MALLOC_ARENA_MAX='2')
        cmd = ['/usr/bin/unshare','--user','--map-current-user','--net','--',
               '/usr/bin/bwrap','--unshare-user','--disable-userns','--unshare-pid',
               '--unshare-ipc','--unshare-uts','--hostname','aether','--clearenv',
               '--die-with-parent','--cap-drop','ALL','--ro-bind','/usr','/usr',
               '--symlink','usr/lib','/lib','--symlink','usr/lib64','/lib64',
               '--symlink','usr/bin','/bin','--ro-bind','/etc/fonts','/etc/fonts',
               '--proc','/proc','--dev','/dev','--tmpfs','/tmp',
               '--perms','0700','--dir','/run/aether','--bind',str(home),'/home/aether',
               '--chdir','/home/aether']
        for key,value in inner.items():
            cmd.extend(['--setenv',key,value])
        # No file under the project directory is mounted; only pre-approved script
        # bytes are copied via ephemeral descriptors into the read-only payloads.
        with ExitStack() as stack:
            fds, names = [], [f'/app/payload{i}.py' for i in range(len(payloads))]
            files = {name:self.code[path] for path,name in zip(payloads,names)}
            if payloads[0] == self.worker:
                files.update(self.helpers)
            for target,data in files.items():
                fd = os.memfd_create('aether-app',os.MFD_CLOEXEC)
                stack.callback(os.close,fd)
                with os.fdopen(os.dup(fd),'wb') as copy:
                    copy.write(data)
                os.lseek(fd,0,os.SEEK_SET)
                cmd.extend(['--ro-bind-data',str(fd),target])
                fds.append(fd)
            opts['pass_fds'] = tuple(fds)
            opts['env'] = {'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'}
            return sp.Popen(cmd + ['--','/usr/bin/python3','-I','-B',*names],**opts)
