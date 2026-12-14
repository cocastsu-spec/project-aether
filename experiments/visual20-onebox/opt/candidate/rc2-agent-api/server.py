"""Local MCP tools transport for Aether's bundled, cooperative Qt note app."""
from __future__ import annotations

import argparse
import base64
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import time

# The trusted installation contains exactly the RC1 packages alongside this folder.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from graphics import Computer
from runtime import Fleet

VERSION = "2025-11-25"
PROFILE = "note-qt-offline"
MAX_LINE = 65536
REF = {"box_id": {"type": "string", "pattern": "^[0-9a-f]{32}$"},
       "generation": {"type": "integer", "minimum": 0, "maximum": 2**53-1}}
INPUT = {"click", "type", "drag"}
DUR = {"type": "integer", "minimum": 100, "maximum": 2000}
SPECS = {
    "capabilities": ("Report effective channel permissions and application scope.", {}),
    "list": ("List this channel's non-destroyed boxes, using latest completed state.", {}),
    "create": ("Create an ephemeral cooperative note box. Use generation 0 to start it.",
               {"profile": {"type": "string", "enum": [PROFILE]},
                "task": {"type": "string", "minLength": 1, "maxLength": 96}}),
    "start": ("Launch the bundled Qt note application. Keep the NEW generation.", REF),
    "stop": ("Stop the app. Unsaved state is lost. Profile survives until destroy or EOF.", REF),
    "destroy": ("Destroy this channel's temporary box and all its data.", REF),
    "observe": ("Read this fixture's widget state and latest event timestamps.", REF),
    "capture": ("Get PNG of this fixture as MCP image plus identity and SHA-256.", REF),
    "click": ("Click the named widget. Button saves a synthetic note inside this box.",
              {**REF, "target": {"type": "string", "enum": ["entry", "button"]}}),
    "type": ("Append printable characters at the focused note entry. Click entry first.",
             {**REF, "text": {"type": "string", "minLength": 1, "maxLength": 128}}),
    "drag": ("Move the note slider to 0–100 over duration_ms using a held pointer.",
             {**REF, "value": {"type": "integer", "minimum": 0, "maximum": 100},
              "duration_ms": DUR}),
}


class Rejected(Exception):
    pass


def valid(value, schema):
    if schema["type"] == "integer":
        return type(value) is int and schema["minimum"] <= value <= schema["maximum"]
    if not isinstance(value, str) or not value.isprintable() or not value.strip():
        return False
    if "pattern" in schema and not re.fullmatch(schema["pattern"], value):
        return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    return schema.get("minLength", 1) <= len(value) <= schema.get("maxLength", 128)


def tool_result(data, png=None, error=False):
    blocks = [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}]
    if png is not None:
        blocks.append({"type": "image", "mimeType": "image/png",
                       "data": base64.b64encode(png).decode("ascii")})
    return {"result": {"content": blocks, "isError": error}}


def error(code, message):
    return {"error": {"code": code, "message": message}}


def reject(reason):
    return tool_result({"error": str(reason)}, error=True)


