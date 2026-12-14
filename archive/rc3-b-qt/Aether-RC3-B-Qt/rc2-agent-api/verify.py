"""Drive the actual stdio entry point. Only local, synthetic note widgets."""
import argparse
import base64
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
REPORT = {"scope": "offline-note-qt-only", "checks": []}


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    REPORT["checks"].append(label)


class Client:
    def __init__(self, p):
        self.p = p
        self.next_id = 1
        self.messages = {}
        self.buf = b""

    def send(self, method, params, notify=False):
        msg = {"jsonrpc":"2.0", "method":method, "params":params}
        if not notify:
            msg["id"] = self.next_id
            self.next_id += 1
        self.p.stdin.write((json.dumps(msg) + "\n").encode())
        self.p.stdin.flush()
        return msg.get("id")

    def wait(self, ident):
        deadline = time.monotonic() + 20
        while ident not in self.messages:
            while b"\n" not in self.buf:
                remain = deadline - time.monotonic()
                if remain <= 0 or not select.select([self.p.stdout], [], [], remain)[0]:
                    raise TimeoutError(ident)
                chunk = os.read(self.p.stdout.fileno(), 65536)
                if not chunk:
                    raise RuntimeError("Server closed before reply")
                self.buf += chunk
            line, self.buf = self.buf.split(b"\n", 1)
            r = json.loads(line)
            if r["jsonrpc"] != "2.0":
                raise ValueError("Bad response")
            self.messages[r["id"]] = r
        return self.messages.pop(ident)

    def rpc(self, method, params=None):
        return self.wait(self.send(method, params or {}))

    def initialize(self):
        check(self.rpc("tools/list")["error"]["code"] == -32002, "requires_initialize")
        init = self.rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                      "clientInfo": {"name": "owned-fixture", "version": "1"}})
        check(init["result"]["protocolVersion"] == "2025-11-25", "negotiated_version")
        check(self.rpc("tools/list")["error"]["code"] == -32002, "requires_initialized")
        self.send("notifications/initialized", {}, notify=True)
        check(self.rpc("ping")["result"] == {}, "ping")
        return {t["name"] for t in self.rpc("tools/list")["result"]["tools"]}

    def submit(self, name, **args):
        return self.send("tools/call", {"name":"aether_" + name, "arguments":args})

    def done(self, ident, failure=None):
        r = self.wait(ident)
        if failure == "invalid":
            check(r["error"]["code"] == -32602, "refused_invalid_parameters")
            return None
        result = r["result"]
        data = json.loads(result["content"][0]["text"])
        if failure:
            check(result["isError"] and data["error"] == failure, "refused_" + failure)
        elif result["isError"]:
            raise ValueError(data)
        return data

    def call(self, name, failure=None, **args):
        return self.done(self.submit(name, **args), failure)

    def capture(self, box, out):
        r = self.wait(self.submit("capture", **box))
        meta, image = r["result"]["content"]
        meta = json.loads(meta["text"])
        raw = base64.b64decode(image["data"], validate=True)
        check(image["type"] == "image" and image["mimeType"] == "image/png"
              and raw.startswith(b"\x89PNG\r\n\x1a\n") and
              hashlib.sha256(raw).hexdigest() == meta["sha256"] and
              ref(meta) == box, "inline_png_digest_and_generation")
        out.write_bytes(raw)
        return meta


@contextmanager
def session(folder, *flags):
    # Same routing label on purpose. Distinct stdin channels must not share authority.
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        p = subprocess.Popen(["/usr/bin/python3", "-I", "-B", str(HERE/"server.py"),
                              "--owner", "demo-operator", *flags], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, bufsize=0, env={"PATH":"/usr/bin:/bin",
                             "TMPDIR":tmp,"LANG":"C.UTF-8"})
        try:
            yield Client(p)
        finally:
            p.stdin.close()
            try:
                code = p.wait(timeout=20)
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait()
                p.stdout.close()
            check(code == 0 and not list(Path(tmp).iterdir()), "EOF_cleanup")


def ref(data):
    return {k: data[k] for k in ("box_id", "generation")}


