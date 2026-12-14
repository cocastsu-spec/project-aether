"""Per-display worker. Input/output: local JSON lines on inherited anonymous pipes."""
from __future__ import annotations

import base64
import ctypes as C
import io
import json
import os
import sys
import time

from PIL import Image

P, I, U, W, B = C.c_void_p, C.c_int, C.c_uint, C.c_ulong, C.c_char_p
ptr = C.POINTER
ref = C.byref


class _Image(C.Structure):
    _fields_ = [(n, I) for n in ("width", "height", "xoffset", "format")] + [
        ("data", P)] + [(n, I) for n in (
        "byte_order", "bitmap_unit", "bitmap_bit_order", "bitmap_pad",
        "depth", "bytes_per_line", "bits_per_pixel")] + [
        ("red_mask", W), ("green_mask", W), ("blue_mask", W)]


class _Attributes(C.Structure):
    _fields_ = [(n, I) for n in ("x", "y", "width", "height", "border_width", "depth")] + [
        ("visual", P), ("root", W), ("class_", I), ("bit_gravity", I),
        ("win_gravity", I), ("backing_store", I), ("backing_planes", W),
        ("backing_pixel", W), ("save_under", I), ("colormap", W),
        ("map_installed", I), ("map_state", I), ("all_event_masks", C.c_long),
        ("your_event_mask", C.c_long), ("do_not_propagate_mask", C.c_long),
        ("override_redirect", I), ("screen", P)]


class _Error(C.Structure):
    _fields_ = [("type", I), ("display", P), ("resourceid", W), ("serial", W),
                ("error_code", C.c_ubyte), ("request_code", C.c_ubyte),
                ("minor_code", C.c_ubyte)]


def _bind(lib, name, result, *args):
    f = getattr(lib, name)
    f.argtypes = args
    f.restype = result
    return f


