"""One trusted, ephemeral broker. Wire callers never receive Fleet or launch authority."""
from __future__ import annotations

from concurrent.futures import Future
from dataclasses import asdict
import copy
import hashlib
import json
from pathlib import Path
import sys
import threading
import time
from uuid import uuid4

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT), str(ROOT / "rc2-scheduler"), str(ROOT / "rc2-agent-api")]
from runtime import Fleet
from admission import Cost, Denied, Ledger
from demo import advisory_host
import server as legacy

PROFILE = "qt-offline-1024x640"
HEIGHT, WIDTH = 640, 1024
CALIBRATION = "028d48380d8772f47ad334e4b50f5edd6b60fd01aa9364f37a26470ca74fbc6e"
OP = {"op_id": {"type":"string", "pattern":"^[a-zA-Z0-9_-]{1,80}$"}}
TOOLS = {
    "capabilities": ("Read assigned role, session scope and limits.", {}),
    "list": ("List owned boxes. state reflects workload exit or quarantine; box_state is the profile lifecycle. Process presence is not a responsiveness check.", {}),
    "receipt": ("Read the current shared operation receipt by id.", OP),
    "provision": ("Provision and launch an ephemeral, offline 1024x640 Qt note. "
                  "Supply a new op_id; retain the returned box_id and generation.",
                  {**OP, "task":legacy.SPECS["create"][1]["task"]}),
    "destroy": ("Destroy one owned box. Data is erased. Requires a new op_id.",
                {**OP, **legacy.REF}),
}
for name in ("observe","capture","click","type","drag"):
    label, fields = legacy.SPECS[name]
    TOOLS[name] = (label, {**OP, **fields} if name in legacy.INPUT else fields)
TOOLS["append"] = ("Append a short note with an atomic focus action.", TOOLS["type"][1])
MUTATING = frozenset({"provision","destroy","append",*legacy.INPUT})
ACTIONS = frozenset(TOOLS) - {"append"}
PANEL = frozenset(TOOLS) - {"provision","destroy","type"}
# Bound outstanding work and receipt retention, NOT the physical box count.
MAX_PENDING, MAX_RECEIPTS = 16, 4096


def outcome(data, png=None):
    f = Future()
    f.set_result((data, png))
    return f


def validate(name, args):
    if name not in TOOLS or not isinstance(args,dict):
        return False
    # The visual option only extends an already authorized action. Legacy
    # and non-mutating calls retain their original exact parameter sets.
    if name in legacy.INPUT and args.get("visual") is True:
        args={k:v for k,v in args.items() if k!="visual"}
    spec = TOOLS[name][1]
    return args.keys() == spec.keys() and all(legacy.valid(args[k],s) for k,s in spec.items())


class Client:
    """The embedding application grants two channels bound to one opaque scope."""
    def __init__(self, broker, scope, role, allow):
        self.__broker, self.__scope = broker, scope
        self.role, self.allow = role, allow

    def submit(self, name, **kwargs):
        if name not in self.allow or (kwargs.get("visual") is True and "capture" not in self.allow):
            return outcome({"error":"permission_denied"})
        if not validate(name, kwargs):
            return outcome({"error":"invalid_arguments"})
        return self.__broker._submit(self.__scope, self.role, self.allow, name, kwargs)

    def call(self, name, **kwargs):
        return self.submit(name, **kwargs).result(timeout=30)


