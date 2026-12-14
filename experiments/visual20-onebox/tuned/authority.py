"""Trusted launcher API. Exactly one ephemeral offline Broker and three private slots."""
from __future__ import annotations
from dataclasses import dataclass, asdict
import os
from pathlib import Path
import sys
import threading
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "rc3-broker"))
from broker import Broker, outcome
from control import Stream

SLOTS = ("A", "B", "C")
ACCESS = frozenset(("capabilities", "list", "receipt", "observe", "capture", "click", "type", "drag"))


@dataclass(frozen=True)
class Grant:
    seat: str
    session_id: str   # Public correlation ID, never used as authority.
    box_id: str
    generation: int


@dataclass
class Ends:
    """One pair of anonymous stdio endpoints. Give only to one trusted client."""
    stdin: int    # client reads MCP responses
    stdout: int   # client writes MCP requests

    def close(self):
        for name in ("stdin", "stdout"):
            fd = getattr(self, name)
            if fd != -1:
                os.close(fd)
                setattr(self, name, -1)


class _Scoped:
    allow = ACCESS

    def __init__(self, grant, owner, audit):
        self.grant = grant
        self.owner = owner
        self.audit = audit
        self.lock = threading.Lock()
        self.revoked = False

    def revoke(self):
        with self.lock:
            self.revoked = True

    def submit(self, name, **args):
        started = time.monotonic_ns()
        with self.lock:
            if (self.revoked or name not in self.allow or
                    (args.get("visual") is True and "capture" not in self.allow)):
                return outcome({"error": "permission_denied"})
            if name == "capabilities":
                data, _ = self.owner.call("capabilities")
                data.update(grant=asdict(self.grant), allowed=sorted(self.allow),
                            lifetime="private-pipe-until-eof")
                result = outcome(data)
            else:
                # The paired underlying handle routes by its issuer UUID and
                # validates generation, including foreign or stale references.
                result = self.owner.submit(name, **args)
        if self.audit:
            def record(f):
                data, _ = f.result()
                row = {**data}
                # Keep only events in this operation; later observes also
                # include history. Filtering here prevents duplicate counting.
                events = row.pop("events", [])
                receipt = row.get("receipt", {})
                if name in ("click", "type", "drag") and "started_ns" in receipt:
                    row["events"] = [e for e in events
                                     if receipt["started_ns"] <= e["time_ns"] <= receipt["finished_ns"]]
                self.audit({"seat": self.grant.seat, "session_id": self.grant.session_id,
                            "received_ns": started, "completed_ns": time.monotonic_ns(),
                            "action": name, "arguments": args, "data": row})
            result.add_done_callback(record)
        return result


class _Session:
    def __init__(self, scope, read, write):
        self.scope = scope
        self.stream = Stream(scope, read, write)
        self.thread = threading.Thread(target=self._serve, name="MCP-" + scope.grant.seat)
        self.closed = threading.Event()
        self.final = {}

    def _serve(self):
        try:
            self.stream.run()
        finally:
            self.scope.revoke()
            os.close(self.stream.read_fd)
            os.close(self.stream.write_fd)
            self.final = {"reason": self.stream.exit_reason, "revoked_ns": time.monotonic_ns()}
            try:
                ref = self.scope.grant
                # After revoke there is no producer. Wait for the bounded
                # queue to make space for the final, issuer-owned cleanup.
                deadline = time.monotonic() + 40
                while True:
                    data, _ = self.scope.owner.call("destroy", op_id=uuid4().hex,
                                                   box_id=ref.box_id, generation=ref.generation)
                    if data.get("error") != "busy" or time.monotonic() >= deadline:
                        break
                    time.sleep(.02)
                self.final.update(state=data.get("state"), receipt=data.get("receipt"),
                                  retired_ns=time.monotonic_ns())
            finally:
                self.closed.set()


class Authority:
    """Only the embedding issuer can open an endpoint or control the Fleet."""
    def __init__(self, root, *, test_worker_exit=False, audit=None):
        self.broker = Broker(root, test_worker_exit=test_worker_exit)
        self.sessions = {}
        self.lock = threading.Lock()
        self.audit = audit  # trusted optional synthetic acceptance sink
        self.closed = False

    def issue(self, seat):
        with self.lock:
            if self.closed or seat not in SLOTS or seat in self.sessions:
                raise PermissionError("Slot unavailable")
            _, owner = self.broker.pair()
            data, _ = owner.call("provision", task="Aether / " + seat, op_id="provision-" + seat)
            if data.get("state") != "running" or "error" in data:
                raise RuntimeError("Provision failed: " + str(data.get("error")))
            grant = Grant(seat, uuid4().hex, data["box_id"], data["generation"])
            request_r, request_w = os.pipe()
            try:
                reply_r, reply_w = os.pipe()
            except BaseException:
                os.close(request_r)
                os.close(request_w)
                raise
            try:
                session = _Session(_Scoped(grant, owner, self.audit), request_r, reply_w)
                session.thread.start()
            except BaseException:
                for fd in (request_r, request_w, reply_r, reply_w):
                    os.close(fd)
                raise
            self.sessions[seat] = session
            return Ends(reply_r, request_w)

    def close(self):
        with self.lock:
            self.closed = True
            sessions = list(self.sessions.values())
        for s in sessions:
            s.stream.cancel.set()
        for s in sessions:
            s.thread.join(45)
        result = self.broker.close()
        if any(s.thread.is_alive() or s.final.get("state") != "destroyed" for s in sessions):
            raise RuntimeError("Unconfirmed session retirement")
        return result
