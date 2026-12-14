"""One trusted broker journal per logical box; no local listeners, no PID adoption."""
from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from hashlib import sha256
import hmac
import json
from pathlib import Path
import secrets
import sqlite3
import time


class Refused(RuntimeError):
    """Wrong lease, request-id conflict, or unsafe transition."""


class Unconfirmed(RuntimeError):
    """There is no fresh proof. Never infer that the guest stopped or retry input."""


class Quarantined(Unconfirmed):
    """A prior missing response fenced mutations for this generation."""


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':'))


def nonce():
    return secrets.token_hex(16)


@dataclass(frozen=True)
class Ticket:
    """Held privately by the trusted controller and its guardian, never the guest."""
    logical_id: str
    owner: str
    task: str
    generation: int
    instance: str
    secret: str = field(repr=False)

    def bind(self):
        return dict(logical_id=self.logical_id, owner=self.owner, task=self.task,
                    generation=self.generation, instance=self.instance)

    def mac(self, purpose, data):
        payload = encode([purpose, self.bind(), data]).encode()
        return hmac.digest(bytes.fromhex(self.secret), payload, 'sha256').hex()


class Journal:
    """Call from a trusted private directory with Linux advisory locking and fsync."""
    def __init__(self, directory):
        self.root = Path(directory)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.root.is_symlink() or self.root.stat().st_mode & 0o077:
            raise Refused("Journal needs a private broker-owned directory")
        self.db = self.root / 'journal.sqlite'
        if self.db.is_symlink():
            raise Refused("Refusing redirected journal")
        with contextlib.closing(sqlite3.connect(self.db, timeout=3)) as c:
            c.executescript("""
            PRAGMA synchronous=FULL;
            CREATE TABLE IF NOT EXISTS generations(
               gen INTEGER PRIMARY KEY, identity TEXT NOT NULL, verifier TEXT NOT NULL,
               phase TEXT NOT NULL, final TEXT, proof TEXT);
            CREATE TABLE IF NOT EXISTS requests(
               seq INTEGER PRIMARY KEY, gen INTEGER NOT NULL, id TEXT NOT NULL,
               kind TEXT NOT NULL, deadline_ns INTEGER NOT NULL, mac TEXT NOT NULL,
               stage TEXT NOT NULL, receipt TEXT, proof TEXT, UNIQUE(gen,id));
            CREATE TABLE IF NOT EXISTS events(
               seq INTEGER PRIMARY KEY, gen INTEGER NOT NULL, at_ns INTEGER NOT NULL,
               name TEXT NOT NULL, op_id TEXT, detail TEXT NOT NULL);
            """)

    @contextlib.contextmanager
    def txn(self):
        with contextlib.closing(sqlite3.connect(self.db, timeout=3, isolation_level=None)) as c:
            c.row_factory = sqlite3.Row
            c.execute('PRAGMA synchronous=FULL')
            c.execute('BEGIN IMMEDIATE')
            try:
                yield c
            except BaseException:
                c.rollback()
                raise
            c.commit()

    @staticmethod
    def _event(c, t, name, op=None, **detail):
        c.execute('INSERT INTO events(gen, at_ns, name, op_id, detail) VALUES(?,?,?,?,?)',
                  (t.generation, time.time_ns(), name, op, encode(detail)))

    @staticmethod
    def _auth(c, t):
        r = c.execute('SELECT * FROM generations ORDER BY gen DESC LIMIT 1').fetchone()
        if r is None or r['identity'] != encode(t.bind()) or not hmac.compare_digest(
                r['verifier'], t.mac('verifier', None)):
            raise Refused("Wrong ticket, box or stale generation")
        return r

    def create(self, owner, task, previous=None):
        if not all(isinstance(s,str) and 0 < len(s.strip()) <= 256 for s in (owner,task)):
            raise ValueError("Supply nonempty owner and task labels")
        with self.txn() as c:
            if previous is None:
                if c.execute('SELECT 1 FROM generations').fetchone():
                    raise Refused("Box already exists")
                logical_id, gen = nonce(), 1
            else:
                r = self._auth(c, previous)
                if (r['phase'] != 'CLOSED' or not r['final'] or not r['proof'] or
                    not hmac.compare_digest(r['proof'], previous.mac('final',r['final'])) or
                    json.loads(r['final'])['phase'] != 'CLOSED'):
                    raise Refused("Require a signed confirmed close before a new generation")
                logical_id, gen = previous.logical_id, previous.generation + 1
            t = Ticket(logical_id,owner,task,gen,nonce(),secrets.token_hex(32))
            c.execute('INSERT INTO generations VALUES(?,?,?,"ARMED",NULL,NULL)',
                      (gen, encode(t.bind()), t.mac('verifier',None)))
            self._event(c,t,'ARMED',identity=t.bind())
            return t

    def transition(self, t, old, new, **facts):
        if (old,new) not in {('ARMED','STARTING'),('STARTING','READY')}:
            raise Refused("Only an initial guardian can boot")
        with self.txn() as c:
            if self._auth(c,t)['phase'] != old:
                raise Refused("Guardian already claimed or not launchable")
            c.execute('UPDATE generations SET phase=? WHERE gen=?',(new,t.generation))
            self._event(c,t,new,**facts)

    def submit(self, t, op, kind, ttl=5):
        if kind not in ('PROBE','SAVE','CLOSE') or not isinstance(op,str) or not 1 <= len(op) <= 100:
            raise Refused("Unsupported request or ID")
        if not 0 < ttl <= 60:
            raise Refused("Out-of-range request deadline")
        with self.txn() as c:
            r = self._auth(c,t)
            prior = c.execute('SELECT * FROM requests WHERE gen=? AND id=?',
                              (t.generation,op)).fetchone()
            if prior is not None:
                if prior['kind'] != kind:
                    raise Refused("Request ID reused with different operation")
                return prior['stage']
            if r['phase'] == 'QUARANTINED':
                raise Quarantined('No new command until confirmed retirement')
            if r['phase'] != 'READY':
                raise Unconfirmed('No ready guardian')
            if kind != 'PROBE' and c.execute(
                "SELECT 1 FROM requests WHERE gen=? AND stage='DISPATCHED' LIMIT 1",
                (t.generation,)).fetchone():
                raise Unconfirmed('Outstanding dispatch: resolve it before a new mutation')
            deadline = time.time_ns() + int(ttl*1e9)
            mac = t.mac('request',[op,kind,deadline])
            c.execute('INSERT INTO requests(gen,id,kind,deadline_ns,mac,stage) '
                      'VALUES(?,?,?,?,?,"QUEUED")',(t.generation,op,kind,deadline,mac))
            self._event(c,t,'QUEUED',op,kind=kind,deadline_ns=deadline)
            return 'QUEUED'

    def _quarantine(self,t,op):
        """Persist the fence before reporting missing proof; never touch a PID."""
        with self.txn() as c:
            phase = self._auth(c,t)['phase']
            if phase != 'READY':
                return
            c.execute("UPDATE generations SET phase='QUARANTINED' WHERE gen=?",
                      (t.generation,))
            self._event(c,t,'QUARANTINED',op,reason='missing-confirmation')
            # No queued work may run once proof is lost. A committed dispatch
            # may already have acted; only the original guardian can confirm it.
            queued = c.execute("SELECT * FROM requests WHERE gen=? AND stage='QUEUED' "
                               "ORDER BY seq",(t.generation,)).fetchall()
            for row in queued:
                self._receipt(c,t,row,'CANCELLED',{'reason':'quarantined'})

    def claim(self, t):
        """Commit one dispatch intent before performing any side effect."""
        with self.txn() as c:
            phase = self._auth(c,t)['phase']
            if phase == 'QUARANTINED':
                raise Quarantined('No further dispatch is allowed')
            if phase != 'READY':
                raise Refused("Guardian not ready")
            q = c.execute('SELECT * FROM requests WHERE gen=? AND stage IN '
                          '("QUEUED","DISPATCHED") ORDER BY seq LIMIT 1',
                          (t.generation,)).fetchone()
            if q is None:
                return None
            op, kind, deadline = q['id'],q['kind'],q['deadline_ns']
            if q['stage'] != 'QUEUED':
                raise Unconfirmed("Unfinished dispatch; never replay")
            if not hmac.compare_digest(q['mac'],t.mac('request',[op,kind,deadline])):
                raise Refused("Invalid command authentication")
            if deadline <= time.time_ns():
                self._receipt(c,t,q,'EXPIRED',{})
                return None
            c.execute('UPDATE requests SET stage="DISPATCHED" WHERE seq=?',(q['seq'],))
            self._event(c,t,'DISPATCHED',op,kind=kind)
            return op,kind

    def _receipt(self, c, t, q, outcome, facts):
        data = dict(**t.bind(),op_id=q['id'],kind=q['kind'],outcome=outcome,
                    at_ns=time.time_ns(),facts=facts)
        raw = encode(data)
        c.execute('UPDATE requests SET stage=?, receipt=?, proof=? WHERE seq=?',
                  (outcome,raw,t.mac('receipt',raw),q['seq']))
        self._event(c,t,outcome,q['id'],kind=q['kind'],facts=facts)

    def applied(self, t, op, facts):
        with self.txn() as c:
            if self._auth(c,t)['phase'] not in ('READY','QUARANTINED'):
                raise Refused("Guardian no longer ready")
            q = c.execute('SELECT * FROM requests WHERE gen=? AND id=?',
                          (t.generation,op)).fetchone()
            if q is None or q['kind']=='CLOSE' or q['stage']!='DISPATCHED':
                raise Refused("No applicable dispatch")
            self._receipt(c,t,q,'OBSERVED',facts)

    def finish(self, t, cleanup, reason):
        """Atomically close with evidence, cancel queued work and quarantine lost results."""
        with self.txn() as c:
            if self._auth(c,t)['phase'] not in ('STARTING','READY','QUARANTINED'):
                raise Refused("Not the active guardian")
            ok = all(cleanup.get(k) is True for k in ('worker_reaped','profile_absent','fleet_empty'))
            phase = 'CLOSED' if ok else 'CLEANUP_PENDING'
            final = encode(dict(phase=phase,reason=reason,cleanup=cleanup))
            for q in c.execute('SELECT * FROM requests WHERE gen=? AND stage IN '
                               '("QUEUED","DISPATCHED") ORDER BY seq',(t.generation,)).fetchall():
                state = ('CANCELLED' if q['stage']=='QUEUED' else
                         'OBSERVED' if ok and q['kind']=='CLOSE' else 'UNKNOWN')
                self._receipt(c,t,q,state,{'cleanup':cleanup})
            c.execute('UPDATE generations SET phase=?,final=?,proof=? WHERE gen=?',
                      (phase,final,t.mac('final',final),t.generation))
            self._event(c,t,phase,cleanup=cleanup,reason=reason)

    def receipt(self, t, op):
        with self.txn() as c:
            self._auth(c,t)
            q=c.execute('SELECT * FROM requests WHERE gen=? AND id=?',
                        (t.generation,op)).fetchone()
            if not q or q['receipt'] is None:
                return None
            if not hmac.compare_digest(q['proof'],t.mac('receipt',q['receipt'])):
                raise Refused("Untrusted receipt")
            data = json.loads(q['receipt'])
            if data['op_id'] != op or data['kind'] != q['kind'] or any(
                    data[k] != v for k,v in t.bind().items()):
                raise Refused("Misdirected receipt")
            return data

    def call(self, t, kind, op=None, timeout=5):
        if kind == 'PROBE' and op is not None:
            raise Refused('A liveness challenge must be fresh')
        op = nonce() if op is None else op
        until = time.monotonic()+timeout
        self.submit(t,op,kind,ttl=timeout)
        while time.monotonic() < until:
            r = self.receipt(t,op)
            if r and time.monotonic() < until:
                if r['outcome'] != 'OBSERVED':
                    if kind == 'PROBE':
                        self._quarantine(t,op)
                    raise Unconfirmed(f"{op}: {r['outcome']}")
                return r
            time.sleep(.015)
        self._quarantine(t,op)
        raise Unconfirmed(f"{op}: no timely signed receipt; do not replay")

    def reconcile(self,t,timeout=5):
        """Trust a signed final cleanup or a fresh challenge; no PID fallback."""
        with self.txn() as c:
            g=self._auth(c,t)
            if g['phase'] in ('CLOSED','CLEANUP_PENDING'):
                if not g['proof'] or not hmac.compare_digest(
                        g['proof'],t.mac('final',g['final'])):
                    raise Refused("Untrusted cleanup proof")
                data=json.loads(g['final'])
                if data['phase']!=g['phase']:
                    raise Refused("Contradictory terminal phase")
                return dict(**t.bind(),observed=g['phase'],facts=data)
        try:
            checked=self.call(t,'PROBE',timeout=timeout)
        except Unconfirmed as err:
            return dict(**t.bind(),observed='UNKNOWN',reason=str(err))
        return dict(**t.bind(),observed='LIVE',receipt=checked)

    def history(self,t):
        with self.txn() as c:
            self._auth(c,t)
            return [dict(row) | {'detail':json.loads(row['detail'])} for row in
                    c.execute('SELECT * FROM events WHERE gen=? ORDER BY seq',(t.generation,))]


