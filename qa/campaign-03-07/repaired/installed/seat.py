"""An independent scripted MCP client. No import of broker, runtime or supervisor."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plan import choose


def require(value, problem):
    if not value:
        raise RuntimeError(problem)


def send(stage, **payload):
    record = dict(stage=stage, at_ns=time.monotonic_ns(), **payload)
    reports.write(json.dumps(record, ensure_ascii=True) + "\n")
    reports.flush()


def receive():
    raw = commands.readline(8192)
    if not raw or not raw.endswith("\n"):
        raise RuntimeError("Control closed")
    return json.loads(raw)


def until(ns):
    time.sleep(max(0, (ns - time.monotonic_ns()) / 1e9))


class Client:
    def __init__(self):
        self.seq = 0
        self.ref = {}
        self.caps = {}
        self.seat = ""

    def write(self, method, params, notification=False):
        message = dict(jsonrpc="2.0", method=method, params=params)
        if not notification:
            self.seq += 1
            message["id"] = self.seq
        print(json.dumps(message, ensure_ascii=True), flush=True)
        return self.seq

    def read(self, expected, invalid=False):
        raw = sys.stdin.buffer.readline(2 << 20)
        require(raw.endswith(b"\n"), "Missing MCP response")
        value = json.loads(raw)
        require(value["id"] == expected and value["jsonrpc"] == "2.0", "MCP envelope")
        if invalid:
            require(value.get("error", {}).get("code") == -32602 and "result" not in value,
                    "Forbidden request accepted")
            return {}
        return value["result"]

    def call(self, method, **params):
        return self.read(self.write(method, params))

    def tool(self, name, *, error=None, invalid=False, **params):
        seq = self.write("tools/call", dict(name="aether_" + name, arguments=params))
        value = self.read(seq, invalid)
        if invalid:
            return
        content = value["content"]
        data = json.loads(content[0]["text"])
        require(data.get("error") == error and value["isError"] is bool(error),
                "Unexpected result from " + name + ": " + str(data.get("error")))
        if error:
            require(len(content) == 1, "Error with image")
            if error in ("unknown_box", "unknown_receipt"):
                require(set(data) == {"error"}, "Foreign metadata disclosure")
        if not error and "box_id" in params:
            require(all(data[k] == v for k, v in self.ref.items()), "Wrong box or generation")
        if name == "capture" and not error:
            return self.image(value)
        return data

    def image(self, value):
        data = json.loads(value["content"][0]["text"])
        img = value["content"][1]
        require(img["type"] == "image" and img["mimeType"] == "image/png", "Not PNG")
        raw = base64.b64decode(img["data"], validate=True)
        require(hashlib.sha256(raw).hexdigest() == data["sha256"], "Image hash")
        require(all(data[k] == v for k, v in self.ref.items()), "Wrong capture")
        return img["data"]

    def do(self, name, op_id, **args):
        result = self.tool(name, op_id=op_id, **self.ref, **args)
        r = result["receipt"]
        require(r["op_id"] == op_id and r["state"] == "OBSERVED" and
                r["broker_id"] == self.caps["broker_id"], "Unconfirmed action")
        return result

    def start(self):
        # Same untrusted client name on all three pipes; never used as identity.
        result = self.call("initialize", protocolVersion="2025-11-25", capabilities={},
                           clientInfo={"name": "same-name", "version": "1"})
        require(result["protocolVersion"] == "2025-11-25", "Wrong MCP version")
        self.write("notifications/initialized", {}, True)
        self.caps = self.tool("capabilities")
        grant = self.caps["grant"]
        self.seat = grant["seat"]
        self.ref = {k: grant[k] for k in ("box_id", "generation")}
        tools = self.call("tools/list")["tools"]
        require({t["name"] for t in tools} == {"aether_" + n for n in self.caps["allowed"]},
                "Catalog differs from permissions")
        self.inventory()
        state = self.tool("observe", **self.ref)
        require(not state["text"] and not state["save_clicks"], "Not initially empty")
        send("ready", grant=grant, broker=self.caps["broker_id"], pid=os.getpid(),
             protocol=result["protocolVersion"], tools=sorted(self.caps["allowed"]),
             png=self.tool("capture", **self.ref))

    def inventory(self):
        listed = self.tool("list")
        boxes = listed["boxes"]
        require(listed["broker_id"] == self.caps["broker_id"] and len(boxes) == 1 and
                all(boxes[0][k] == v for k, v in self.ref.items()), "Foreign listing")
        return boxes[0]

    def probe(self, refs):
        results = {}
        for other, foreign in refs.items():
            self.inventory()
            self.tool("list", invalid=True, **foreign)
            for name in ("observe", "capture"):
                self.tool(name, error="unknown_box", **foreign)
            self.tool("click", error="unknown_box", op_id="cross-" + other,
                      target="button", **foreign)
            self.tool("type", error="unknown_box", op_id="cross-type-" + other,
                      text="NOT_ALLOWED", **foreign)
            self.tool("receipt", error="unknown_receipt", op_id="provision-" + other)
            self.tool("destroy", invalid=True, op_id="remove-" + other, **foreign)
            self.tool("observe", invalid=True, owner=other, **foreign)
            results[other] = ["list", "observe", "capture", "click", "type", "receipt", "destroy", "spoof"]
        self.tool("provision", invalid=True, op_id="extra", task="NEW")
        self.tool("click", error="stale_generation", op_id="stale", target="button",
                  box_id=self.ref["box_id"], generation=self.ref["generation"] - 1)
        self.tool("observe", invalid=True, box_id=self.ref["box_id"], generation=True)
        # Same op_id across all channels must be independent.
        first = self.do("click", "duplicate", target="entry")
        dup = self.tool("click", error="already_recorded", op_id="duplicate", target="entry", **self.ref)
        require(first["receipt"] == dup["receipt"], "Duplicate redispatched")
        self.tool("click", error="op_id_conflict", op_id="duplicate", target="button", **self.ref)
        state = self.tool("observe", **self.ref)
        require(not state["text"] and not state["save_clicks"] and
                len([e for e in state["events"] if e["kind"] == "press"]) == 1, "Negative side effect")
        send("probed", foreign=results, duplicate=first["receipt"], stale=True, conflict=True)

    def trial(self, label, nonce, n, exit_expected=False):
        prior = self.tool("observe", **self.ref)
        p = choose(nonce, self.ref, n, self.seat, prior["text"], prior["slider"])
        send("committed", plan=p, prior=prior["text"], slider=prior["slider"],
             saves=prior["save_clicks"], sample=prior["sample"])
        require(receive()["phase"] == "prepare", "Unexpected preparation")
        self.do("click", label + "-focus", target="entry")
        if p["role"] != "type":
            self.do("type", label + "-seed", text="".join(p["parts"]))
        send("prepared")
        msg = receive()
        require(msg["phase"] == "go", "Expected synchronized release")
        start = msg["time_ns"]
        until(start)
        if p["role"] == "click":
            for i in range(p["saves"]):
                until(start + (180 + round(i * 1240 / (p["saves"] - 1))) * 1_000_000)
                self.do("click", label + "-save" + str(i), target="button")
        elif exit_expected:
            op = label + "-save"
            data = self.tool("click", error="outcome_unknown", op_id=op, target="button", **self.ref)
            r = self.tool("receipt", op_id=op)["receipt"]
            require(r == data["receipt"] and r["state"] == "UNKNOWN", "Unconfirmed write acknowledged")
            require(self.inventory()["quarantined"], "No quarantine")
            self.tool("observe", error="quarantined", **self.ref)
            self.tool("type", error="quarantined", op_id=label + "-blocked", text="BLOCKED", **self.ref)
            send("unknown", receipt=r, quarantined=True)
            return
        else:
            if p["role"] == "type":
                for i, segment in enumerate(p["parts"]):
                    until(start + (360 + 370 * i) * 1_000_000)
                    self.do("type", label + "-part" + str(i), text=segment)
            elif p["role"] == "drag":
                self.do("drag", label + "-drag", duration_ms=1760, value=p["slider"])
            self.do("click", label + "-save", target="button")
        state = self.tool("observe", **self.ref)
        expected = prior["text"] + "".join(p["parts"])
        require(state["text"] == expected and not state["dirty"] and
                state["slider"] == p["slider"] and state["save_clicks"] == prior["save_clicks"] + p["saves"]
                and state["saved_revision"] == state["save_clicks"], "Postcondition not observed")
        send("finished", text=state["text"], slider=state["slider"], sample=state["sample"],
             saves=state["save_clicks"], last=state["last_receipt"],
             png=self.tool("capture", **self.ref))

    def stall(self):
        ids = [self.write("tools/call", dict(name="aether_capture", arguments=self.ref)) for _ in range(12)]
        send("paused", requests=len(ids))
        require(receive()["phase"] == "drain", "Unexpected drain")
        for seq in ids:
            self.image(self.read(seq))
        send("drained", responses=len(ids))

    def run(self):
        self.start()
        while True:
            msg = receive()
            phase = msg.pop("phase")
            if phase == "close":
                return
            if phase == "probe":
                self.probe(msg["refs"])
            elif phase == "trial":
                self.trial(**msg)
            elif phase == "stall":
                self.stall()
            else:
                raise ValueError("Unexpected coordination phase")


if __name__ == "__main__":
    with os.fdopen(int(os.environ["JOB_IN"]), "r") as commands, \
         os.fdopen(int(os.environ["RESULT_OUT"]), "w") as reports:
        Client().run()
