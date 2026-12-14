"""Single-supervisor, per-box process lifecycle for a trusted Linux workspace.

A Box handle is a local capability, not a remote authentication mechanism.
Only the supervisor can create handles. Never expose launch() to an untrusted
caller. Profile separation is not a filesystem, network, or PID sandbox.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import subprocess as sp
import threading
import time
import uuid

from .surfaces import Offscreen, Xvfb
from .offline import OfflineLauncher
from .resources import Admission, sample


class LifecycleError(RuntimeError):
    pass


class ResourceError(LifecycleError):
    pass


class StaleLease(PermissionError):
    pass


def _identity(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 512 or '\0' in value:
        raise ValueError('Owner and task must be non-empty labels of at most 512 characters')
    return value


def _write_json(path, record):
    scratch = path.with_name(f'.{path.name}.{secrets.token_hex(8)}')
    with scratch.open('x', encoding='utf-8') as f:
        os.fchmod(f.fileno(), 0o600)
        json.dump(record, f, ensure_ascii=False, allow_nan=False)
        f.write('\n')
    os.replace(scratch, path)


def _group_signal(p, sig):
    # Each owned leader is started in its own session. Its unreaped PID
    # cannot have been reused. Never signal a PID taken from a state file.
    if p.poll() is None:
        try:
            os.killpg(p.pid, sig)
        except ProcessLookupError:
            pass


@dataclass
class _Slot:
    id: str
    owner: str
    task: str
    path: Path
    width: int
    height: int
    driver: object
    launcher: object
    isolation: str
    admission: object
    grant: dict | None = None
    generation: int = 0
    lease: str = field(default_factory=lambda: secrets.token_hex(16))
    state: str = 'created'
    env: dict = field(default_factory=dict)
    children: list = field(default_factory=list)
    primary: object = None
    server: object = None
    lock: object = field(default_factory=threading.RLock)
    serial: int = 0
    closed: bool = False
    startup_ms: float | None = None
    last_error: str | None = None

    def event(self, name, **details):
        if self.state == 'destroyed':
            return
        row = dict(at=datetime.now(timezone.utc).isoformat(), monotonic_ns=time.monotonic_ns(),
                   box_id=self.id, owner=self.owner, task=self.task,
                   generation=self.generation, event=name, state=self.state, **details)
        with (self.path/'logs'/'events.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')

    def transition(self, state, **details):
        self.state = state
        self.event(state, **details)
        _write_json(self.path/'state.json', self.info())

    def info(self):
        return dict(box_id=self.id, owner=self.owner, task=self.task,
                    generation=self.generation, backend=self.driver.name, state=self.state,
                    width=self.width, height=self.height, capabilities={**self.driver.capabilities,
                    'isolation':self.isolation, 'network_isolated':self.isolation=='offline',
                    'filesystem_isolated':self.isolation=='offline', 'guest_scope':'per-launch'},
                    pids=[p.pid for p in self.children if p.poll() is None],
                    startup_ms=self.startup_ms, last_error=self.last_error,
                    advisory_budget=dict(self.grant) if self.grant else None)

    def refresh(self):
        if self.state not in ('running', 'paused'):
            return
        for proc, label in ((self.server,'display'), (self.primary,'worker')):
            if proc is not None and proc.poll() is not None:
                self.last_error = f'{label} exited with code {proc.returncode}'
                self.transition('failed', reason=self.last_error)
                break

    def spawn(self, args, *, stdin=sp.DEVNULL, stdout=None, stderr=None,
              text=False, bufsize=-1, pass_fds=()):
        if not isinstance(args, (list, tuple)) or not args:
            raise TypeError('Expected a non-empty argv list; no shell interpolation')
        self.serial += 1
        log = self.path/'logs'/f'g{self.generation}-p{self.serial}.log'
        with log.open('xb') as stream:
            proc = self.launcher([os.fspath(a) for a in args], env=dict(self.env),
                                 cwd=self.env['HOME'], start_new_session=True, close_fds=True,
                                 stdin=stdin, stdout=stream if stdout is None else stdout,
                                 stderr=stream if stderr is None else stderr,
                                 text=text, bufsize=bufsize, pass_fds=pass_fds)
        self.children.append(proc)
        self.event('spawn', pid=proc.pid, executable=Path(args[0]).name, log=log.name)
        _write_json(self.path/'state.json', self.info())
        return proc

    def cleanup(self, timeout):
        group = self.children[::-1]
        for sig in (signal.SIGTERM, signal.SIGCONT):
            for p in group:
                _group_signal(p, sig)
        deadline = time.monotonic() + timeout
        for proc in group:
            try:
                proc.wait(timeout=max(0.0, deadline-time.monotonic()))
            except sp.TimeoutExpired:
                _group_signal(proc, signal.SIGKILL)
        for proc in group:
            proc.wait(timeout=max(1.0, timeout))
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except BrokenPipeError:
                        pass
        self.primary = self.server = None
        self.children.clear()
        self.env.clear()
        (self.path/'run'/'Xauthority').unlink(missing_ok=True)
        self.admission.release(self.id)
        self.grant = None


class Box:
    """Per-lease lifecycle handle. State changes serialize only within this box."""
    def __init__(self, slot, bound_generation=None):
        self._s = slot
        self._bound_generation = bound_generation
        self._lease = slot.lease

    @property
    def id(self):
        return self._s.id

    box_id = id

    def _check(self, *states):
        if self._bound_generation is not None and self._bound_generation != self._s.generation:
            raise StaleLease('Box generation changed')
        if self._lease != self._s.lease:
            raise StaleLease('Revoked box handle')
        if states and self._s.state not in states:
            raise LifecycleError(f'Expected {states}, found {self._s.state}')
        return self._s

    @property
    def generation(self):
        return self._check().generation

    @property
    def owner(self):
        return self._check().owner

    @property
    def task(self):
        return self._check().task

    @property
    def width(self):
        return self._check().width

    @property
    def height(self):
        return self._check().height

    @property
    def path(self):
        return self._check().path

    @property
    def backend(self):
        return self._check().driver.name

    @property
    def state(self):
        with self._s.lock:
            self._check().refresh()
            return self._s.state

    @property
    def env(self):
        with self._s.lock:
            self._check().refresh()
            return dict(self._check('running','paused').env)

    def snapshot(self):
        """Read-only status snapshot, not a disk or RAM checkpoint."""
        with self._s.lock:
            self._check().refresh()
            return self._s.info()

    def metrics(self):
        with self._s.lock:
            self._check().refresh()
            return sample(self._s.children)

    def start(self):
        with self._s.lock:
            s = self._check('created','stopped')
            if s.closed:
                raise LifecycleError('Fleet closed')
            issues,grant = s.admission.acquire(s.id,s.width,s.height)
            if issues:
                s.event('admission-denied', reasons=issues)
                raise ResourceError('; '.join(issues))
            s.grant = grant
            start_ns = time.monotonic_ns()
            s.generation += 1
            if self._bound_generation is not None:
                self._bound_generation = s.generation
            s.last_error = s.startup_ms = None
            try:
                s.transition('starting')
            except BaseException:
                s.admission.release(s.id)
                s.grant = None
                s.state = 'failed'
                raise
            s.env = {
              'PATH':'/usr/local/bin:/usr/bin:/bin', 'LANG':'C.UTF-8', 'HOME':str(s.path/'home'),
              'XDG_RUNTIME_DIR':str(s.path/'run'), 'XDG_CACHE_HOME':str(s.path/'cache'),
              'XDG_CONFIG_HOME':str(s.path/'config'), 'XDG_DATA_HOME':str(s.path/'data'),
              'XDG_STATE_HOME':str(s.path/'state'), 'TMPDIR':str(s.path/'tmp'),
              'AETHER_BOX_ID':s.id, 'AETHER_OWNER':s.owner, 'AETHER_TASK':s.task,
              'AETHER_GENERATION':str(s.generation), 'AETHER_WIDTH':str(s.width),
              'AETHER_HEIGHT':str(s.height), 'PYTHONNOUSERSITE':'1', 'PYTHONDONTWRITEBYTECODE':'1',
            }
            try:
                s.server = s.driver.start(s.env, s.path, s.width, s.height, s.spawn)
                s.startup_ms = round((time.monotonic_ns()-start_ns)/1e6, 3)
                s.transition('running')
            except BaseException as exc:
                s.last_error = str(exc)
                try:
                    s.cleanup(1)
                finally:
                    s.transition('failed', reason=s.last_error)
                raise
        return self

    def launch(self, args, *, stdin=sp.DEVNULL, stdout=None, stderr=None,
               text=False, bufsize=-1, primary=False):
        """Launch a trusted, non-daemonizing argv. Mark essential workers primary=True."""
        with self._s.lock:
            self._check().refresh()
            s = self._check('running')
            if primary and s.primary is not None:
                raise LifecycleError('Already owns a primary worker')
            p = s.spawn(args, stdin=stdin, stdout=stdout, stderr=stderr, text=text, bufsize=bufsize)
            if primary:
                s.primary = p
            return p

    def pause(self):
        return self._suspend('running','paused',signal.SIGSTOP)

    def resume(self):
        return self._suspend('paused','running',signal.SIGCONT)

    def _suspend(self, origin, dest, sig):
        with self._s.lock:
            self._check().refresh()
            s = self._check(origin)
            for p in s.children:
                _group_signal(p, sig)
            s.transition(dest)
        return self

    def stop(self, timeout=2.0):
        if not 0 <= timeout <= 120:
            raise ValueError('Stop timeout must be between 0 and 120 seconds')
        with self._s.lock:
            s = self._check()
            if s.state in ('destroyed','stopped'):
                return self
            try:
                s.transition('stopping')
            finally:
                # Audit storage failure must not skip termination.
                try:
                    s.cleanup(timeout)
                except Exception as exc:
                    s.last_error = str(exc)
                    s.transition('failed', reason=s.last_error)
                    raise
            try:
                s.transition('stopped')
            except Exception as exc:
                s.last_error = str(exc)
                s.state = 'failed'
                raise
        return self

    def restart(self):
        with self._s.lock:
            return self.stop().start()

    def destroy(self):
        with self._s.lock:
            s = self._check()
            if s.state == 'destroyed':
                return
            self.stop()
            if s.path.is_symlink() or s.path.name != s.id or (s.path/'.aether').read_text() != s.id:
                raise LifecycleError('Profile marker mismatch; no deletion attempted')
            shutil.rmtree(s.path)
            s.state = 'destroyed'


class Fleet:
    """One trusted supervisor. Keep the fleet object; do not share its root with another writer."""
    def __init__(self, root, *, backend='qt-offscreen', drivers=None, launcher=sp.Popen,
                 isolation='trusted-process', trusted_payloads=()):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._backend = backend
        self._drivers = {'qt-offscreen':Offscreen(), 'xvfb':Xvfb(), **(drivers or {})}
        if isolation not in ('trusted-process','offline'):
            raise ValueError('Unknown isolation mode')
        if isolation == 'offline':
            if launcher is not sp.Popen or drivers or backend != 'qt-offscreen':
                raise ValueError('Offline mode only supports the bundled Qt launcher')
            launcher = OfflineLauncher(trusted_payloads)
        elif trusted_payloads:
            raise ValueError('trusted_payloads requires isolation=offline')
        self._isolation = isolation
        self._launcher = launcher
        self._admission = Admission(self.root)
        self._items = {}
        self._lock = threading.Lock()
        self._closed = False

    def create(self, owner, task, *, backend=None, width=1024, height=640):
        _identity(owner); _identity(task)
        if not all(type(n) is int and 64 <= n <= 8192 for n in (width, height)):
            raise ValueError('Surface dimensions must be integers within 64..8192')
        if self._isolation == 'offline' and backend not in (None,'qt-offscreen'):
            raise ValueError('Offline profile does not mount any external display')
        driver = self._drivers[backend or self._backend]
        with self._lock:
            if self._closed:
                raise LifecycleError('Fleet closed')
            uid = uuid.uuid4().hex
            path = self.root / uid
            path.mkdir(mode=0o700)
            try:
                (path/'.aether').write_text(uid)
                for leaf in ('home','run','data','cache','config','state','logs','tmp','evidence'):
                    (path/leaf).mkdir(mode=0o700)
                s = _Slot(uid,owner,task,path,width,height,driver,self._launcher,self._isolation,self._admission)
                s.transition('created')
            except BaseException:
                shutil.rmtree(path)
                raise
            self._items[uid] = s
            return Box(s)

    def attach(self, box_id, owner, generation=None):
        with self._lock:
            if self._closed:
                raise LifecycleError('Fleet closed')
            s = self._items[box_id]
        with s.lock:
            if s.state == 'destroyed':
                raise KeyError(box_id)
            if s.closed:
                raise LifecycleError('Fleet closed')
            if s.owner != _identity(owner) or (generation is not None and generation != s.generation):
                raise StaleLease('Incorrect owner or generation')
            return Box(s,generation)

    def transfer(self, box_id, owner, new_owner, task, *, generation):
        """Controller-only; transfers a stopped profile including its data."""
        _identity(new_owner); _identity(task)
        handle = self.attach(box_id,owner,generation)
        with handle._s.lock:
            s = handle._check('stopped')
            if generation != s.generation:
                raise StaleLease('Incorrect generation')
            s.lease = secrets.token_hex(16)
            s.owner = new_owner
            s.task = task
            s.generation += 1
            s.transition('stopped', reason='transferred')
            return Box(s)

    def list(self):
        with self._lock:
            slots = list(self._items.values())
        rows = []
        for s in slots:
            with s.lock:
                s.refresh()
                if s.state != 'destroyed':
                    rows.append(s.info())
        return rows

    def close(self):
        """Stop owned processes. Profiles are retained unless explicitly destroyed."""
        with self._lock:
            self._closed = True
            slots = list(self._items.values())
        errors = []
        for s in slots:
            with s.lock:
                s.closed = True
                try:
                    Box(s).stop()
                except Exception as e:
                    errors.append(e)
        if errors:
            raise ExceptionGroup('Failed to stop some boxes', errors)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
