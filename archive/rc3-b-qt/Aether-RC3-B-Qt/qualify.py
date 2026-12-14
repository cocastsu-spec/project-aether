"""Installed-package qualification. Source and outputs go into different directories."""
from hashlib import sha256
import importlib.metadata as md
import json
import os
from pathlib import Path
import re
import struct
import subprocess as sp
import sys

ROOT = Path(__file__).resolve().parent
PY = "/usr/bin/python3"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def image(path, stamp):
    raw = path.read_bytes()
    need(sha256(raw).hexdigest() == stamp and raw[:8] == b"\x89PNG\r\n\x1a\n" and
         struct.unpack(">II", raw[16:24]) == (1024, 640), "Broken or wrong-size frame: " + path.name)


def close_check(summary):
    return (summary["transport"] == "eof" and summary["profiles"] == 0 and
            not summary["cleanup_pending"] and summary["ledger"]["active_entries"] == 0
            and not any(summary["ledger"]["reserved"].values()))


def run(out):
    try:
        sdk = md.version("mcp")
    except md.PackageNotFoundError:
        sdk = "missing"
    need(sdk == "1.29.0", "Full verification uses a Python environment with mcp==1.29.0. See README.md.")
    records = []
    env = dict(os.environ, LANG="C.UTF-8", LC_ALL="C.UTF-8", PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)

    def step(name, command, minimum=0, cwd=ROOT):
        print("Running", name, flush=True)
        p = sp.run(command, cwd=cwd, env=env, stdout=sp.PIPE, stderr=sp.STDOUT,
                   timeout=110, encoding="utf-8")
        if p.returncode:
            raise RuntimeError(name + " failed:\n" + p.stdout[-2400:])
        entry = {"name": name, "exit_code": p.returncode}
        if minimum:
            match = re.search(r"Ran (\d+) tests? in ", p.stdout)
            need(match and int(match.group(1)) >= minimum and p.stdout.rstrip().endswith("OK"),
                 "Partial or skipped test suite: " + name)
            entry["passed"] = int(match.group(1))
            (out / (name + ".txt")).write_text(p.stdout, encoding="utf-8")
        records.append(entry)

    step("runtime", [PY, "-B", "-m", "unittest", "discover", "-s", "runtime/tests", "-v"], 14)
    step("admission", [PY, "-B", "-m", "unittest", "test_admission", "-v"], 12,
         ROOT / "rc2-scheduler")
    step("broker", [PY, "-I", "-B", "rc3-broker/test_broker.py"], 8)
    step("direct-panel", [PY, "-I", "-B", "aether.py", "smoke", str(out / "direct")])
    step("sdk", [sys.executable, "-I", "-B", "rc3-broker/replay.py", str(out / "sdk")])
    step("review", [PY, "-I", "-B", "qa/rc3-ux/workflow.py", str(out / "review")])
    step("saved-bytes", [sys.executable, "-I", "-B", "rc3-broker/acceptance/verify_saved.py",
                         str(out / "saved")])
    step("long-append", [PY, "-I", "-B", "append_gate.py", str(ROOT), str(out / "append")])
    step("stdio-long-append", [PY, "-I", "-B", "serve_gate.py", str(out / "stdio")])
    step("independent-save-ux", [PY, "-I", "-B", "qa/rc3b-ux/acceptance.py",
                                 str(ROOT), str(out / "save-ux")])
    step("source-integrity", [PY, "-I", "-B", "aether.py", "check"])
    direct = read(out / "direct/smoke.json")
    for key in ("note", "progress"):
        image(out / "direct" / (key + ".png"), direct[key]["sha256"])
    api = read(out / "sdk/report.json")
    initial, updated = api["mcp_capture"], api["after_agent_capture"]
    for frame in (initial, updated):
        image(out / "sdk" / (frame["sha256"][:10] + ".png"), frame["sha256"])
    need(api["status"] == "PASS_SHARED_COOPERATIVE_QT_ONLY" and api["sdk"] == sdk and
         api["protocol"] == "2025-11-25" and len(api["checks"]) >= 22,
         "Wrong SDK, protocol, or incomplete shared broker replay")
    need(initial["box_id"] == updated["box_id"] and initial["sha256"] != updated["sha256"]
         and initial["sha256"] == read(out / "sdk/operator.json")["frame"]["sha256"]
         and updated["sha256"] == read(out / "sdk/returned.json")["frame"]["sha256"],
         "Mismatch between agent and panel images")
    moves, edits = api["slider_events"], api["edit_events"]
    need(min(moves) < min(edits) < max(edits) < max(moves), "No app-level timing overlap")
    review = read(out / "review/checks.json")
    need(len(review) >= 23 and all(v is True for v in review.values()) and
         {"reset_target_on_switch", "disable_blank_append", "pending_receipt_visible",
          "small_viewport", "late_result_not_applied_to_B"} <= review.keys(),
         "Panel regression or missing test")
    for label, frame in zip(("slider", "editor"), read(out / "review/mcp-frames.json"), strict=True):
        image(out / "review" / ("mcp-" + label + ".png"), frame["sha256"])
    need(close_check(api["cleanup"]) and close_check(read(out / "review/cleanup.json"))
         and direct["eof_cleanup"], "Incomplete EOF cleanup")
    frozen = read(ROOT / "SOURCES.json")
    for key, stamp in read(out / "review/source.json").items():
        need(frozen["files"][key] == stamp == digest(ROOT / key), "Source drift: " + key)
    appended = read(out / "append/report.json")
    need(appended["status"] == "PASS" and appended["expected_position"] == appended["suffix_position"] == 80
         and appended["observed"] == appended["initial"] + appended["suffix"]
         and appended["profiles"] == appended["active_reservations"] == 0,
         "Long append mispositioned text or failed to clean up")
    saves = read(out / "saved/report.json")
    points = saves["points"]
    need(len(points) == 5 and points[0]["readback"] is None and saves["cleanup"]
         and saves["suffix_index"] == 80 and [i["dirty"] for i in points] == [True, False, True, True, False]
         and [i["revision"] for i in points] == [0, 1, 1, 1, 2]
         and points[1]["readback"] == points[2]["readback"] == points[3]["readback"] != points[4]["readback"],
         "Unexpected file mutation, or saved proof incomplete")
    for i, point in enumerate(points, 1):
        image(out / "saved" / (str(i) + ".png"), point["png_sha256"])
        if point["readback"]:
            path = out / "saved" / (str(i) + ".saved")
            expected = (points[1 if i in (2, 3, 4) else 4]["visible"] + "\n").encode()
            need(path.read_bytes() == expected and digest(path) == point["readback"]["sha256"],
                 "Saved synthetic note bytes mismatch")
    for row in (out / "saved/SHA256SUMS").read_text().splitlines():
        stamp, name = row.split("  ",1)
        need(Path(name).name == name and digest(out / "saved" / name) == stamp, "Save manifest mismatch")
    audit = read(out / "save-ux/report.json")
    details = read(out / "save-ux/checks.json")
    need(audit["status"] == "PASS_TEMPORARY_NOTE" and audit["suffix_at"] == 80 and
         not audit["failed"] and audit["checked"] == len(details) == 43 and
         all(v is True for v in details.values()), "Independent save UI regression")
    for key, stamp in read(out / "save-ux/source.json").items():
        need(frozen["files"][key] == stamp == digest(ROOT / key), "Source drift: " + key)
    need(close_check(read(out / "save-ux/cleanup.json")), "Unconfirmed save UI cleanup")
    summary = dict(independent_save_ux_checks=len(details), status="PASS_SHARED_QT_PREVIEW", source_id=frozen["source_id"],
                   steps=records, sdk=sdk, protocol=api["protocol"], sdk_checks=len(api["checks"]),
                   independent_ui_checks=len(review), matched_guest_pngs=11, long_append_at=appended["suffix_position"],
                   saved_bytes=[(p["readback"] or {}).get("size") for p in points], gui_backend="Qt offscreen",
                   slider_moves=len(moves), edit_events=len(edits), edits_within_peer_drag=True,
                   caveat="Local cooperative notes only; temporary session, no durable broker or full desktop.")
    (out / "report.json").write_text(json.dumps(summary, indent=2) + "\n")
    # Fontconfig may create a local cache under the UI fixture. It is not test evidence.
    files = sorted(p for p in out.rglob("*") if p.is_file()
                   and not p.is_relative_to(out / "review/tmp")
                   and not p.is_relative_to(out / "review/run")
                   and not p.is_relative_to(out / "save-ux/tmp")
                   and not p.is_relative_to(out / "save-ux/xdg")
                   and p.name != "stderr.log")
    need(all(not p.is_symlink() for p in files), "Unexpected symlink in evidence")
    (out / "SHA256SUMS").write_text("".join(digest(f) + "  " + f.relative_to(out).as_posix() +
                                               "\n" for f in files), encoding="utf-8")
    print(json.dumps(summary), flush=True)
