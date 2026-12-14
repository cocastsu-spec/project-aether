"""Advisory measurement and pressure-based admission for a local Linux fleet.

These estimates neither impose quotas nor promise capacity; the OS remains
authoritative. All paths sampled below are kernel accounting or the fleet root.
"""
from __future__ import annotations

import os
from pathlib import Path
import resource
import shutil
import threading
import time

MiB = 1024 * 1024


def _fields(path):
    return path.read_bytes().rsplit(b')',1)[-1].split()


def sample(children):
    """Measure live session members, not just wrapper PIDs or unrelated processes."""
    leaders = {p.pid for p in children if p.poll() is None}
    pids, cpu, rss, pss, complete = [], 0, 0, 0, True
    if leaders:
        # CONFIG_CHECKPOINT_RESTORE is off in some cloud kernels, so the
        # per-task children file is not portable. Only read aggregate kernel
        # counters for sessions created by our own Popen(start_new_session=True).
        for path in Path('/proc').glob('[0-9]*/stat'):
            try:
                fields = _fields(path)
                if int(fields[3]) not in leaders or fields[0] == b'Z':
                    continue
                pid = int(path.parent.name)
                try:
                    data = (path.parent/'smaps_rollup').read_bytes()
                    kb = next(int(line.split()[1]) for line in data.splitlines()
                              if line.startswith(b'Pss:'))
                    if pss is not None:
                        pss += 1024 * kb
                except (OSError, StopIteration, ValueError):
                    pss = None
                if _fields(path)[19] != fields[19]:
                    complete = False
                    continue
                pids.append(pid)
                cpu += int(fields[11])+int(fields[12])
                rss += int(fields[21])
            except FileNotFoundError:
                continue
            except (OSError, ValueError, IndexError):
                complete = False
    return dict(process_count=len(pids), pids=sorted(pids),
                cpu_seconds=cpu/os.sysconf('SC_CLK_TCK'), rss_bytes=rss*os.sysconf('SC_PAGE_SIZE'),
                pss_bytes=pss, complete=complete and leaders.issubset(pids),
                sampled_ns=time.monotonic_ns())


def _limit(root, key):
    try:
        return int((root/key).read_text().strip())
    except (OSError, ValueError):
        return None


def _remaining(root, key):
    limit = _limit(root,key+'.max')
    used = _limit(root,key+'.current')
    return max(0,limit-used) if None not in (limit,used) else None


def capacity(path):
    mem = None
    try:
        for line in Path('/proc/meminfo').read_text().splitlines():
            if line.startswith('MemAvailable:'):
                mem = int(line.split()[1])*1024
                break
    except (OSError, ValueError, IndexError):
        pass
    root = Path('/sys/fs/cgroup')
    cg = _remaining(root,'memory')
    if cg is not None:
        mem = min(mem,cg) if mem is not None else cg
    fds = None
    try:
        limit = resource.getrlimit(resource.RLIMIT_NOFILE)[0]
        if limit != resource.RLIM_INFINITY:
            fds = max(0,limit-len(os.listdir('/proc/self/fd')))
    except OSError:
        pass
    return dict(available_memory_bytes=mem, free_disk_bytes=shutil.disk_usage(path).free,
                available_fds=fds, available_pids=_remaining(root,'pids'),
                cgroup_memory_known=cg is not None, hard_reservation=False)


class Admission:
    """One conservative accounting ledger per fleet, not a system-wide lock."""
    def __init__(self, path):
        self.path=path
        self._lock=threading.Lock()
        self._entries={}

    def acquire(self, box_id, width, height):
        # Allow non-image worker overhead and transient RGBA/frame buffers.
        # These are provisional planning weights, not a measured maximum.
        cost = 64*MiB + 4*width*height*4
        with self._lock:
            budget=capacity(self.path)
            held=sum(self._entries.values())
            memory=budget['available_memory_bytes']
            slots=budget['available_pids']
            fds=budget['available_fds']
            issues=[]
            if memory is not None and memory < held+cost+128*MiB:
                issues.append('insufficient advisory memory headroom')
            if budget['free_disk_bytes'] < 32*MiB:
                issues.append('insufficient profile storage')
            if slots is not None and slots < 8:
                issues.append('insufficient PID headroom')
            if fds is not None and fds < 16:
                issues.append('insufficient file descriptors')
            if not issues:
                self._entries[box_id]=cost
            return issues,dict(**budget,estimated_memory_bytes=cost)

    def release(self, box_id):
        with self._lock:
            self._entries.pop(box_id,None)
