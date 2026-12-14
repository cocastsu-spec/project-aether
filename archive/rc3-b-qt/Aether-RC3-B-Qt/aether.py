#!/usr/bin/env python3
"""Local, temporary Qt preview. No daemon, remote endpoint, or host installation."""
from __future__ import annotations
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "SHA256SUMS"
PY = "/usr/bin/python3"
BROKER = ROOT / "rc3-broker" / "control.py"
CALIBRATION = "028d48380d8772f47ad334e4b50f5edd6b60fd01aa9364f37a26470ca74fbc6e"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def inventory():
    files = {}
    need(MANIFEST.is_file() and not MANIFEST.is_symlink(), "Missing SHA256SUMS")
    for row in MANIFEST.read_text(encoding="utf-8").splitlines():
        stamp, key = row.split("  ", 1)
        need(not key.startswith("/") and "\\" not in key and key not in files
             and all(p not in ("", ".", "..") for p in key.split("/"))
             and key != "SHA256SUMS" and len(stamp) == 64, "Invalid manifest entry")
        path = ROOT / key
        need(path.resolve() == path and path.is_file() and digest(path) == stamp,
             "Missing or changed: " + key)
        files[key] = stamp
    need("aether.py" in files and "rc3-broker/control.py" in files and
         files.get("rc2-scheduler/rc1.json") == CALIBRATION, "Wrong package or profile")
    for path in ROOT.rglob("*"):
        need(not path.is_symlink(), "Unexpected symlink: " + path.name)
        if path.is_dir() or path == MANIFEST:
            continue
        need(path.relative_to(ROOT).as_posix() in files, "Unlisted file: " + path.name)
    return files


def new_dir(path):
    path = path.expanduser().absolute()
    need(not path.is_symlink() and not path.exists(), "Please choose a NEW directory")
    need(not path.resolve().is_relative_to(ROOT), "Choose a directory OUTSIDE this package")
    path.mkdir(mode=0o700, parents=True, exist_ok=False)
    return path


def install(target, files):
    target = new_dir(target)
    for key, stamp in list(files.items()) + [("SHA256SUMS", digest(MANIFEST))]:
        p = target / key
        p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        data = (ROOT / key).read_bytes()
        need(sha256(data).hexdigest() == stamp, "File changed during install: " + key)
        with p.open("xb") as f:
            f.write(data)
    (target / "aether.py").chmod(0o700)
    sp.run([sys.executable, "-I", "-B", str(target / "aether.py"), "check"], check=True)
    print("Installed in", target)


def show_or_smoke(output=None):
    """Launch the actual --panel command. No test-driver callbacks in this path."""
    sys.path.insert(0, str(ROOT / "rc2-agent-api"))
    from verify import Client, ref
    smoke = output is not None
    if not smoke:
        need((os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) and
             os.environ.get("QT_QPA_PLATFORM") not in ("offscreen", "minimal"),
             "A graphical Linux session is required for demo. Or run: aether.py smoke NEW_FOLDER")
    with tempfile.TemporaryDirectory(prefix="aether-demo-") as tmp:
        work = Path(tmp) / "work"
        work.mkdir(mode=0o700)
        if smoke:
            env = dict(HOME=tmp, LANG="C.UTF-8", PATH="/usr/bin:/bin",
                       QT_QPA_PLATFORM="offscreen", XDG_RUNTIME_DIR=tmp)
        else:
            env = dict(os.environ)
        env["TMPDIR"] = str(work)
        p = sp.Popen([PY, "-I", "-B", str(BROKER), "--panel"], env=env,
                     stdin=sp.PIPE, stdout=sp.PIPE, bufsize=0)
        try:
            c = Client(p)
            tools = c.initialize()
            caps = c.call("capabilities")
            need(caps["profile"] == "qt-offline-1024x640" and
                 caps["ledger_calibration"] == CALIBRATION and
                 caps["isolation"] == "offline" and caps["admission"] == "advisory" and
                 not any(caps[k] for k in ("hard_quota", "durable_recovery", "network",
                                            "desktop", "browser", "arbitrary_execution")),
                 "Unexpected protocol, calibration or privileges")
            a, b = [ref(c.call("provision", op_id="open-" + tag, task=task))
                    for tag, task in (("a", "A · Ghi chú"), ("b", "B · Tiến độ"))]
            need(a["box_id"] != b["box_id"] and len(c.call("list")["boxes"]) == 2,
                 "Expected two distinct temporary apps")
            text = "Chào bạn! "
            c.call("click", op_id="focus", target="entry", **a)
            c.call("type", op_id="hello", text=text, **a)
            c.call("drag", op_id="move", value=65, duration_ms=450, **b)
            if not smoke:
                print("Hai box dùng tạm. Chọn A để nhập thêm, B để đổi thanh trượt. "
                      "Đóng cửa sổ sẽ xóa cả hai, kể cả ghi chú đã lưu.", flush=True)
                need(p.wait() == 0, "Panel exited abnormally")
                return
            left, right = [c.call("observe", **box) for box in (a, b)]
            need(left["text"] == text and left["slider"] == 0 and right["text"] == ""
                 and right["slider"] == 65, "Unexpected cross-box state")
            frames = [c.capture(box, output / label) for box, label in
                      ((a, "note.png"), (b, "progress.png"))]
            need(frames[0]["sha256"] != frames[1]["sha256"], "Indistinguishable box images")
            c.call("destroy", op_id="remove-b", **b)
            need(c.call("observe", **a)["text"] == text, "Retirement affected surviving note")
        finally:
            try:
                p.stdin.close()
            finally:
                try:
                    code = p.wait(timeout=30)
                finally:
                    p.stdout.close()
                    if p.poll() is None:
                        p.terminate()
                        p.wait(timeout=5)
        need(code == 0 and not list(work.iterdir()), "Shutdown left a temporary profile")
        result = dict(status="PASS_LOCAL_QT_OFFSCREEN", tools=sorted(tools), capabilities=caps,
                      note=frames[0], progress=frames[1], eof_cleanup=True)
        (output / "smoke.json").write_text(json.dumps(result, indent=2) + "\n")
        print(result["status"], flush=True)


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "demo", "doctor"):
        sub.add_parser(name)
    for name in ("install", "smoke", "verify"):
        sub.add_parser(name).add_argument("directory", type=Path)
    sub.add_parser("serve").add_argument("--panel", action="store_true")
    args = p.parse_args()
    files = inventory()
    if args.cmd == "check":
        print("Integrity OK:", len(files), "files; not a digital signature.")
        return
    if args.cmd == "install":
        return install(args.directory, files)
    need(sys.platform.startswith("linux") and Path(PY).is_file() and sys.version_info >= (3, 11),
         "Linux with /usr/bin/python3 (3.11+) is required")
    if args.cmd == "doctor":
        return sp.run([PY, "-B", "-m", "runtime", "doctor"], cwd=ROOT).returncode
    if args.cmd == "serve":
        os.execv(PY, [PY, "-I", "-B", str(BROKER)] + (["--panel"] if args.panel else []))
    if args.cmd == "demo":
        return show_or_smoke()
    if args.cmd == "smoke":
        return show_or_smoke(new_dir(args.directory))
    sys.path.insert(0, str(ROOT))
    from qualify import run
    run(new_dir(args.directory))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, RuntimeError, sp.SubprocessError) as exc:
        raise SystemExit(str(exc))