class _XSession:
    """Xlib connections live on the worker thread only; never consult the host display."""
    def __init__(self):
        x = C.CDLL("libX11.so.6")
        t = C.CDLL("libXtst.so.6")
        self.x, self.t = x, t
        self.errors = []
        _bind(x, "XOpenDisplay", P, B)
        _bind(x, "XCloseDisplay", I, P)
        _bind(x, "XSync", I, P, I)
        _bind(x, "XFlush", I, P)
        _bind(x, "XDefaultRootWindow", W, P)
        _bind(x, "XKeysymToKeycode", C.c_ubyte, P, W)
        _bind(x, "XStringToKeysym", W, B)
        _bind(x, "XkbKeycodeToKeysym", W, P, C.c_ubyte, I, I)
        _bind(x, "XGetWindowAttributes", I, P, W, ptr(_Attributes))
        _bind(x, "XQueryTree", I, P, W, ptr(W), ptr(W), ptr(ptr(W)), ptr(U))
        _bind(x, "XFree", I, P)
        _bind(x, "XFetchName", I, P, W, ptr(P))
        _bind(x, "XGetInputFocus", I, P, ptr(W), ptr(I))
        _bind(x, "XRaiseWindow", I, P, W)
        _bind(x, "XSetInputFocus", I, P, W, I, W)
        _bind(x, "XMoveResizeWindow", I, P, W, I, I, U, U)
        _bind(x, "XQueryPointer", I, P, W, ptr(W), ptr(W), ptr(I), ptr(I), ptr(I), ptr(I), ptr(U))
        _bind(x, "XGetImage", ptr(_Image), P, W, I, I, U, U, W, I)
        _bind(x, "XDestroyImage", I, ptr(_Image))
        _bind(t, "XTestQueryExtension", I, P, ptr(I), ptr(I), ptr(I), ptr(I))
        _bind(t, "XTestFakeKeyEvent", I, P, U, I, W)
        _bind(t, "XTestFakeButtonEvent", I, P, U, I, W)
        _bind(t, "XTestFakeMotionEvent", I, P, I, I, I, W)
        err_fn = C.CFUNCTYPE(I, P, ptr(_Error))

        @err_fn
        def on_error(display, err):
            self.errors.append((err.contents.error_code, err.contents.request_code))
            return 0

        self._on_error = on_error
        _bind(x, "XSetErrorHandler", P, err_fn)(on_error)
        self.d = x.XOpenDisplay(os.environ["DISPLAY"].encode("ascii"))
        if not self.d:
            raise RuntimeError("Cannot open the supplied private display with its authority")
        event, err, maj, minor = I(), I(), I(), I()
        if not t.XTestQueryExtension(self.d, ref(event), ref(err), ref(maj), ref(minor)):
            raise RuntimeError("XTEST not supported")
        self.xtest = f"{maj.value}.{minor.value}"
        self.root = x.XDefaultRootWindow(self.d)
        self.width, self.height = self.size()
        self._shift = self.keycode("Shift_L")

    def sync(self):
        self.x.XSync(self.d, 0)
        if self.errors:
            errors, self.errors = self.errors, []
            raise RuntimeError(f"X11 request rejected (error, opcode): {errors}")

    def close(self):
        self.x.XCloseDisplay(self.d)

    def attributes(self, win):
        a = _Attributes()
        if not self.x.XGetWindowAttributes(self.d, win, ref(a)):
            self.sync()
            raise ValueError("Window unavailable")
        return a

    def size(self):
        a = self.attributes(self.root)
        return a.width, a.height

    def describe(self):
        return dict(width=self.width, height=self.height, xtest=self.xtest,
                    display=os.environ["DISPLAY"], root=self.root)

    def windows(self):
        r, parent, kids, n = W(), W(), ptr(W)(), U()
        if not self.x.XQueryTree(self.d, self.root, ref(r), ref(parent), ref(kids), ref(n)):
            raise RuntimeError("Window discovery failed")
        result = []
        try:
            for i in range(n.value):
                win = kids[i]
                a = self.attributes(win)
                if a.map_state != 2 or a.class_ != 1:
                    continue
                name = P()
                title = ""
                if self.x.XFetchName(self.d, win, ref(name)) and name.value:
                    try:
                        title = C.string_at(name.value).decode("utf-8", errors="replace")
                    finally:
                        self.x.XFree(name)
                result.append(dict(id=win, title=title, x=a.x, y=a.y,
                                   width=a.width, height=a.height,
                                   override_redirect=bool(a.override_redirect)))
        finally:
            if kids:
                self.x.XFree(kids)
        return result

    def _window(self, window):
        if type(window) is not int or window not in [w["id"] for w in self.windows()]:
            raise ValueError("Not a visible top-level window on this display")
        return window

    def focus(self, window):
        win = self._window(window)
        self.x.XRaiseWindow(self.d, win)
        self.x.XSetInputFocus(self.d, win, 2, 0)
        self.sync()
        return self.focused()

    def focused(self):
        win, revert = W(), I()
        self.x.XGetInputFocus(self.d, ref(win), ref(revert))
        return win.value

    def resize(self, window, x, y, width, height):
        win = self._window(window)
        if (any(type(n) is not int for n in (x,y,width,height)) or
                not (0 <= x < x+width <= self.width and 0 <= y < y+height <= self.height)):
            raise ValueError("Window must fit within the display")
        self.x.XMoveResizeWindow(self.d, win, x, y, width, height)

    def pointer(self):
        root, child, rx, ry, x, y, mask = W(), W(), I(), I(), I(), I(), U()
        if not self.x.XQueryPointer(self.d, self.root, ref(root), ref(child),
                                    ref(rx), ref(ry), ref(x), ref(y), ref(mask)):
            raise RuntimeError("Pointer not on this screen")
        return dict(x=rx.value, y=ry.value, child=child.value, mask=mask.value)

    def point(self, x, y):
        if type(x) is not int or type(y) is not int or not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError("Point must be a pair of integers inside the display")
        if not self.t.XTestFakeMotionEvent(self.d, 0, x, y, 0):
            raise RuntimeError("Pointer injection unavailable")

    def _button(self, button, down):
        if not self.t.XTestFakeButtonEvent(self.d, button, down, 0):
            raise RuntimeError("Button injection unavailable")

    def click(self, x, y, button=1, count=1):
        if button not in (1, 2, 3) or count not in (1, 2, 3):
            raise ValueError("Invalid button/count")
        self.point(x,y)
        for i in range(count):
            if i:
                self.sync()
                time.sleep(.055)
            self._button(button,True)
            self._button(button,False)

    def drag(self, x1, y1, x2, y2, duration=.25):
        if type(x2) is not int or type(y2) is not int or not (0 <= x2 < self.width and 0 <= y2 < self.height):
            raise ValueError("Drag endpoint outside display")
        if not 0 <= duration <= 5:
            raise ValueError("Drag duration must be 0..5 seconds")
        self.point(x1,y1)
        steps = max(2,round(60*duration))
        self._button(1,True)
        try:
            for i in range(1,steps+1):
                self.x.XFlush(self.d)
                time.sleep(duration/steps)
                self.point(round(x1+(x2-x1)*i/steps), round(y1+(y2-y1)*i/steps))
        finally:
            self._button(1,False)

    def scroll(self, steps):
        if type(steps) is not int or not (-60 <= steps <= 60):
            raise ValueError("Scroll steps must be -60..60")
        button = 4 if steps > 0 else 5
        for _ in range(abs(steps)):
            self._button(button,True)
            self._button(button,False)

    def keycode(self, name):
        keysym = self.x.XStringToKeysym(name.encode("ascii"))
        code = self.x.XKeysymToKeycode(self.d, keysym) if keysym else 0
        if not code:
            raise ValueError(f"Unknown key {name!r}")
        return code

    def chord(self, codes):
        pressed=[]
        try:
            for code in codes:
                if not self.t.XTestFakeKeyEvent(self.d, code, True, 0):
                    raise RuntimeError("Key injection unavailable")
                pressed.append(code)
        finally:
            for code in reversed(pressed):
                self.t.XTestFakeKeyEvent(self.d, code, False, 0)

    def press(self, combo):
        aliases={"ctrl":"Control_L","control":"Control_L","alt":"Alt_L","shift":"Shift_L",
                 "super":"Super_L","meta":"Super_L","enter":"Return","esc":"Escape",
                 "tab":"Tab","return":"Return","space":"space","backspace":"BackSpace",
                 "delete":"Delete","left":"Left","right":"Right","up":"Up","down":"Down"}
        names = combo.split("+")
        if not 1 <= len(names) <= 6:
            raise ValueError("Expected a single key or modifier chord")
        self.chord([self.keycode(aliases.get(n.lower(), n.lower() if len(n)==1 else n)) for n in names])

    def glyph(self, ch):
        if ch in ("\n", "\t"):
            return [self.keycode("Return" if ch=="\n" else "Tab")]
        if not 32 <= ord(ch) <= 126:
            raise ValueError("Only printable US ASCII, newline and tab supported")
        code = self.x.XKeysymToKeycode(self.d, ord(ch))
        if code:
            for level in (0,1):
                if self.x.XkbKeycodeToKeysym(self.d, code, 0, level) == ord(ch):
                    return [self._shift, code] if level else [code]
        raise ValueError("Character not mapped at normal/shift level")

    def type_text(self, text, interval=0):
        if not isinstance(text,str) or len(text)>4096 or not (0 <= interval <= .5) or len(text)*interval > 8:
            raise ValueError("At most 4096 characters and 8 seconds of typing delay per call")
        # Validate first: never silently truncate at an unsupported character.
        chords=[self.glyph(ch) for ch in text]
        for chord in chords:
            self.chord(chord)
            if interval:
                self.x.XFlush(self.d)
                time.sleep(interval)

    def screen(self, window=None):
        win = self.root if window is None else self._window(window)
        a = self.attributes(win)
        if not (0 < a.width <= 8192 and 0 < a.height <= 8192):
            raise ValueError("Unsupported capture size")
        image = self.x.XGetImage(self.d, win, 0, 0, a.width, a.height, W(-1).value, 2)
        if not image:
            self.sync()
            raise RuntimeError("Window pixels unavailable")
        try:
            info=image.contents
            if (info.byte_order != 0 or info.bits_per_pixel not in (24,32) or
                    (info.red_mask, info.green_mask, info.blue_mask)!=(0xff0000,0xff00,0xff)):
                raise RuntimeError("Unsupported X visual; expected little-endian 24-bit TrueColor")
            raw = C.string_at(info.data, info.bytes_per_line*a.height)
            mode = "BGRX" if info.bits_per_pixel==32 else "BGR"
            rgb=Image.frombytes("RGB", (a.width,a.height), raw, "raw", mode, info.bytes_per_line, 1)
        finally:
            self.x.XDestroyImage(image)
        buf=io.BytesIO()
        rgb.save(buf,format="PNG",compress_level=2)
        return base64.b64encode(buf.getvalue()).decode("ascii")


def main():
    try:
        s=_XSession()
        s.sync()
    except Exception as exc:
        print(json.dumps({"error":str(exc)}), flush=True)
        return 1
    ops={"describe":s.describe, "windows":s.windows, "focused":s.focused, "focus":s.focus,
         "resize":s.resize, "pointer":s.pointer, "hover":s.point, "click":s.click,
         "drag":s.drag, "scroll":s.scroll, "press":s.press, "type_text":s.type_text, "screen":s.screen}
    print(json.dumps({"ok":s.describe()}),flush=True)
    try:
        for line in sys.stdin:
            try:
                msg=json.loads(line)
                if msg["op"]=="close":
                    break
                result=ops[msg["op"]](*msg["args"])
                s.sync()
                response={"ok":result}
            except Exception as exc:
                try:
                    s.sync()
                except Exception as err:
                    exc=err
                response={"error":str(exc)}
            print(json.dumps(response), flush=True)
    finally:
        s.close()
    return 0


if __name__=="__main__":
    raise SystemExit(main())
