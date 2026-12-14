"""Opt-in scripted three-client experiment; acts only on the supplied offline note."""
from __future__ import annotations
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import select
import struct
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from authority import Authority, SLOTS
from plan import choose

now = time.monotonic_ns


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def save(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def ticks(pid):
    try:
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])
    except FileNotFoundError:
        return None


class Child:
    def __init__(self, authority, seat, live=False):
        self.seat = seat
        self.buffer = bytearray()
        self.end = False
        ends = authority.issue(seat)
        self.session = authority.sessions[seat]
        child_r, parent_w = os.pipe()
        parent_r, child_w = os.pipe()
        self.r, self.w = parent_r, parent_w
        try:
            self.proc = subprocess.Popen(["/usr/bin/python3", "-I", "-B", "-u", str(ROOT / ("choice_client.py" if live else "seat.py"))],
                close_fds=True, stdin=ends.stdin, stdout=ends.stdout, pass_fds=(child_r, child_w),
                cwd=ROOT, env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8",
                               "JOB_IN": str(child_r), "RESULT_OUT": str(child_w)})
        except BaseException:
            os.close(self.r)
            os.close(self.w)
            raise
        finally:
            os.close(child_r)
            os.close(child_w)
            ends.close()

    def order(self, phase, **fields):
        data = (json.dumps(dict(phase=phase, **fields)) + "\n").encode()
        require(len(data) < 4096 and os.write(self.w, data) == len(data), "Barrier message failed")

    def check(self, stage):
        deadline = time.monotonic() + 20
        while b"\n" not in self.buffer:
            left = deadline - time.monotonic()
            require(left > 0 and select.select([self.r], [], [], left)[0], self.seat + " timed out: " + stage)
            part = os.read(self.r, 65536)
            require(part and len(self.buffer) < 2 << 20, self.seat + " client closed: " + stage)
            self.buffer.extend(part)
        raw, _, self.buffer = self.buffer.partition(b"\n")
        reply = json.loads(raw)
        require(reply["stage"] == stage, "Unexpected client phase")
        return reply

    def close(self, abort=False):
        if self.end:
            return
        self.end = True
        if not abort:
            try:
                self.order("close")
            except BrokenPipeError:
                pass
        os.close(self.w)
        os.close(self.r)
        try:
            rc = self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            rc = self.proc.wait(timeout=5)
        require(self.session.closed.wait(40), "Scope cleanup timeout")
        if not abort:
            require(rc == 0 and self.session.final["reason"] == "eof" and
                    self.session.final["state"] == "destroyed", "Unexpected disconnect")


def overlap(rows, label, plans):
    roles = {p["role"]: seat for seat, p in plans.items()}

    def track(role, suffix, widget):
        matches = [row for row in rows if row["seat"] == roles[role] and
                   row["arguments"].get("op_id") == label + "-" + suffix]
        require(len(matches) == 1, "Missing or duplicate target operation")
        result = matches[0]["data"]
        require(result["receipt"]["state"] == "OBSERVED", "Unobserved operation")
        return result, [e for e in result["events"] if e["widget"] == widget]

    _, drag = track("drag", "drag", "slider")
    require(drag[0]["kind"] == "press" and drag[-1]["kind"] == "release", "Invalid drag endpoints")
    held = [e for e in drag if e["kind"] == "move" and e.get("buttons", 0) & 1]
    require(len(held) >= 3 and drag[0]["time_ns"] < held[0]["time_ns"] <
            held[-1]["time_ns"] < drag[-1]["time_ns"], "Not held")
    clicks = []
    for i in range(plans[roles["click"]]["saves"]):
        _, group = track("click", "save" + str(i), "button")
        require([e["kind"] for e in group] == ["press", "release"], "Incomplete click")
        clicks.append([e["time_ns"] for e in group])
    require(held[0]["time_ns"] < clicks[0][0] < clicks[-1][-1] < held[-1]["time_ns"],
            "Click did not occur during slider motion")
    start, end = clicks[0][-1], clicks[-1][0]
    positions = {e["x"] for e in held if start < e["time_ns"] < end}
    require(len(positions) >= 2, "No distinct slider positions")
    typed = []
    prior = None
    for i, part in enumerate(plans[roles["type"]]["parts"]):
        result, group = track("type", "part" + str(i), "entry")
        actual = [e for e in group if e["kind"] in ("input", "key") and e.get("text")]
        require("".join(e["text"] for e in actual) == part, "Non-text keys or incomplete typing")
        require(start < actual[0]["time_ns"] <= actual[-1]["time_ns"] < end, "Typing outside clicks")
        require(result["text"].endswith(part) and (prior is None or prior + part == result["text"]),
                "No genuine text change")
        prior = result["text"]
        typed.append([actual[0]["time_ns"], actual[-1]["time_ns"], len(actual)])
    return dict(roles=roles, drag_ns=[drag[0]["time_ns"], drag[-1]["time_ns"]],
                held_moves=len(held), distinct_held_x_between_clicks=len(positions),
                clicks_ns=clicks, text_events_ns_and_count=typed)