def run_guardian(journal: Journal, ticket: Ticket, lifetime=30):
    """The only holder of live backend handles. No re-opening a process by PID."""
    from runtime import Fleet
    from graphics import Computer
    journal.transition(ticket,'ARMED','STARTING')
    fleet = box = app = None
    reason = 'fault'
    try:
        fleet = Fleet(journal.root/'profiles',isolation='offline')
        box = fleet.create(owner=ticket.owner, task=ticket.task, width=800,height=500)
        box.start()
        app = Computer(box,timeout=5)
        def observe():
            info = app.describe()
            if (info['box_id'],str(info['generation']),info['task']) != (
                    box.id,str(box.generation),ticket.task):
                raise Refused("Surface binding changed")
            note = box.path / 'home' / 'work-note.txt'
            if note.is_symlink():
                raise Refused("Refusing redirected synthetic note")
            return dict(backend_id=box.id,backend_generation=box.generation,
                        clicks=app.state()['clicks'],png_sha256=sha256(app.screen_png()).hexdigest(),
                        note_sha256=sha256(note.read_bytes()).hexdigest() if note.is_file() else None)
        journal.transition(ticket,'STARTING','READY',**observe())
        end = time.monotonic() + lifetime
        while time.monotonic() < end:
            try:
                work = journal.claim(ticket)
            except Quarantined:
                # Respect the existing fixture lifetime. Lost controller proof
                # is neither authority to replay input nor an early close.
                time.sleep(max(0,end-time.monotonic()))
                reason = 'quarantined-lifetime-expired'
                break
            if work is None:
                time.sleep(.025)
                continue
            op,kind = work
            if kind=='CLOSE':
                reason = 'requested'
                break
            if kind=='SAVE':
                clicks = app.state()['clicks']
                text = 'recovered-' + sha256(op.encode()).hexdigest()[:12]
                x,y,w,h=app.describe()['rects']['entry']
                app.click(x+w//2,y+h//2)
                app.press('Ctrl+A')
                app.type_text(text)
                x,y,w,h=app.describe()['rects']['button']
                app.click(x+w//2,y+h//2)
                fact = observe()
                if (fact['clicks']!=clicks+1 or
                    fact['note_sha256']!=sha256((text+'\n').encode()).hexdigest()):
                    raise Unconfirmed('Save click not confirmed')
            else:
                fact = observe()
            journal.applied(ticket,op,fact)
        else:
            reason = 'guardian-lifetime-expired'
    finally:
        facts = dict(worker_reaped=False,profile_absent=False,fleet_empty=False)
        if app is not None:
            try:
                app.close()
                # RC1 exposes a private Popen, not a public cleanup receipt.
                facts['worker_reaped']=app._child.poll() is not None
                facts['child_exit_code']=app._child.returncode
            except Exception as e:
                facts['close_error']=type(e).__name__
        if box is not None:
            try:
                box.destroy()
                facts['profile_absent']=not box.path.exists()
            except Exception as e:
                facts['destroy_error']=type(e).__name__
        if fleet is not None:
            try:
                fleet.close()
                facts['fleet_empty']=not fleet.list()
            except Exception as e:
                facts['fleet_error']=type(e).__name__
        journal.finish(ticket,facts,reason)
