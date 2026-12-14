"""Fixed scoped MCP client for relayed choices. No automatic decision rule."""
from pathlib import Path
import os
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import seat
from seat import send, receive, require, until
from choices import digest, validate


class Operator(seat.Client):
    def current(self):
        state = self.tool("observe", **self.ref)
        return dict(text=state["text"], saves=state["saved_revision"], slider=state["slider"])

    def show(self):
        send("card", observed=self.current(), png=self.tool("capture", **self.ref))

    def decide(self, card, decision):
        before = self.current()
        require(before["text"] == card["prior"] and self.seat == card["seat"], "Wrong prior result")
        plan = validate(decision, card, before)
        label = "live" + str(card["turn"])
        send("committed", sha256=digest(decision), plan=plan, before=before)
        require(receive()["phase"] == "prepare", "Expected prepare")
        self.do("click", label + "-focus", target="entry")
        if plan["role"] != "type":
            self.do("type", label + "-seed", text=plan["parts"][0])
        send("prepared")
        start = receive()
        require(start["phase"] == "go", "Missing release")
        t = start["time_ns"]
        until(t)
        if plan["role"] == "click":
            for i in range(plan["saves"]):
                until(t + (180 + round(i * 1240 / (plan["saves"] - 1))) * 1_000_000)
                self.do("click", label + "-save" + str(i), target="button")
        else:
            if plan["role"] == "type":
                for i, part in enumerate(plan["parts"]):
                    until(t + (360 + 370 * i) * 1_000_000)
                    self.do("type", label + "-part" + str(i), text=part)
            else:
                self.do("drag", label + "-drag", duration_ms=1760, value=plan["slider"])
            self.do("click", label + "-save", target="button")
        expected = dict(text=before["text"] + "".join(plan["parts"]),
                        saves=before["saves"] + plan["saves"], slider=plan["slider"])
        require(self.current() == expected, "Mismatch after plan")
        self.opt_in = decision["probe"]
        send("finished", observed=expected, png=self.tool("capture", **self.ref))

    def probe_save(self):
        require(self.opt_in is not None, "No test opt-in")
        suffix, self.opt_in = self.opt_in, None
        prior = self.current()
        self.do("click", "probe-focus", target="entry")
        self.do("type", "probe-text", text=suffix)
        pre = self.current()
        png = self.tool("capture", **self.ref)
        require(pre["text"] == prior["text"] + suffix and pre["saves"] == prior["saves"], "Probe mismatch")
        response = self.call("tools/call", name="aether_click",
                             arguments=dict(**self.ref, target="button", op_id="probe-save"))
        import json
        data = json.loads(response["content"][0]["text"])
        receipt = self.tool("receipt", op_id="probe-save")["receipt"]
        require(receipt == data["receipt"], "Receipt mismatch")
        if response["isError"]:
            require(data["error"] == "outcome_unknown" and receipt["state"] == "UNKNOWN" and
                    self.inventory()["quarantined"], "Missing quarantine")
            self.tool("observe", error="quarantined", **self.ref)
            send("probed_save", outcome="UNKNOWN", observed=pre, receipt=receipt,
                 png=png, frame="before_lost_reply")
        else:
            after = self.current()
            require(receipt["state"] == "OBSERVED" and after["text"] == pre["text"] and
                    after["saves"] == prior["saves"] + 1, "Probe not saved")
            send("probed_save", outcome="OBSERVED", observed=after, receipt=receipt,
                 png=self.tool("capture", **self.ref), frame="after_save")

    def run(self):
        self.opt_in = None
        self.start()
        while True:
            msg = receive()
            phase = msg.pop("phase")
            if phase == "close":
                return
            if phase == "probe":
                self.probe(msg["refs"])
            elif phase == "show":
                self.show()
            elif phase == "choice":
                self.decide(**msg)
            elif phase == "probe_save":
                self.probe_save()
            else:
                raise RuntimeError("Unsupported phase")


if __name__ == "__main__":
    with os.fdopen(int(os.environ["JOB_IN"]), "r") as seat.commands, \
         os.fdopen(int(os.environ["RESULT_OUT"]), "w") as seat.reports:
        Operator().run()
