"""Test-only: stop this Qt app inside Save after a real write, before its reply."""
import __main__
import hashlib
import json
import os
from pathlib import Path
import time

from PyQt5.QtWidgets import QPushButton


def create(width, height, box_id, task):
    window = __main__.make_demo(width, height, box_id, task)
    home = Path.home()
    identity = {"box_id": box_id, "worker_pid_in_namespace": os.getpid(),
                "worker_start_ticks": int(Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()[19]),
                "pid_namespace": os.readlink("/proc/self/ns/pid")}
    with (home / ".worker").open("x") as f:
        json.dump({**identity, "ready_ns": time.monotonic_ns()}, f)

    def interrupt():
        if not (home / ".arm").is_file():
            return
        # The original slot was connected first. Losing its ack is indecisive
        # even when the verifier can later see a changed file.
        data = (home / "work-note.txt").read_bytes()
        with (home / ".exit").open("x") as f:
            json.dump({**identity, "save_callback_ns": time.monotonic_ns(),
                       "revision": window.property("saved_revision"),
                       "sha256": hashlib.sha256(data).hexdigest()}, f)
        os._exit(73)

    window.findChild(QPushButton, "button").clicked.connect(interrupt)
    return window
