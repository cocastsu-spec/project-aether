"""Aether RC3: local MCP stdio with an optional, shared, trusted Qt panel."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import queue
import select
import sys
import tempfile
import threading
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from broker import Broker, TOOLS, legacy, validate


class Stream(legacy.Session):
    """Inherited protocol decoder only. No second fleet. Never write from an actor."""
    def __init__(self, client, read_fd=0, write_fd=1, *, stall_timeout=8):
        self.client=client
        self.phase="new"
        self.read_fd,self.write_fd=read_fd,write_fd
        self.end=threading.Event()
        self.cancel=threading.Event()
        self.responses=queue.SimpleQueue()
        self.timeout=stall_timeout
        self.exit_reason="not_started"
        # One unprivileged readiness pipe per channel, never a global wake lock.
        # The queue owns response bytes. The pipe merely coalesces wakeups.
        self._waker_lock=threading.Lock()
        self._waker=None

    def send(self, ident, response):
        value=response.get("result",{})
        if "serverInfo" in value:
            value["serverInfo"]={"name":"aether-shared-qt","version":"0.3.0-preview"}
            value["instructions"]="Private shared cooperative Qt note box with local operator. No secrets. All writes require a new op_id. Query receipts instead of retrying uncertain writes."
        packet={"jsonrpc":"2.0","id":ident,**response}
        self.responses.put((json.dumps(packet,ensure_ascii=True,allow_nan=False,
                                       separators=(",",":"))+"\n").encode("ascii"))

        with self._waker_lock:
            if self._waker is not None:
                try:
                    os.write(self._waker, b"!")
                except BlockingIOError:
                    pass  # unread marks already wake select()

    def catalog(self):
        tools=[]
        for name,(label,spec) in TOOLS.items():
            if name not in self.client.allow:
                continue
            fields=dict(spec)
            if name in legacy.INPUT and "capture" in self.client.allow:
                fields["visual"]={"type":"boolean","const":True,"description":
                    "Return the lossless post-action note region (RGBA8888, zlib, base64)."}
            tools.append({"name":"aether_"+name,"description":label,"inputSchema":{
                "type":"object","properties":fields,"required":list(spec),
                "additionalProperties":False}})
        return tools

    def call(self, ident, name, args):
        if name not in self.client.allow or not validate(name,args):
            return legacy.error(-32602,"Unknown tool or invalid parameters")
        def completed(f):
            try:
                data,img=f.result()
                self.send(ident,legacy.tool_result(data,img,error="error" in data))
            except Exception:
                self.send(ident,legacy.reject("transport_outcome_unknown"))
        self.client.submit(name,**args).add_done_callback(completed)
        return None

    def run(self):
        r,w=self.read_fd,self.write_fd
        started=time.monotonic
        stalled=None
        data=bytearray()
        out=b""
        pending=0
        eof=False
        was_blocking=os.get_blocking(w)
        wake,signal=os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        with self._waker_lock:
            self._waker=signal
        try:
            os.set_blocking(w,False)
            self.exit_reason="cancelled"
            while not self.cancel.is_set():
                if not out:
                    try:
                        out=self.responses.get_nowait()
                        stalled=started()
                    except queue.Empty:
                        pass
                if eof and pending==0 and not out:
                    self.exit_reason="eof"
                    return
                if out and started()-stalled > self.timeout:
                    self.exit_reason="stalled_writer"
                    return
                buffered = pending<64 and b"\n" in data
                reads=[] if buffered or eof or pending>=64 else [r]
                writes=[w] if out else []
                readable,writable,_=select.select(reads+[wake],writes,[],0 if buffered else .01)
                if wake in readable:
                    os.read(wake,65536)  # level-triggered; queue is authoritative
                if writable:
                    try:
                        n=os.write(w,out)
                        if n:
                            stalled=started()
                            out=out[n:]
                            if not out:
                                pending-=1
                    except BlockingIOError:
                        pass
                if r in readable:
                    part=os.read(r,65536)
                    if not part:
                        eof=True
                    else:
                        data.extend(part)
                while b"\n" in data and pending<64:
                    frame,_,data=data.partition(b"\n")
                    if len(frame)>legacy.MAX_LINE:
                        self.exit_reason="frame_too_large"
                        return
                    try:
                        msg=json.loads(frame.decode("utf-8"))
                    except (ValueError,RecursionError):
                        pending+=1
                        self.send(None,legacy.error(-32700,"Invalid JSON"))
                        continue
                    notification=(isinstance(msg,dict) and "id" not in msg and
                                  msg.get("jsonrpc")=="2.0" and isinstance(msg.get("method"),str))
                    if not notification:
                        pending+=1
                    self.request(msg)
                if b"\n" not in data and len(data)>legacy.MAX_LINE:
                    self.exit_reason="frame_too_large"
                    return
                if eof and data and b"\n" not in data:
                    self.exit_reason="truncated_frame"
                    return
        except (OSError,BrokenPipeError):
            self.exit_reason="channel_closed"
        finally:
            # Fence late completions before the numeric descriptors can be reused.
            with self._waker_lock:
                self._waker=None
                os.close(signal)
                os.close(wake)
            try:
                os.set_blocking(w,was_blocking)
            finally:
                self.end.set()


def serve(*, show_panel=False, test_driver=None):
    os.umask(0o077)
    app=None
    if show_panel:
        from PyQt5.QtCore import QTimer
        from PyQt5.QtWidgets import QApplication
        from console import Panel
        app=QApplication(["Aether"])
    with tempfile.TemporaryDirectory(prefix="aether-broker-") as tmp:
        broker=Broker(Path(tmp)/"fleet")
        panel,agent=broker.pair()
        channel=Stream(agent)
        try:
            if app is not None:
                view=Panel(panel)
                view.show()
                event_loop=threading.Thread(target=channel.run,daemon=True)
                timer=QTimer()
                timer.timeout.connect(lambda: app.quit() if channel.end.is_set() else None)
                timer.start(40)
                event_loop.start()
                try:
                    if test_driver:
                        driver=test_driver(view,broker)
                    app.exec_()
                finally:
                    view.timer.stop()
                    channel.cancel.set()
                    event_loop.join(3)
            else:
                channel.run()
        finally:
            summary=broker.close()
        return {"transport":channel.exit_reason,"broker_id":broker.id, **summary}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--panel",action="store_true",help="Show trusted owner's Qt panel for this MCP session")
    args=p.parse_args()
    result=serve(show_panel=args.panel)
    if result["transport"] not in ("eof","cancelled"):
        print(result["transport"],file=sys.stderr)
        raise SystemExit(2)
