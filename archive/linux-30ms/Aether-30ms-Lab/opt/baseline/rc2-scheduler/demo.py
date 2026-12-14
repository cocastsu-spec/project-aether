"""Read-only advisory host ledger; simulates admission only, never launches workloads."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import shutil
import time

from admission import ACTIVE, BOOT, VIDEO, Cost, Denied, Ledger, Reading


def _cpu():
    # Counters are aggregate; omit guest and guest_nice, already in user/nice.
    with open("/proc/stat") as f:
        vals = list(map(int, f.readline().split()[1:9]))
    return sum(vals), vals[3]


def _read(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def advisory_host(directory):
    """Linux-only. This example uses NO observed-usage credits."""
    mib = 1 << 20
    max_cpu = len(os.sched_getaffinity(0)) * 1000
    memory = next(int(line.split()[1]) // 1024
                  for line in Path("/proc/meminfo").read_text().splitlines()
                  if line.startswith("MemAvailable:"))
    disk = shutil.disk_usage(directory).free // mib
    cg = Path("/sys/fs/cgroup")
    # Where visible, take the tighter controller limit through all ancestors.
    # An inaccessible limit remains UNKNOWN and is never called a hard quota.
    relative = next((line[3:] for line in (_read("/proc/self/cgroup") or "").splitlines()
                     if line.startswith("0::/")), None)
    controllers = []
    proc_free = None
    if relative and ".." not in Path(relative).parts:
        node = cg / relative.lstrip("/")
        while node.is_relative_to(cg) and node.is_dir():
            for target in ("memory", "pids"):
                maximum = _read(node / (target + ".max"))
                if maximum and maximum.isdecimal():
                    used = _read(node / (target + ".current"))
                    if not used or not used.isdecimal():
                        raise Denied("UNKNOWN:" + target)
                    remain = max(0, int(maximum) - int(used))
                    if target == "memory":
                        memory = min(memory, remain // mib)
                    else:
                        proc_free = min(proc_free, remain) if proc_free is not None else remain
                    controllers.append(target)
            cpu = _read(node / "cpu.max")
            if cpu and cpu.split()[0].isdecimal():
                quota, period = map(int, cpu.split())
                max_cpu = min(max_cpu, quota * 1000 // period)
                controllers.append("cpu")
            if node == cg:
                break
            node = node.parent
    total0, idle0 = _cpu()
    time.sleep(.1)
    total, idle = _cpu()
    if total <= total0 or idle < idle0:
        raise Denied("UNKNOWN:cpu_sample")
    # Leave 25% CPU and 20% available memory, at least 256 MiB. No capacity forecast.
    cpu_free = max(0, max_cpu * ((idle - idle0) * 4 - (total - total0)) // (4 * (total - total0)))
    available_mib = max(0, memory - max(256, memory // 5))
    available_disk = max(0, disk - max(512, disk // 10))
    # Surfaces and software encoders are policy weights derived from the same
    # RAM/CPU budget, not measurements of a GPU, PID controller, or hard quota.
    surfaces = available_mib // ACTIVE.mib
    encoders = cpu_free // VIDEO.mcpu
    plan_procs = surfaces * ACTIVE.procs + encoders * VIDEO.procs
    procs = plan_procs if proc_free is None else min(plan_procs, max(0, proc_free - 16))
    free = Cost(available_mib, cpu_free, available_disk, procs, surfaces, encoders)
    return Reading(time.monotonic_ns(), free, {}), {
        "calculation": "illustrative admission, not a maximum stable fleet size",
        "visible_finite_cgroup_limits": sorted(set(controllers)),
        "pid_capacity": "visible cgroup" if proc_free is not None else "UNKNOWN; local policy only",
        "surface_and_encoder_capacity": "derived software weights; not physical slots",
    }


def run():
    r, info = advisory_host(Path(__file__).parent)
    ledger = Ledger(r.free)
    result = dict(host=info, limits=asdict(r.free), app_start=asdict(BOOT), active=asdict(ACTIVE),
                  video_increment=asdict(VIDEO), scenario="SIMULATED_LEDGER_ONLY")
    try:
        ticket = ledger.begin("preview", 1, r, disk_mib=16)
        result["launch"] = ledger.inspect(r)
        ledger.ready(ticket)
        v = ledger.start_video(ticket, r, disk_mib=16)
        result["recording"] = ledger.inspect(r)
        ledger.finish_video(v, finalized=True)
        ledger.retire(ticket, scope_empty=True)
        result["released"] = ledger.inspect(r)
    except Denied as e:
        result["denied"] = e.reasons
    return result


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
