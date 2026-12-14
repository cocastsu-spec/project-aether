"""Regenerate a compact calibration from the exact released RC1, without extracting it."""
from pathlib import Path
import hashlib
import io
import json
import math
import sys
import zipfile

SOURCE = "034c3a2e4a6dbd7ff04a38376ea9f5baf73fb9ca1d0e794aaea503f096999c8a"
PREFIX = "Aether-Linux-Preview-RC1/evidence/benchmark/"
MIB = 1 << 20


def derive(path):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE:
        raise ValueError("not the pinned RC1 release")
    source = zipfile.ZipFile(io.BytesIO(data))

    def read(name):
        return json.loads(source.read(PREFIX + name))

    rows = read("summary.json")
    pinned = read("pinned.json")
    if len(rows) != 8:
        raise ValueError("incomplete run set")
    results = []
    for row in rows:
        report = read(row["id"] + "/report.json")
        n = row["n"]
        if not (report["source"] == report["source_after"] == pinned
                and report["stable_source"] and row["status"] == report["status"] == "PASS"
                and report["isolation"] == "offline" and len(report["computers"]) == n
                and report["backend"] == "qt-offscreen"
                and all((c["describe"]["width"], c["describe"]["height"]) == (1024, 640)
                        for c in report["computers"])):
            raise ValueError("unverified, mixed or incompatible run: " + row["id"])
        samples = report["samples"]
        launches = [s for s in samples if s["label"].startswith("launched-")]
        previous = [samples[0], *launches[:-1]]
        cpu_peak = max((s["cpu_sec"] - p["cpu_sec"]) * 1e9 / (s["t"] - p["t"])
                       for s, p in zip(launches, previous))
        challenge = [s for s in samples if s["label"].startswith(("cycle-", "challenge-"))]
        results.append(dict(id=row["id"], n=n, fps=row["record_fps"],
                            max_launch_millicores=math.ceil(cpu_peak * 1000),
                            max_launch_mib=math.ceil(max(s["pss"] - p["pss"]
                                                        for s, p in zip(launches, previous)) / MIB),
                            max_challenge_mib=math.ceil(max(s["pss"] for s in challenge) / MIB / n),
                            active_millicores=math.ceil(row["worker_cpu_cores"] * 1000 / n),
                            max_processes=math.ceil(max(len(s["children"]) for s in challenge) / n)))
    off = [r for r in results if r["fps"] == 0]
    rec = [r for r in results if r["fps"] == 10]

    def peak(key, runs=results):
        return max(r[key] for r in runs)
    # Synthetic planning weights, not bounds, percentiles or throughput guarantees.
    steady_mib = 2 * max(peak("max_launch_mib"), peak("max_challenge_mib", off))
    box = dict(mib=steady_mib, mcpu=2 * peak("active_millicores", off),
               procs=2 * peak("max_processes", off), surfaces=1, encoders=0)
    extra = dict(mib=2 * max(0, peak("max_challenge_mib", rec) - min(r["max_challenge_mib"] for r in off)),
                 mcpu=2 * max(0, peak("active_millicores", rec) - min(r["active_millicores"] for r in off)),
                 procs=2 * (peak("max_processes", rec) - peak("max_processes", off)),
                 surfaces=0, encoders=1)
    start = dict(box, mcpu=max(box["mcpu"], math.ceil(1.25 * peak("max_launch_millicores"))))
    return {"source_sha256": SOURCE, "measurements": results, "startup": start,
            "active": box, "recorder": extra}


if __name__ == "__main__":
    print(json.dumps(derive(sys.argv[1]), indent=2, sort_keys=True))
