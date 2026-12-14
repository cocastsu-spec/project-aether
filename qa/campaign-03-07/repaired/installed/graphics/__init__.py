"""Aether's box-scoped interaction adapter, one anonymous-pipe worker per computer."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import threading
import time


class GraphicsError(RuntimeError):
    """The bound surface is not available or rejected the operation."""


class Computer:
    """Open a cooperative Qt surface or attach to the managed X11 display of a running box.

    This is a trusted controller-side API, not a capability exposed directly to guests.
    Each instance has its own child process and I/O lock. A lock never spans two boxes.
    """
    def __init__(self, box, *, qt_factory=None, timeout=15):
        self.box=box
        self._lock=threading.RLock()
        self._child=None
        self._closed=False
        self._timeout=float(timeout)
        self._recording=False
        if not 0 < self._timeout <= 300:
            raise ValueError("timeout must be in (0,300]")
        env=box.env
        if not env.get("AETHER_BOX_ID") or env["AETHER_BOX_ID"]!=str(box.id):
            raise GraphicsError("Expected the managed box environment and matching identity")
        self._generation=str(env["AETHER_GENERATION"])
        self._home=Path(env["HOME"])
        if not self._home.is_absolute() or not self._home.is_dir():
            raise GraphicsError("A private home directory is required")
        if env.get("QT_QPA_PLATFORM")=="offscreen" and not env.get("DISPLAY"):
            self.backend="qt-offscreen"
            argv=["/usr/bin/python3", "-I", str(Path(__file__).with_name("_qt_worker.py").resolve())]
            if qt_factory is not None:
                path=Path(qt_factory).resolve(strict=True)
                if not path.is_file() or path.suffix!=".py":
                    raise GraphicsError("The trusted cooperative factory must be a Python file")
                argv.append(str(path))
        elif (re.fullmatch(r":[0-9]+(?:\.0)?",env.get("DISPLAY","")) and
              env.get("XAUTHORITY") and Path(env["XAUTHORITY"]).is_file() and
              qt_factory is None):
            self.backend="x11"
            argv=["/usr/bin/python3","-I",str(Path(__file__).with_name("_worker.py").resolve())]
        else:
            raise GraphicsError("No supported managed surface, refusing host display fallback")
        try:
            self._child=box.launch(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
            self._info=self._read()
            if self.backend=="qt-offscreen":
                if self._info.get("box_id")!=str(box.id) or self._info.get("generation")!=self._generation:
                    raise GraphicsError("Surface returned the wrong box identity/generation")
            elif self._info.get("display")!=env["DISPLAY"]:
                raise GraphicsError("X11 worker selected the wrong display")
        except BaseException:
            self.close()
            raise

    @property
    def pid(self):
        return self._child.pid

    def _read(self):
        deadline=time.monotonic()+self._timeout
        raw=bytearray()
        out=self._child.stdout.fileno()
        while True:
            left=deadline-time.monotonic()
            if left<=0 or not select.select([out],[],[],left)[0]:
                self._terminate()
                raise GraphicsError(f"Surface response exceeded {self._timeout:g}s; worker stopped")
            chunk=os.read(out,65536)
            if not chunk:
                raise GraphicsError("Surface stopped; inspect this box's application log")
            raw.extend(chunk)
            if len(raw)>128*1024*1024:
                self._terminate()
                raise GraphicsError("Surface response exceeds 128 MiB")
            if raw.endswith(b"\n"):
                break
        try:
            response=json.loads(raw)
            if "error" in response:
                raise GraphicsError(response["error"])
            return response["ok"]
        except (ValueError,KeyError,TypeError) as exc:
            self._terminate()
            raise GraphicsError("Invalid surface reply; worker stopped") from exc

    def _call(self,op,*args):
        with self._lock:
            if self._closed or self._child.poll() is not None:
                raise GraphicsError("Surface closed")
            if self.box.state!="running":
                raise GraphicsError("Surface is not running")
            if str(self.box.generation)!=self._generation:
                raise GraphicsError("Stale surface generation; attach a new controller")
            payload=(json.dumps({"op":op,"args":args},allow_nan=False)+"\n").encode()
            if len(payload)>128*1024:
                raise GraphicsError("Request too large")
            try:
                self._child.stdin.write(payload)
                self._child.stdin.flush()
                return self._read()
            except (BrokenPipeError,OSError) as exc:
                raise GraphicsError("Transport unavailable") from exc

    def describe(self):
        return self._call("describe")

    def state(self, *, history=None):
        """Qt history can be bounded; no argument preserves the original full trace."""
        if history is None:
            return self._call("state")
        if type(history) is not int or not 0 <= history <= 4096:
            raise ValueError("history out of range")
        return self._call("state", history)

    def _note_visual_state(self, action, target, op_id, sequence):
        if self.backend!="qt-offscreen":
            raise GraphicsError("Visual feedback requires the cooperative Qt fixture")
        return self._call("visual_state",action,target,op_id,sequence)

    def pointer(self):
        return self._call("pointer")

    def windows(self):
        return self._call("windows")

    def focused(self):
        return self._call("focused")

    def focus(self,window):
        return self._call("focus",window)

    def resize(self,window,x,y,width,height):
        return self._call("resize",window,x,y,width,height)

    def hover(self,x,y):
        return self._call("hover",x,y)

    def click(self,x,y,button=1,count=1):
        return self._call("click",x,y,button,count)

    def double_click(self,x,y):
        return self.click(x,y,count=2)

    def drag(self,x1,y1,x2,y2,duration=.25):
        return self._call("drag",x1,y1,x2,y2,duration)

    def scroll(self,steps):
        return self._call("scroll",steps)

    def press(self,combo):
        return self._call("press",combo)

    def type_text(self,text,interval=0):
        return self._call("type_text",text,interval)

    def screen_png(self,window=None):
        result=base64.b64decode(self._call("screen",window),validate=True)
        if not result.startswith(b"\x89PNG\r\n\x1a\n"):
            raise GraphicsError("Malformed capture")
        return result

    def screenshot(self,path,window=None):
        """Save a PNG and return evidence metadata. Destination is a trusted controller path."""
        start=time.monotonic_ns()
        raw=self.screen_png(window)
        end=time.monotonic_ns()
        dest=Path(path)
        with open(os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o600),"wb") as f:
            f.write(raw)
        return dict(path=str(dest),box_id=str(self.box.id),task=self._info.get("task",str(self.box.task)),
                    generation=self._generation,backend=self.backend,window=window,
                    captured_at_ns=time.time_ns(),elapsed_ns=end-start,sha256=hashlib.sha256(raw).hexdigest())

    def _recording_info(self, info, *, finished):
        # Never hand a guest-selected path, even an absolute guest path, to the controller.
        name=Path(str(info.get("path",""))).name
        if (not re.fullmatch(r"capture-[a-f0-9]{32}\.mp4",name) or
                info.get("box_id")!=str(self.box.id) or info.get("task")!=self.box.task):
            raise GraphicsError("Invalid recording identity")
        path=self._home/name
        if self._home.resolve(strict=True)!=self._home:
            raise GraphicsError("Invalid recording home")
        for file in (path,path.with_suffix(".json")):
            if file.is_symlink() or (finished and not file.is_file()):
                raise GraphicsError("Invalid recording file")
        if finished and (name!=self._recording or info.get("generation")!=self._generation):
            raise GraphicsError("Recording changed during capture")
        return {**info,"path":str(path)}

    def start_recording(self,fps=10):
        """Record the cooperative application only; FFmpeg is idle until requested."""
        with self._lock:
            if self.backend!="qt-offscreen":
                raise GraphicsError("Recording not enabled on this backend")
            info=self._recording_info(self._call("start_recording",fps),finished=False)
            self._recording=Path(info["path"]).name
            return info

    def stop_recording(self):
        with self._lock:
            try:
                return self._recording_info(self._call("stop_recording"),finished=True)
            finally:
                self._recording=False

    def _terminate(self):
        if self._child is None or self._child.poll() is not None:
            return
        self._child.terminate()
        try:
            self._child.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self._child.kill()
            self._child.wait(timeout=2)

    def close(self):
        with self._lock:
            if self._closed:
                return
            if self._recording:
                try:
                    self.stop_recording()
                except (OSError,RuntimeError,PermissionError):
                    pass
            self._closed=True
            child=self._child
            if child is None:
                return
            try:
                if child.poll() is None:
                    child.stdin.write(b'{"op":"close"}\n')
                    child.stdin.flush()
                    child.wait(timeout=2)
            except (BrokenPipeError,OSError,subprocess.TimeoutExpired):
                self._terminate()
            finally:
                for pipe in (child.stdin,child.stdout):
                    if pipe:
                        try:
                            pipe.close()
                        except OSError:
                            pass

    def __enter__(self):
        return self

    def __exit__(self,*args):
        self.close()
