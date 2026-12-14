"""Aether RC2 advisory planner for the measured offline Qt profile. No process control."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
import json
from pathlib import Path
import threading
import time
from typing import Mapping
from uuid import uuid4


@dataclass(frozen=True)
class Cost:
    mib: int = 0
    mcpu: int = 0
    disk_mib: int = 0
    procs: int = 0
    surfaces: int = 0
    encoders: int = 0

    def __post_init__(self):
        for d in fields(self):
            x = getattr(self, d.name)
            if type(x) is not int or x < 0:
                raise ValueError("nonnegative integer required: " + d.name)

    def combine(self, other, op):
        return Cost(**{k: op(getattr(self, k), getattr(other, k)) for k in DIMENSIONS})

    def __add__(self, other):
        return self.combine(other, lambda a, b: a + b)


DIMENSIONS = tuple(f.name for f in fields(Cost))
_CONFIG = json.loads(Path(__file__).with_name("rc1.json").read_text())
BOOT, ACTIVE, VIDEO = (Cost(**_CONFIG[name]) for name in ("startup", "active", "recorder"))


@dataclass(frozen=True)
class Reading:
    """Same-epoch broker reading; free capacity is AFTER safety headroom and active work.

    Observed items must be nonoverlapping usage already charged to that free counter.
    Omit items whose accounting is uncertain; outstanding reservations stay fully debited.
    fleet_limit is advisory resource policy, never advertised as kernel enforcement.
    """
    at_ns: int
    free: Cost
    observed: Mapping[str, Cost]   # launch token -> combined box plus recorder usage
    pressure: bool = False
    unavailable: tuple[str, ...] = ()


@dataclass(frozen=True)
class Entry:
    box: str
    generation: int
    token: str
    plan: Cost
    ready: bool = False
    recorder: str | None = None
    cleanup_pending: bool = False
    recording_pending: bool = False


class Denied(RuntimeError):
    def __init__(self, *reasons):
        self.reasons = tuple(reasons)
        super().__init__(", ".join(self.reasons))


class Ledger:
    """One supervisor owns one ledger. Never hold this lock across worker I/O."""

    def __init__(self, fleet_limit: Cost, *, age_ms=1500, clock=time.monotonic_ns):
        if type(age_ms) is not int or age_ms <= 0:
            raise ValueError("age_ms")
        self._lock = threading.Lock()
        self._limit = fleet_limit
        self._clock = clock
        self._age_ns = age_ms * 1_000_000
        self._entries = {}
        self._retired = {}
        self._last_sample = -1

    def _entry(self, ticket: Entry):
        state = self._entries.get(ticket.box)
        if not state or (state.generation, state.token) != (ticket.generation, ticket.token):
            raise Denied("STALE_LAUNCH")
        return state

    def _account(self, reading: Reading, candidate=None):
        if (type(reading.at_ns) is not int or reading.at_ns < self._last_sample
                or not 0 <= self._clock() - reading.at_ns <= self._age_ns):
            raise Denied("STALE_OR_INVALID_SAMPLE")
        self._last_sample = reading.at_ns
        entries = self._entries.copy()
        if candidate is not None:
            entries[candidate.box] = candidate
        denied = ["PRESSURE"] if reading.pressure else []
        # Do not credit values for previous generations, absent workers or new starts.
        observed = dict(reading.observed)
        valid = {s.token for s in self._entries.values()}
        if not set(observed).issubset(valid):
            raise Denied("UNMATCHED_OBSERVATION")
        plan = actual = charge = outstanding = Cost()
        for s in entries.values():
            use = observed.get(s.token, Cost())
            if not isinstance(use, Cost):
                raise ValueError("invalid observed usage")
            plan += s.plan
            actual += use
            charge += s.plan.combine(use, max)
            outstanding += s.plan.combine(use, lambda p, u: max(0, p-u))
        for d in DIMENSIONS:
            if d in reading.unavailable and getattr(charge, d):
                denied.append("UNKNOWN:" + d)
            if getattr(charge, d) > getattr(self._limit, d):
                denied.append("POLICY:" + d)
            if getattr(outstanding, d) > getattr(reading.free, d):
                denied.append("PRESSURE:" + d)
        return dict(mode="ADVISORY", fleet_limit=asdict(self._limit),
                    free=asdict(reading.free), reserved=asdict(plan),
                    observed=asdict(actual), charged=asdict(charge),
                    outstanding=asdict(outstanding), denied=denied,
                    active_entries=len(entries),
                    cleanup_pending=sum(s.cleanup_pending for s in entries.values()),
                    recording_pending=sum(s.recording_pending for s in entries.values()),
                    hard_cpu="UNKNOWN", gpu="UNKNOWN", hard_quota=False)

    def _commit(self, candidate, reading):
        reasons = self._account(reading, candidate)["denied"]
        if reasons:
            raise Denied(*reasons)
        self._entries[candidate.box] = candidate
        return candidate

    def inspect(self, reading: Reading):
        with self._lock:
            return self._account(reading)

    def begin(self, box: str, generation: int, reading: Reading, *,
              disk_mib: int, hard=False, gpu=False, profile="qt-offline-1024x640"):
        """Reserve BEFORE launching. disk_mib includes planned evidence and workspace."""
        if not isinstance(box, str) or not box or type(generation) is not int or generation < 1:
            raise ValueError("invalid box identity")
        if type(disk_mib) is not int or disk_mib <= 0:
            raise ValueError("disk_mib must be a positive planned budget")
        if hard or gpu or profile != "qt-offline-1024x640":
            raise Denied("UNKNOWN:HARD_QUOTA" if hard else
                         "UNKNOWN:GPU" if gpu else "UNCALIBRATED_PROFILE")
        with self._lock:
            if box in self._entries:
                raise Denied("BOX_BUSY")
            old = self._retired.get(box)
            if old and generation <= old.generation:
                raise Denied("STALE_GENERATION")
            new = Entry(box, generation, uuid4().hex, replace(BOOT, disk_mib=disk_mib))
            return self._commit(new, reading)

    def ready(self, ticket: Entry):
        """Call only after the broker observes live app plus first real frame."""
        with self._lock:
            s = self._entry(ticket)
            if s.cleanup_pending:
                raise Denied("CLEANUP_PENDING")
            if not s.ready:
                s = replace(s, ready=True, plan=replace(ACTIVE, disk_mib=s.plan.disk_mib))
                self._entries[s.box] = s
            return s

    def start_video(self, ticket: Entry, reading: Reading, *, disk_mib: int, fps=10):
        if type(fps) is not int or fps != 10:
            raise Denied("UNCALIBRATED_FPS")
        if type(disk_mib) is not int or disk_mib <= 0:
            raise ValueError("recorder needs a positive planned storage budget")
        with self._lock:
            s = self._entry(ticket)
            if s.cleanup_pending or not s.ready or s.recorder:
                raise Denied("NOT_RECORDABLE")
            new = replace(s, recorder=uuid4().hex,
                          plan=s.plan + replace(VIDEO, disk_mib=disk_mib))
            return self._commit(new, reading)

    def finish_video(self, recording: Entry, *, finalized: bool):
        """Keep disk reservations for the retained clip until the box is retired."""
        with self._lock:
            s = self._entry(recording)
            if not s.recorder or s.recorder != recording.recorder:
                raise Denied("STALE_RECORDER")
            if finalized is not True:
                s = replace(s, recording_pending=True)
            else:
                s = replace(s, recorder=None, recording_pending=False,
                            plan=replace(ACTIVE, disk_mib=s.plan.disk_mib))
            self._entries[s.box] = s
            return s

    def retire(self, ticket: Entry, *, scope_empty: bool):
        """Only release on confirmed tree/storage cleanup and finalized recording."""
        with self._lock:
            done = self._retired.get(ticket.box)
            if done and done.token == ticket.token and done.generation == ticket.generation:
                return False
            s = self._entry(ticket)
            if scope_empty is not True or s.recorder:
                self._entries[s.box] = replace(s, cleanup_pending=True)
                raise Denied("CLEANUP_PENDING")
            del self._entries[s.box]
            self._retired[s.box] = s
            return True