def exercise(out):
    with session(out) as c, session(out, "--no-input", "--no-capture") as second:
        tools = c.initialize()
        other = second.initialize()
        check(len(tools) == 11 and tools - other == {
            "aether_type", "aether_drag", "aether_click", "aether_capture"}, "permission_filtered_catalog")
        caps = c.call("capabilities")
        check(caps["isolation"] == "offline" and not any(caps[k] for k in
              ["desktop", "arbitrary_execution", "browser", "network"]), "honest_capabilities")
        c.call("create", "invalid", profile="unavailable", task="fixture")
        c.call("create", "invalid", profile="note-qt-offline", task="fixture", owner="arbitrary")
        x, y = [ref(c.call("create", profile="note-qt-offline", task=t))
                for t in ("Slider test", "Vietnamese editor")]
        check(len(c.call("list")["boxes"]) == 2 and not second.call("list")["boxes"],
              "channels_separated_same_label")
        second.call("observe", "unknown_box", **x)
        second.call("stop", "unknown_box", **x)
        second.call("capture", "invalid", **x)
        second.call("click", "invalid", target="button", **x)
        c.call("observe", "not_running", **x)
        starts = [c.submit("start", **box) for box in (x, y)]
        a, b = [ref(c.done(i)) for i in starts]
        check(a["generation"] == b["generation"] == 1, "launched_both")
        c.call("start", "invalid_state", **a)
        c.call("click", "stale_generation", target="entry", **x)
        c.call("drag", "invalid", value=102, duration_ms=100, **a)
        c.call("click", "invalid", target="foreign", **a)
        c.call("click", "invalid", target="button", extra=1, **a)
        c.call("type", "invalid", text="not\nallowed", **b)
        c.call("type", "invalid", text="a"*129, **b)
        c.call("click", target="button", **a)
        c.call("type", "focus_entry_first", text="no", **a)
        c.call("click", target="entry", **b)
        drag = c.submit("drag", value=83, duration_ms=1400, **a)
        time.sleep(.22)
        text = "Kiểm tra độc lập"
        typed = c.submit("type", text=text, **b)
        saved = c.submit("click", target="button", **b)
        e = c.done(saved)
        check(c.done(typed)["text"] == text and e["text"] == text and e["save_clicks"] == 1,
              "same_box_input_fifo_and_unicode")
        half = c.call("observe", **b)
        first = c.done(drag)
        check(first["slider"] == 83 and first["text"] == "" and half["slider"] == 0,
              "independent_widget_states")
        moves = [k["time_ns"] for k in first["events"] if k["kind"] == "move" and k["widget"] == "slider"]
        events = [k["time_ns"] for k in e["events"] if k["kind"] in ("key","input") and k["widget"]=="entry"]
        check(len(moves) >= 10 and len(events) >= 3 and min(moves) < min(events)
              and max(events) < max(moves), "app_events_nested_inside_peer_drag")
        REPORT["application_events"] = {"slider":first, "editor":e}
        REPORT["capture"] = [c.capture(a, out/"slider.png"), c.capture(b, out/"editor.png")]
        check(REPORT["capture"][0]["sha256"] != REPORT["capture"][1]["sha256"], "different_frames")
        check(c.call("stop", **a)["state"] == "stopped", "stopped")
        c.call("capture", "not_running", **a)
        new = ref(c.call("start", **a))
        check(new["generation"] > a["generation"], "restart_generation")
        c.call("stop", "stale_generation", **a)
        c.call("observe", "stale_generation", **a)
        c.call("destroy", "stale_generation", **a)
        check(c.call("destroy", **new)["state"] == "destroyed", "destroyed")
        c.call("observe", "unknown_box", **new)
        check(len(c.call("list")["boxes"]) == 1 and c.call("observe", **b)["text"] == text,
              "peer_remained_live")
        # Leave box b running to exercise actual EOF handling.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Fresh directory for JSON and PNG evidence")
    directory = parser.parse_args().output
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    exercise(directory)
    REPORT["status"] = "PASS_COOPERATIVE_QT_STDIO"
    REPORT["sha256"] = {n: hashlib.sha256((HERE/n).read_bytes()).hexdigest()
                        for n in ("server.py", "verify.py")}
    (directory/"report.json").write_text(json.dumps(REPORT, ensure_ascii=False, indent=2)+"\n")
    print(REPORT["status"], len(REPORT["checks"]), "checks")