class Lane:
    """Exclusive FIFO actor. Keep the Qt launching thread alive until cleanup."""
    def __init__(self, box):
        self.box = box
        self.app = None
        self.queue = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="qt")
        self.last = self.summary()

    def summary(self):
        b = self.box
        return {"box_id": b.id, "generation": b.generation, "task": b.task,
                "profile": PROFILE, "state": b.state}

    def stop(self):
        try:
            if self.app is not None:
                self.app.close()
        finally:
            self.app = None
            self.box.stop()

    def cleanup(self):
        try:
            self.stop()
        finally:
            self.box.destroy()

    def operate(self, name, args):
        try:
            data, png = self.invoke(name, args)
            return tool_result(data, png)
        except Rejected as exc:
            return reject(exc)
        except Exception:
            # Never replay uncertain writes; stop the failed lane only.
            try:
                self.stop()
            except Exception:
                return reject("cleanup_pending")
            return reject("outcome_unknown_stopped_refresh_list")
        finally:
            self.last = self.summary()

    def invoke(self, name, args):
        b = self.box
        if b.state == "destroyed":
            raise Rejected("unknown_box")
        if args["generation"] != b.generation:
            raise Rejected("stale_generation")
        if name == "start":
            if b.state not in ("created", "stopped"):
                raise Rejected("invalid_state")
            b.start()
            self.app = Computer(b, timeout=10)
            # The RC1 handshake checks identity; check actual frame production too.
            self.app.screen_png()
        elif name == "stop":
            self.stop()
        elif name == "destroy":
            self.cleanup()
        else:
            if b.state != "running" or self.app is None:
                raise Rejected("not_running")
            a = self.app
            if name == "capture":
                png = a.screen_png()
                return {**self.summary(), "captured_at_ns": time.time_ns(),
                        "sha256": hashlib.sha256(png).hexdigest()}, png
            if name == "click":
                x, y, w, h = a.describe()["rects"][args["target"]]
                a.click(x + w // 2, y + h // 2)
            elif name == "type":
                if a.focused() != "entry":
                    raise Rejected("focus_entry_first")
                if len(a.state(history=0)["text"]) + len(args["text"]) > 512:
                    raise Rejected("entry_too_long")
                a.type_text(args["text"])
            elif name == "drag":
                x, y, w, h = a.describe()["rects"]["slider"]
                def position(n):
                    return x + 10 + round((w - 20) * n / 100)
                a.drag(position(a.state(history=0)["slider"]), y + h//2,
                       position(args["value"]), y + h//2, args["duration_ms"]/1000)
            elif name != "observe":
                raise Rejected("unsupported_action")
            # Opted-in broker requests obtain the same full 128-event tail
            # in the final visual_state call. Do not serialize it twice.
            state = a.state(history=0 if args.get("visual") is True else 128)
            events = [{"kind": e["kind"], "time_ns": e["time_ns"],
                       "widget": e["widget"]} for e in state["events"][-128:]]
            return {**self.summary(), "focus": state["focus"], "text": state["text"],
                    "slider": state["slider"], "save_clicks": state["clicks"],
                    "events": events}, None
        return self.summary(), None


class Session:
    def __init__(self, root, owner, no_input=False, no_capture=False):
        self.owner = owner
        self.fleet = Fleet(root, isolation="offline")
        self.lanes = {}
        self.allowed = set(SPECS)
        if no_input:
            self.allowed -= INPUT
        if no_capture:
            self.allowed.discard("capture")
        self.phase = "new"
        self.registry = threading.Lock()
        self.writer = threading.Lock()
        self.pending = threading.BoundedSemaphore(64)

    def send(self, ident, response):
        packet = {"jsonrpc": "2.0", "id": ident, **response}
        raw = json.dumps(packet, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        try:
            with self.writer:
                sys.stdout.buffer.write((raw + "\n").encode("utf8"))
                sys.stdout.buffer.flush()
        except BrokenPipeError:
            pass

    def catalog(self):
        return [{"name": "aether_" + name, "description": description, "inputSchema":
                 {"type": "object", "properties": spec, "required": list(spec),
                  "additionalProperties": False}}
                for name, (description, spec) in SPECS.items() if name in self.allowed]

    def call(self, ident, name, args):
        if name not in self.allowed:
            return error(-32602, "Unknown or unavailable tool")
        spec = SPECS[name][1]
        if (not isinstance(args, dict) or args.keys() != spec.keys()
                or any(not valid(args[k], s) for k, s in spec.items())):
            return error(-32602, "Invalid tool arguments")
        if name == "capabilities":
            return tool_result({"owner": self.owner, "profile": PROFILE,
                "permissions": sorted(self.allowed), "isolation": "offline",
                "desktop": False, "network": False, "browser": False,
                "arbitrary_execution": False, "lifetime": "stdio-session",
                "scope": "cooperative-qt-note-only", "hostile_workloads": False})
        if name == "create":
            try:
                b = self.fleet.create(self.owner, args["task"], width=800, height=500)
                lane = Lane(b)
            except Exception:
                return reject("provision_failed")
            with self.registry:
                self.lanes[b.id] = lane
            return tool_result(lane.last)
        with self.registry:
            if name == "list":
                return tool_result({"boxes": [l.last for l in self.lanes.values()
                                               if l.last["state"] != "destroyed"]})
            lane = self.lanes.get(args["box_id"])
            if not lane or lane.box.owner != self.owner:
                return reject("unknown_box")
            if not self.pending.acquire(blocking=False):
                return reject("busy")
            try:
                future = lane.queue.submit(lane.operate, name, args)
            except Exception:
                self.pending.release()
                return reject("unavailable")
        def done(result):
            try:
                try:
                    response = result.result()
                except Exception:
                    response = reject("outcome_unknown_refresh_list")
                if lane.last["state"] == "destroyed":
                    with self.registry:
                        self.lanes.pop(lane.box.id, None)
                    lane.queue.shutdown(wait=False)
                self.send(ident, response)
            finally:
                self.pending.release()
        future.add_done_callback(done)
        return None

    def request(self, msg):
        if not isinstance(msg, dict):
            return self.send(None, error(-32600, "Expected a JSON-RPC object"))
        method, p = msg.get("method"), msg.get("params", {})
        if msg.get("jsonrpc") != "2.0" or not isinstance(method, str):
            return self.send(None, error(-32600, "Invalid request"))
        if "id" not in msg:
            if method == "notifications/initialized" and self.phase == "negotiating":
                self.phase = "ready"
            return
        ident = msg["id"]
        if type(ident) not in (int, str):
            return self.send(None, error(-32600, "Invalid request id"))
        if not isinstance(p, dict):
            return self.send(ident, error(-32602, "Expected object params"))
        if method == "initialize":
            if self.phase != "new":
                return self.send(ident, error(-32600, "Already initialized"))
            if not (isinstance(p.get("protocolVersion"), str) and
                    isinstance(p.get("capabilities"), dict) and
                    isinstance(p.get("clientInfo"), dict) and
                    all(isinstance(p["clientInfo"].get(k), str) for k in ("name", "version"))):
                return self.send(ident, error(-32602, "Invalid client information"))
            self.phase = "negotiating"
            response = {"result": {"protocolVersion": VERSION,
                        "serverInfo": {"name": "aether-qt", "version": "0.2.0-preview"},
                        "capabilities": {"tools": {"listChanged": False}},
                        "instructions": "Local ephemeral offline Qt note app only. No host desktop, shell or network. Do not enter secrets."}}
        elif method == "ping":
            response = {"result": {}}
        elif self.phase != "ready":
            response = error(-32002, "Waiting for initialization")
        elif method == "tools/list":
            response = (error(-32602, "Invalid cursor") if p.get("cursor") is not None
                        else {"result": {"tools": self.catalog()}})
        elif method == "tools/call":
            tool = p.get("name")
            if not isinstance(tool, str) or not tool.startswith("aether_"):
                response = error(-32602, "Unknown tool")
            else:
                response = self.call(ident, tool[7:], p.get("arguments", {}))
        else:
            response = error(-32601, "Method not found")
        if response is not None:
            self.send(ident, response)

    def close(self):
        with self.registry:
            lanes = list(self.lanes.values())
        for lane in lanes:
            lane.queue.shutdown(wait=True)
        try:
            for lane in lanes:
                lane.cleanup()
        finally:
            self.fleet.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner", required=True, help="Routing label for this private stdio channel")
    parser.add_argument("--no-input", action="store_true")
    parser.add_argument("--no-capture", action="store_true")
    opts = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", opts.owner):
        parser.error("Invalid owner label")
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="aether-channel-") as root:
        session = Session(root, opts.owner, opts.no_input, opts.no_capture)
        try:
            while raw := sys.stdin.buffer.readline(MAX_LINE + 1):
                if len(raw) > MAX_LINE:
                    while raw and not raw.endswith(b"\n"):
                        raw = sys.stdin.buffer.readline(MAX_LINE + 1)
                    session.send(None, error(-32700, "Frame too large"))
                    continue
                try:
                    request = json.loads(raw.decode("utf8"))
                except (ValueError, RecursionError):
                    session.send(None, error(-32700, "Invalid JSON"))
                    continue
                session.request(request)
        finally:
            session.close()


if __name__ == "__main__":
    main()