class _Actor(legacy.Lane):
    """Single actor for every reference to a given box, independent of frontend."""
    def __init__(self, broker, box, owner):
        self.broker, self.owner = broker, owner
        self.ticket = None
        self.locked = False
        self.pending = threading.BoundedSemaphore(MAX_PENDING)
        self.sequence = 0
        self.last_receipt = None
        # Retain the actual owned Popen handle until retirement. Never poll a PID
        # supplied by a caller or read from a persisted state file.
        self._workload = None
        super().__init__(box)

    def _project(self, row):
        """Overlay a non-blocking process sample on the last profile transition.

        Called by list under the broker lock: no actor lock, app message,
        process wait, ledger scan or receipt mutation is permitted here.
        """
        profile = row.get("box_state", row["state"])
        worker = self._workload
        code = worker.poll() if worker is not None else None
        sampled = time.monotonic_ns()
        if worker is None:
            live = "unknown" if profile == "running" else "not_started"
        else:
            live = "alive" if code is None else "exited"
        state = profile
        quarantined = self.locked
        if profile == "running":
            if live == "exited":
                state = "exited" if code == 0 else "failed"
                quarantined = True
            elif self.locked or live != "alive":
                state = "quarantined"
                quarantined = True
        return {**row, "state":state, "box_state":profile, "profile":PROFILE,
                "workload_state":live, "workload_exit_code":code,
                "workload_sample_ns":sampled, "quarantined":quarantined,
                "reservation_held":self.ticket is not None}

    def summary(self):
        return self._project(super().summary())

    def _cleanup(self):
        try:
            self.cleanup()
        finally:
            if self.ticket is not None:
                empty = (not self.box.path.exists() and self.box.state == "destroyed" and
                         not self.box.snapshot()["pids"])
                self.broker._ledger.retire(self.ticket, scope_empty=empty)
                self.ticket = None
        if self.box.path.exists() or self.box.state != "destroyed":
            raise RuntimeError("Incomplete profile cleanup")

    def _step(self, name, args):
        b = self.box
        if self.locked and name != "destroy":
            raise legacy.Rejected("quarantined")
        if name == "provision":
            # Create a reservation before worker launch. No stale grant on failed startup.
            sample = advisory_host(self.broker.root)[0]
            self.ticket = self.broker._ledger.begin(b.id,1,sample,disk_mib=16,profile=PROFILE)
            b.start()
            self.app = legacy.Computer(b, timeout=10, qt_factory=self.broker._factory)
            self._workload = self.app._child
            self.app.screen_png()
            spec = self.app.describe()
            if (spec["width"], spec["height"], spec["task"], spec["box_id"],
                    spec["generation"]) != (WIDTH, HEIGHT, b.task, b.id, "1"):
                raise RuntimeError("Unexpected app response")
            self.ticket = self.broker._ledger.ready(self.ticket)
            return self.summary(), None
        if name == "destroy":
            if args["generation"] != b.generation:
                raise legacy.Rejected("stale_generation")
            if b.state == "destroyed":
                raise legacy.Rejected("unknown_box")
            self._cleanup()
            return self.summary(), None
        # A worker may exit while idle, without ever producing a failed
        # operation. Do not send fresh input to that dead generation.
        if args["generation"] != b.generation:
            raise legacy.Rejected("stale_generation")
        if self._workload is None or self._workload.poll() is not None:
            self.locked = True
            raise legacy.Rejected("quarantined")
        if name in ("append","type"):
            # Both public commands promise APPEND, not insertion at the current caret.
            # Keep graphics.type_text itself selection-aware for lower-level users.
            before,_=super().invoke("observe",args)
            if len(before["text"])+len(args["text"])>512:
                raise legacy.Rejected("entry_too_long")
            if name=="append":
                super().invoke("click",{**args,"target":"entry"})
            if self.app.focused()!="entry":
                raise legacy.Rejected("focus_entry_first")
            self.app.press("End")
            data,png=super().invoke("type",args)
            if data["text"]!=before["text"]+args["text"]:
                raise RuntimeError("Append postcondition not observed")
        else:
            data,png=super().invoke(name,args)
        if name in ("observe","click","type","append","drag"):
            before = time.monotonic_ns()
            if args.get("visual") is True:
                live=self.app._note_visual_state(name,args.get("target"),args["op_id"],self.sequence)
                frame=live["visual"]
                if (frame["box_id"]!=b.id or frame["generation"]!=b.generation or
                        frame["op_id"]!=args["op_id"] or frame["sequence"]!=self.sequence or
                        frame["action"]!=name or frame["saved_revision"]!=live["saved_revision"] or
                        not before<=frame["rendered_ns"]<=live["clock_ns"]):
                    raise RuntimeError("Frame provenance mismatch")
                frame["broker_id"]=self.broker.id
                meta={k:v for k,v in frame.items() if k!="data"}
                frame["binding_sha256"]=hashlib.sha256(json.dumps(meta,sort_keys=True,
                    separators=(",",":")).encode("ascii")).hexdigest()
                data["visual"]=frame
            else:
                live = self.app.state(history=128)
            data["sample"] = [before, live["clock_ns"], time.monotonic_ns()]
            # Only the scoped, synthetic note's own callbacks; no host input.
            data["events"] = live["events"][-128:]
            data.update({k:live[k] for k in ("dirty","saved_revision","status_text")})
            if name=="click" and args["target"]=="button" and (
                    live["dirty"] is not False or not (live["status_text"] or "").startswith("Saved")):
                raise RuntimeError("Save acknowledgement unavailable")
        return data,png

    def run(self, name, args, op):
        now = time.monotonic_ns
        self.sequence += 1
        if op:
            self.broker._publish(op, state="DISPATCHED", sequence=self.sequence,
                                 started_ns=now(), box_id=self.box.id)
        status, data, raw = "OBSERVED", {}, None
        try:
            data, raw = self._step(name,args)
        except legacy.Rejected as e:
            status, data = "REJECTED", {"error": str(e)}
        except Denied as e:
            if name == "provision" and self.ticket is None:
                status, data = "REJECTED", {"error":"admission_denied","reasons":list(e.reasons)}
            else:
                self.locked = True
                status, data = "UNKNOWN", {"error":"cleanup_pending"}
        except Exception:
            # No automatic retries after a potentially dispatched write.
            self.locked = True
            status, data = "UNKNOWN", {"error":"outcome_unknown"}
        if name == "provision" and status != "OBSERVED":
            try:
                self._cleanup()
            except Exception:
                self.locked = True
                status, data = "UNKNOWN", {"error":"cleanup_pending"}
        summary = self.summary()
        # Do not overwrite the fresh lifecycle with an earlier action sample.
        data = {**data,**summary}
        with self.broker._lock:
            self.last = summary
            if op:
                fields = dict(state=status, generation=self.box.generation, finished_ns=now())
                if "error" in data:
                    fields["error"] = data["error"]
                self.broker._publish(op, **fields)
                data["receipt"] = dict(op["public"])
                self.last_receipt = dict(op["public"])
            elif self.last_receipt:
                data["last_receipt"] = dict(self.last_receipt)
            if summary["state"] == "destroyed" and not self.ticket:
                self.broker._actors.pop(self.box.id,None)
                self.queue.shutdown(wait=False)
        return data, raw