class Exercise:
    def __init__(self, folder, fleet, fault):
        self.out = folder
        self.report = {"utc": datetime.now(timezone.utc).isoformat(), "instrumented_exit": fault,
                       "classification": "scripted local MCP clients; synthetic Qt only",
                       "host_pid": os.getpid(), "source_manifest": sha((ROOT / "SOURCE.sha256").read_bytes()),
                       "seats": {}, "stages": {}, "disconnects": {}}
        self.fault = fault
        self.children = {}
        self.homes = {}
        self.refs = {}
        self.rows = []
        self.lock = threading.Lock()
        self.authority = Authority(fleet, test_worker_exit=fault, audit=self.audit)
        self.broker = self.authority.broker
        self.report["broker_id"] = self.broker.id
        self.expected = {s: {"text": "", "slider": 0, "saves": 0} for s in SLOTS}

    def audit(self, row):
        with self.lock:
            self.rows.append(row)

    def capture(self, seat, label, record):
        buf = base64.b64decode(record.pop("png"), validate=True)
        require(buf[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", buf[16:24]) == (1024, 640), "PNG dimensions")
        path = f"{label}-{seat}.png"
        digest = sha(buf)
        with self.lock:
            accepted = [r["data"]["sha256"] for r in self.rows if r["seat"] == seat
                        and r["action"] == "capture" and "sha256" in r["data"]]
        require(accepted and digest == accepted[-1], "Capture does not match server")
        (self.out / path).write_bytes(buf)
        record.update(png_file=path, png_sha256=digest)

    def identity(self, seat):
        c = self.children[seat]
        actor = self.broker._actors[self.refs[seat]["box_id"]]
        app = actor.app
        require(app._child.poll() is None and c.proc.poll() is None, "Not live")
        result = dict(client_pid=c.proc.pid, client_start=ticks(c.proc.pid), leader_pid=app.pid,
                      leader_start=ticks(app.pid), box_id=actor.box.id, generation=actor.box.generation)
        if self.fault:
            result["worker"] = json.loads((self.homes[seat] / ".worker").read_text())
            require(result["worker"]["box_id"] == actor.box.id, "Wrong app identity")
        return result

    def inventory(self, seats):
        rows = self.broker._fleet.list()
        require({row["box_id"] for row in rows} == {self.refs[s]["box_id"] for s in seats}, "Fleet split")
        require(len({row["owner"] for row in rows}) == len(seats), "Shared owner")
        for row in rows:
            actor = self.broker._actors[row["box_id"]]
            require(row["owner"] == actor.owner and row["generation"] == 1, "Wrong owner")
        ledger = self.broker.status()
        require(ledger["active_entries"] == len(seats), "Ledger mismatch")
        return dict(at_ns=now(), owner_count=len(seats), boxes=sorted(row["box_id"] for row in rows),
                    broker_id=self.broker.id, ledger=ledger)

    def launch(self, live=False):
        for s in SLOTS:
            self.children[s] = Child(self.authority, s, live=live)
        for s, c in self.children.items():
            ready = c.check("ready")
            self.capture(s, "initial", ready)
            grant = ready["grant"]
            require(grant["seat"] == s and grant["box_id"] == c.session.scope.grant.box_id
                    and ready["broker"] == self.broker.id and ready["pid"] == c.proc.pid, "Identity mismatch")
            self.refs[s] = {k: grant[k] for k in ("box_id", "generation")}
            self.homes[s] = self.broker.root / grant["box_id"] / "home"
            self.report["seats"][s] = dict(ready=ready, identity=self.identity(s))
        for key in ("client_pid", "leader_pid"):
            require(len({self.report["seats"][s]["identity"][key] for s in SLOTS}) == 3, "Duplicate child")
        require(len({c.session.scope.grant.session_id for c in self.children.values()}) == 3, "Duplicate grant")
        self.report["initial"] = self.inventory(SLOTS)
        self.report["all_ready_ns"] = now()
        for s, c in self.children.items():
            c.order("probe", refs={k: v for k, v in self.refs.items() if k != s})
        for s, c in self.children.items():
            self.report["seats"][s]["negative"] = c.check("probed")
            require(not (self.homes[s] / "work-note.txt").exists(), "Cross-box mutation")
        try:
            self.authority.issue("A")
        except PermissionError:
            self.report["duplicate_issue_denied"] = True
        else:
            raise RuntimeError("Slot reissued")

    def snapshot(self, s, label, expected):
        path = self.homes[s] / "work-note.txt"
        require(path.is_file() and not path.is_symlink(), "Missing note")
        data = path.read_bytes()
        require(data == (expected + "\n").encode(), "File bytes do not match")
        filename = label + "-" + s + ".txt"
        (self.out / filename).write_bytes(data)
        return dict(file=filename, bytes=len(data), sha256=sha(data), read_ns=now())

    def trial(self, label, seats, n=0, exit_expected=False):
        stage = self.report["stages"][label] = {"issued_ns": now(), "committed": {}, "results": {}}
        plans = {}
        for s in seats:
            self.check_identity(s)
            nonce = secrets.token_hex(16)
            status = self.expected[s]
            plans[s] = choose(nonce, self.refs[s], n, s, status["text"], status["slider"])
            self.children[s].order("trial", label=label, nonce=nonce, n=n, exit_expected=exit_expected)
        for s in seats:
            commit = self.children[s].check("committed")
            status = self.expected[s]
            require(commit["plan"] == plans[s] and commit["prior"] == status["text"] and
                    commit["slider"] == status["slider"] and commit["saves"] == status["saves"], "Bad commitment")
            stage["committed"][s] = commit
        stage["prepared_after_ns"] = now()
        for s in seats:
            self.children[s].order("prepare")
        for s in seats:
            self.children[s].check("prepared")
            prior = self.expected[s]["text"]
            path = self.homes[s] / "work-note.txt"
            require((not path.exists() if not prior else path.read_bytes() == (prior + "\n").encode()),
                    "An unsaved edit reached the file")
        start = stage["scheduled_ns"] = now() + 100_000_000
        for s in seats:
            self.children[s].order("go", time_ns=start)
        for s in seats:
            plan = plans[s]
            status = self.expected[s]
            status.update(text=status["text"] + "".join(plan["parts"]), slider=plan["slider"],
                          saves=status["saves"] + plan["saves"])
            result = self.children[s].check("unknown" if exit_expected else "finished")
            stage["results"][s] = result
            if not exit_expected:
                self.check_identity(s)
                self.capture(s, label, result)
                require(all(result[k] == v for k, v in status.items()), "Client report mismatch")
            result["disk"] = self.snapshot(s, label, status["text"])
        if n:
            with self.lock:
                stage["overlap"] = overlap(self.rows, label, plans)

    def check_identity(self, s):
        require(self.identity(s) == self.report["seats"][s]["identity"], "Replaced peer")

    def slow(self, target, peers):
        c = self.children[target]
        c.order("stall")
        row = self.report["slow_reader"] = c.check("paused")
        row["seat"] = target
        stream = c.session.stream
        deadline = time.monotonic() + 3
        while stream.responses.qsize() < 2 and time.monotonic() < deadline:
            time.sleep(.02)
        row["queued_before"] = stream.responses.qsize()
        require(row["queued_before"] >= 2, "No demonstrated backpressure")
        row["verified_ns"] = now()
        self.trial("backpressure", peers)
        row["queued_after"] = stream.responses.qsize()
        require(row["queued_after"] >= 2, "Writer did not remain stalled")
        c.order("drain")
        row["resumed"] = c.check("drained")

    def fault_exit(self, s):
        actor = self.broker._actors[self.refs[s]["box_id"]]
        proc = actor.app._child
        home = self.homes[s]
        self.check_identity(s)
        detail = self.report["fault"] = {"seat": s, "armed_ns": now()}
        (home / ".arm").touch(exist_ok=False)
        self.trial("fault", [s], exit_expected=True)
        detail["exit_code"] = proc.wait(timeout=5)
        detail["confirmed_ns"] = now()
        detail["worker"] = event = json.loads((home / ".exit").read_text())
        initial = self.report["seats"][s]["identity"]["worker"]
        require(all(event[k] == v for k, v in initial.items() if k != "ready_ns"), "Wrong exiting app")
        result = self.report["stages"]["fault"]["results"][s]
        r = result["receipt"]
        require(detail["exit_code"] == 73 and ticks(proc.pid) is None and
                r["started_ns"] <= event["save_callback_ns"] <= r["finished_ns"] <= detail["confirmed_ns"]
                and r["state"] == "UNKNOWN" and event["sha256"] == result["disk"]["sha256"] and
                event["revision"] == self.expected[s]["saves"], "Exit not established")

    def disconnect(self, s, remaining):
        c = self.children[s]
        c.close()
        require(not self.homes[s].parent.exists() and c.session.scope.revoked, "Grant/profile still present")
        denied, _ = c.session.scope.submit("list").result()
        require(denied == {"error": "permission_denied"}, "Revoked channel reusable")
        self.report["disconnects"][s] = {**c.session.final, "after": self.inventory(remaining)}

    def run(self):
        self.launch()
        for n in range(1, 4):
            self.trial("round" + str(n), SLOTS, n)
        pick = secrets.choice(SLOTS)
        peers = [s for s in SLOTS if s != pick]
        self.slow(pick, peers)
        if self.fault:
            self.fault_exit(pick)
            self.trial("afterexit", peers)
        self.disconnect(pick, peers)
        self.trial("aftereof", peers)
        self.disconnect(peers[0], [peers[1]])
        self.trial("last", [peers[1]])
        self.disconnect(peers[1], [])
        with self.lock:
            samples = [r["data"]["sample"] for r in self.rows if "sample" in r["data"]]
        require(samples and all(start <= target <= end for start, target, end in samples), "Clock mismatch")
        self.report["clock"] = {"samples": len(samples), "max_bound_ns": max(end - start for start, _, end in samples)}
        for seat in self.report["seats"].values():
            identity = seat["identity"]
            for key in ("client", "leader"):
                require(ticks(identity[key + "_pid"]) != identity[key + "_start"], "Surviving process")
        self.report["all_six_tracked_leaders_retired"] = True

    def close(self):
        try:
            for child in self.children.values():
                child.close(abort=True)
        finally:
            self.report["final"] = self.authority.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New, private evidence directory")
    parser.add_argument("--exercise-fault", action="store_true", help="Arm a disposable Qt worker's test-only self-exit")
    args = parser.parse_args()
    os.umask(0o077)
    out = args.output.absolute()
    out.mkdir(mode=0o700, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="aether-triad-") as tmp:
        trial = Exercise(out, Path(tmp) / "fleet", args.exercise_fault)
        try:
            try:
                trial.run()
            finally:
                trial.close()
            trial.report["status"] = "PASS_SCRIPTED_QT_ONLY"
        finally:
            trial.report.setdefault("status", "FAILED")
            with (out / "calls.jsonl").open("x") as f:
                for row in trial.rows:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            save(out / "report.json", trial.report)
            with (out / "SHA256SUMS").open("x") as f:
                for path in sorted(out.iterdir()):
                    if path.name != "SHA256SUMS":
                        f.write(sha(path.read_bytes()) + "  " + path.name + "\n")
        print(trial.report["status"])


if __name__ == "__main__":
    main()
