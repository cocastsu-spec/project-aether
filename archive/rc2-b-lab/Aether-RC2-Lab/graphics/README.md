# Aether · graphics and computer-use bridge

**Verified scope:** independent cooperative Qt applications, not arbitrary desktop windows. Each active `Computer` owns a child process with a real Qt event loop and widget tree. Qt renders its own widget hierarchy without an external display. The adapter uses Qt Test mouse/key events, Qt mouse moves with a held-button mask, and input-method events for non-ASCII text. It grabs actual widget pixels and optionally feeds them to FFmpeg while the event loop runs. No input is sent to the host desktop. A local X11 adapter exists separately; its server could not start in this cloud and its interactions are **unverified**. Nothing silently falls back from X11 to Qt.

## Reproduce

From the release root on Debian Linux, use a new path every run:

```sh
python3 -m graphics.verify ./my-qt-verification
```

The command defaults to the explicit `offline` sandbox profile. It needs Python 3.11+, the runtime's offline launcher, Debian `/usr/bin/python3` with PyQt5 including QtTest, the offscreen QPA plugin, fonts, and FFmpeg with PNG, H.264/libx264 and ffprobe. `--isolation trusted-process` is a separate, non-sandboxed test for trusted synthetic fixtures only. It must not be used as a security fallback or reported as a sandbox pass.

Two controllers each operate a separate native work-note form. First one moves the slider during the other one's note entry and Save click. The roles reverse. The test requires movement while the peer is actually typing, native widget events, correct text in each separate work note, two changing screenshots, two decodable videos, and a working survivor after the other app stops. It writes `result.json`, before/after PNGs, per-app input histories, MP4s, and metadata. `PASS_COOPERATIVE_QT_ONLY` is not desktop, browser, network, security, or whole-product acceptance. The independent QA gate uses a different application and its own event instrumentation.

## Trusted controller API

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from graphics import Computer
from runtime import Fleet

with TemporaryDirectory() as root, Fleet(root, isolation="offline") as fleet:
    box = fleet.create(owner="analyst", task="Review the order", width=880, height=550).start()
    try:
        with Computer(box) as cu:
            x, y, w, h = cu.describe()["rects"]["entry"]
            cu.click(x + w//2, y + h//2)
            cu.type_text("Đã kiểm tra")
            cu.press("Return")
            print(cu.screenshot(Path("evidence.png")))
            print(cu.state()["clicks"])
    finally:
        box.destroy()
```

- `describe()` returns backend, size and named widget rectangles in [x, y, width, height] format. `windows()` exposes a single application root in cooperative mode. `focus(1)`, `focused()` and `pointer()` refer only to this surface.
- `hover(x,y)`, `click(x,y,button=1,count=1)`, `double_click(x,y)`, `drag(x1,y1,x2,y2,duration=.25)`, `scroll(steps)`, `press("Ctrl+A")` and `type_text(text,interval=0)` address the child directly. An instance lock serializes that one connection, never other boxes. Long actions run Qt event processing internally. Avoid secrets: the demonstration application returns its text and recent event details in `state()` for testing. The app's Save button writes only `work-note.txt` in its own HOME. This is a synthetic note app, not a general editor or browser.
- `screen_png()` returns bytes. `screenshot(path)` writes to a trusted caller-selected path and returns box/task/generation, wall-clock capture time, elapsed nanoseconds and SHA-256. It does not invent a cursor overlay or capture the host. `state()` exposes recent cooperative events (at most 4096) using the host kernel monotonic clock; this is not a system accessibility API.
- `start_recording(fps=10)` and `stop_recording()` opt into an encoder inside the worker's environment. Copy the completed MP4 and JSON sidecar from its box HOME before destroy. Stop explicitly and check the return; an unsuccessful recording must not be counted. FFmpeg runs only while requested. The MP4 uses sampled constant-rate frames, not gap-free real time: use the sidecar's nanosecond offsets for timing. CPU saturation, app stalls or pausing may reduce sample density. There is no audio.
- `Computer(box,qt_factory=path)` is a trusted local development hook. The factory file defines `create(width,height,box_id,task)` returning a Qt 5 QWidget. For offline mode its source must first be pinned by `Fleet(...,trusted_payloads=[path])`. Do not expose this argument, arbitrary controller paths, or the launcher to untrusted clients. The default named controls are `entry` (QLineEdit), `button` (QPushButton), and `slider` (QSlider); custom apps can omit them. For keyboard and pointer operations the focused widget and hit tests determine the target.
- A timed-out or lost worker raises `GraphicsError`; closed or paused workers do not accept input. Call `close()` before stopping a box. A new generation requires a fresh worker.

## Limits and source basis

A cooperative QWidget surface does not supply an operating-system desktop, arbitrary app injection, native browser, system-wide terminal, shell, capture of other processes or a complete accessibility tree. It is not a substitute for a dedicated desktop backend. Window resizing is currently specific to the unverified X11 path. In the trusted-process profile, separate HOME and pipes are not a security boundary. The operating system and runtime, not this graphics library, determine isolation policy.

The X11 worker expects its own managed display and Xauthority; XTEST, TrueColor and an explicit Linux X11 runtime are required. Its implementation is not qualified until it runs on a suitable host. No X11 recordings are claimed.

Design references: [Qt Test](https://doc.qt.io/qt-6/qtest.html), [QWidget::grab](https://doc.qt.io/qt-6/qwidget.html#grab), [Qt platform abstraction](https://doc.qt.io/qt-6/qpa.html), [X.Org XTEST](https://www.x.org/releases/current/doc/libXtst/xtestlib.html) and [FFmpeg formats](https://ffmpeg.org/ffmpeg-formats.html). The Qt links describe general API behavior; tests here use the installed PyQt5/Qt 5 runtime, not Qt 6.