class Broker:
    """One process, one offline Fleet and one reservation ledger for all channels."""
    def __init__(self, root, *, limit=None, test_worker_exit=False):
        self.root = Path(root).resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=False)
        if hashlib.sha256((ROOT/"rc2-scheduler"/"rc1.json").read_bytes()).hexdigest()!=CALIBRATION:
            raise RuntimeError("Unsupported admission calibration")
        first, self.host = advisory_host(self.root)
        self._ledger = Ledger(limit if limit is not None else first.free)
        # Closed allowlist. Never select a factory from a client request or task.
        self._factory = ROOT / "exit_fixture.py" if test_worker_exit else None
        self._fleet = Fleet(self.root, isolation="offline",
                            trusted_payloads=[self._factory] if self._factory else ())
        self._lock = threading.RLock()
        self._actors, self._ops = {}, {}
        self._closed = False
        self.metrics = {}
        self.id = uuid4().hex

    def pair(self):
        """Called by trusted launcher, not available as a tool."""
        scope = uuid4().hex
        with self._lock:
            self._ops[scope] = {}
        return Client(self,scope,"panel",PANEL), Client(self,scope,"mcp",ACTIONS)

    def _publish(self, op, **changes):
        with self._lock:
            op["public"].update(changes)

    def _submit(self, owner, role, allowed, name, args):
        # No wait for a Qt action, frame, scheduler sample or response transport here.
        with self._lock:
            if self._closed:
                return outcome({"error":"closed"})
            if name=="capabilities":
                return outcome(dict(broker_id=self.id, role=role, allowed=sorted(allowed),
                    profile=PROFILE, scope="cooperative-qt-note-only", width=WIDTH, height=HEIGHT,
                    isolation="offline", admission="advisory", reservation="per-live-box",
                    ledger_calibration=CALIBRATION, hard_quota=False, durable_recovery=False,
                    arbitrary_execution=False, desktop=False, browser=False, network=False))
            ops = self._ops[owner]
            if name=="list":
                active = {}
                for op in ops.values():
                    r=op["public"]
                    if r["state"] in ("DISPATCHED","ENQUEUED"):
                        active.setdefault(r["box_id"],dict(r))
                rows=[dict(a._project(a.last),pending=active.get(a.box.id)) for a in self._actors.values()
                      if a.owner==owner and a.last["state"]!="created"]
                return outcome(dict(broker_id=self.id,boxes=rows))
            op_id = args.get("op_id")
            existing = ops.get(op_id)
            if name=="receipt":
                return outcome({"receipt":dict(existing["public"])} if existing else {"error":"unknown_receipt"})
            if name in MUTATING:
                stamp = hashlib.sha256(json.dumps([name,args],sort_keys=True).encode()).digest()
                if existing:
                    if stamp != existing["stamp"]:
                        return outcome({"error":"op_id_conflict"})
                    # Never submit a duplicate. Return the existing outcome via receipt.
                    return outcome({"error":"already_recorded","receipt":dict(existing["public"])})
                if len(ops)>=MAX_RECEIPTS:
                    return outcome({"error":"receipt_capacity"})
            if name=="provision":
                try:
                    b = self._fleet.create(owner,args["task"],width=WIDTH,height=HEIGHT)
                    actor = _Actor(self,b,owner)
                    self._actors[b.id]=actor
                except Exception:
                    return outcome({"error":"provision_failed"})
            else:
                actor = self._actors.get(args["box_id"])
                if not actor or owner!=actor.owner:
                    return outcome({"error":"unknown_box"})
            if not actor.pending.acquire(blocking=False):
                return outcome({"error":"busy"})
            op = None
            if name in MUTATING:
                op=ops[op_id]={"stamp":stamp, "public":dict(op_id=op_id, broker_id=self.id,
                       source=role, action=name, state="ENQUEUED", box_id=actor.box.id,
                       expected_generation=args.get("generation",0), accepted_ns=time.monotonic_ns())}
            try:
                future = actor.queue.submit(actor.run,name,args,op)
            except Exception:
                actor.pending.release()
                if op:
                    self._publish(op,state="UNKNOWN",error="submission_failed")
                return outcome({"error":"submission_failed"})
            future.add_done_callback(lambda _: actor.pending.release())
            return future

    def status(self):
        # Trusted launcher only. Client list results do not expose another scope.
        return self._ledger.inspect(advisory_host(self.root)[0])

    def close(self):
        with self._lock:
            if self._closed:
                return self.metrics
            self._closed = True
            living = list(self._actors.values())
        errors = []
        for a in living:
            a.queue.shutdown(wait=True)
            try:
                if a.box.state!="destroyed" or a.ticket:
                    a._cleanup()
            except Exception:
                errors.append(a.box.id)
        self._fleet.close()
        self.metrics = {"cleanup_pending":errors, "profiles":len(list(self.root.iterdir())),
                        "ledger":self.status()}
        if errors or self.metrics["profiles"] or self.metrics["ledger"]["active_entries"]:
            raise RuntimeError("Unconfirmed cleanup")
        self.root.rmdir()
        return copy.deepcopy(self.metrics)
