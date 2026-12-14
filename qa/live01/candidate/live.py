"""Issuer-owned PTY exercise, NOT direct agent authentication."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import secrets
import select
import sys
import tempfile
import time
sys.path.insert(0, str(Path(__file__).resolve().parent))
from triad import Exercise, SLOTS, now, overlap, save, require, sha, ticks
from choices import validate, check_review, digest


def unique(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError("Duplicate field")
        result[k] = v
    return result


def relay(phase, validate_one):
    # Only an issuer-held terminal. Never poll a path or listen for connections.
    require(os.isatty(0), "Issuer terminal required")
    until = time.monotonic() + 600
    accepted = {}
    errors = 0
    print("WAIT", phase, "A B C", flush=True)
    while len(accepted) < 3:
        remaining = until - time.monotonic()
        require(remaining > 0 and select.select([0], [], [], remaining)[0], "Issuer timed out")
        raw = os.read(0, 4096)
        require(raw.endswith(b"\n") and len(raw) < 2048, "Terminal closed or oversized")
        if raw == b"STOP\n":
            raise RuntimeError("Issuer stopped exercise")
        try:
            item = json.loads(raw.decode(), object_pairs_hook=unique)
            s = item["s"]
            if s not in SLOTS or s in accepted:
                raise ValueError("Unknown or duplicate seat")
            validate_one(s, item)
        except (ValueError, KeyError, TypeError, RecursionError):
            errors += 1
            print("REJECTED", phase, "check exact fields, seen, action counts and spaces", flush=True)
            require(errors < 6, "Too many rejected messages")
            continue
        accepted[s] = dict(item=item, sha256=digest(item), accepted_ns=now())
        print("RECORDED", phase, s, digest(item), flush=True)
    return accepted


class Live(Exercise):
    def decisions(self, turn):
        label = "live" + str(turn)
        stage = self.report["stages"][label] = dict(issued_ns=now(), cards={}, committed={}, results={})
        for s in SLOTS:
            self.check_identity(s)
            actor = self.broker._actors[self.refs[s]["box_id"]]
            # The issuer can only ask this local test app to draw the next
            # card. All input, reads and captures still use the scoped MCP client.
            card = actor.queue.submit(actor.app._call, "reveal", turn).result(timeout=10)
            require(card["seat"] == s and card["prior"] == self.expected[s]["text"], "Card ownership")
            stage["cards"][s] = card
            self.children[s].order("show")
        for s in SLOTS:
            shown = self.children[s].check("card")
            self.capture(s, "card" + str(turn), shown)
            require(shown["observed"] == self.expected[s], "Displayed state differs")
            stage["cards"][s]["shown"] = shown
        print("CARDS", label, self.out, flush=True)
        decisions = stage["relay"] = relay(label, lambda s, d: validate(d, stage["cards"][s], self.expected[s]))
        plans = {}
        for s in SLOTS:
            card = stage["cards"][s]
            item = decisions[s]["item"]
            plans[s] = validate(item, card, self.expected[s])
            self.children[s].order("choice", card=card, decision=item)
        for s in SLOTS:
            ack = self.children[s].check("committed")
            require(ack["sha256"] == decisions[s]["sha256"] and ack["plan"] == plans[s]
                    and ack["before"] == self.expected[s], "Plan changed")
            stage["committed"][s] = ack
        stage["prepared_after_ns"] = now()
        for c in self.children.values():
            c.order("prepare")
        for s in SLOTS:
            self.children[s].check("prepared")
            saved = self.homes[s] / "work-note.txt"
            prior = self.expected[s]["text"]
            require((not saved.exists() if not prior else saved.read_bytes() == (prior + "\n").encode()),
                    "Unsaved edit changed bytes")
        start = stage["scheduled_ns"] = now() + 125_000_000
        for c in self.children.values():
            c.order("go", time_ns=start)
        for s in SLOTS:
            p = plans[s]
            state = self.expected[s]
            state.update(text=state["text"] + "".join(p["parts"]), slider=p["slider"],
                         saves=state["saves"] + p["saves"])
            result = self.children[s].check("finished")
            require(result["observed"] == state, "Plan postcondition mismatch")
            self.capture(s, label, result)
            result["disk"] = self.snapshot(s, label, state["text"])
            stage["results"][s] = result
            self.check_identity(s)
        with self.lock:
            stage["overlap"] = overlap(self.rows, label, plans)
            for s in SLOTS:
                ops = [r for r in self.rows if r["seat"] == s
                       and r["arguments"].get("op_id", "").startswith(label + "-")]
                require([r["arguments"]["text"] for r in ops if r["action"] == "type"] == plans[s]["parts"]
                        and sum(r["arguments"].get("target") == "button" for r in ops) == plans[s]["saves"]
                        and [r["arguments"]["value"] for r in ops if r["action"] == "drag"] ==
                        ([plans[s]["slider"]] if plans[s]["role"] == "drag" else []), "Payload mismatch")
        print("OBSERVED", label, stage["overlap"]["roles"], flush=True)

    def optional_exit(self):
        decisions = self.report["stages"]["live2"]["relay"]
        if not self.fault or not all(d["item"]["probe"] is not None for d in decisions.values()):
            self.report["probe"] = {"status": "NOT_RUN_NO_UNANIMOUS_OPT_IN"}
            return
        target = secrets.choice(SLOTS)
        probe = self.report["probe"] = dict(selected_ns=now(), target=target, results={})
        peers = [s for s in SLOTS if s != target]
        proc = self.broker._actors[self.refs[target]["box_id"]].app._child
        self.check_identity(target)
        # Created by the trusted issuer only, inside the synthetic test box.
        (self.homes[target] / ".arm").touch(exist_ok=False)
        for group in ([target], peers):
            for s in group:
                self.check_identity(s)
                self.children[s].order("probe_save")
            for s in group:
                result = self.children[s].check("probed_save")
                probe["results"][s] = result
                r = result["receipt"]
                expected = "UNKNOWN" if s == target else "OBSERVED"
                text = self.expected[s]["text"] + decisions[s]["item"]["probe"]
                require(result["outcome"] == r["state"] == expected and result["observed"]["text"] == text,
                        "Unexpected probe result")
                self.capture(s, "probe", result)
                result["disk"] = self.snapshot(s, "probe", text)
                if s == target:
                    probe["exit_code"] = proc.wait(timeout=5)
                    probe["confirmed_ns"] = now()
                    worker = probe["worker"] = json.loads((self.homes[s] / ".exit").read_text())
                    identity = self.report["seats"][s]["identity"]["worker"]
                    require(all(worker[k] == v for k, v in identity.items() if k != "ready_ns")
                            and ticks(proc.pid) is None and probe["exit_code"] == 73
                            and r["started_ns"] <= worker["save_callback_ns"] <= r["finished_ns"]
                            and worker["sha256"] == result["disk"]["sha256"]
                            and worker["revision"] == self.expected[s]["saves"] + 1, "Exit unconfirmed")
                else:
                    self.check_identity(s)
                    require(r["started_ns"] > probe["confirmed_ns"], "Peer did not advance after exit")
        with self.lock:
            for s in SLOTS:
                exact = [r for r in self.rows if r["seat"] == s and r["arguments"].get("op_id") == "probe-save"
                         and r["action"] == "click"]
                require(len(exact) == 1, "Unexpected probe replay")
        probe["status"] = "OBSERVED_ONE_UNACKNOWLEDGED_WRITE_AND_TWO_PEERS"

    def reviews(self):
        seen = {}
        probe = self.report["probe"]
        for s in SLOTS:
            result = probe.get("results", {}).get(s, self.report["stages"]["live2"]["results"][s])
            visible = result["observed"]
            seen[s] = dict(s=s, outcome=result.get("outcome", "OBSERVED"),
                           seen=[visible["saves"], visible["slider"]])
            # Only per-seat synthetic evidence for this operator's review.
            save(self.out / f"review-{s}.json", dict(s=s, box_id=self.refs[s]["box_id"],
                 frame=result["png_file"], timing=result.get("frame", "after_save"),
                 receipt=result.get("receipt"),
                 supervisor_observed_disk=result["disk"], operation=seen[s]["outcome"]))
        print("REVIEW", self.out, flush=True)
        self.report["review"] = relay("review", lambda s, d: check_review(d, seen[s]))

    def run_live(self):
        self.report.update(classification="Issuer-mediated PTY relay; independent operator identity NOT authenticated",
                           transport="3 separate child MCP stdio sessions; 1 Broker / Fleet")
        self.launch(live=True)
        self.decisions(1)
        self.decisions(2)
        self.optional_exit()
        self.reviews()
        left = list(SLOTS)
        for s in SLOTS:
            left.remove(s)
            self.disconnect(s, left)
        for seat in self.report["seats"].values():
            ident = seat["identity"]
            require(all(ticks(ident[k + "_pid"]) != ident[k + "_start"] for k in ("client", "leader")),
                    "Remaining child")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--exercise-fault", action="store_true")
    parser.add_argument("--rehearsal", action="store_true", help="Internal manual dry run; no external operators")
    args = parser.parse_args()
    require(os.isatty(0), "Issuer-only terminal required")
    os.umask(0o077)
    out = args.output.absolute()
    out.mkdir(mode=0o700, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="aether-live-") as tmp:
        trial = Live(out, Path(tmp) / "fleet", args.exercise_fault)
        trial.report["rehearsal"] = args.rehearsal
        try:
            try:
                trial.run_live()
            finally:
                trial.close()
            trial.report["status"] = ("MANUAL_REHEARSAL_ONLY" if args.rehearsal else "VERIFIED_RELAY_BYTES_NOT_IDENTITY")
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
