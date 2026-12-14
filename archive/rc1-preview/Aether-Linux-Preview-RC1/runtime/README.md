# Aether runtime • local cooperative preview

**Tested:** Linux x86-64, Debian 13, unprivileged user namespaces, system Python 3.13, PyQt5/Qt 5.15, util-linux 2.41 and Bubblewrap 0.12. Python 3.11+ is required. Guest interpreter: /usr/bin/python3. Install distribution packages including python3-pyqt5, bubblewrap, util-linux, fontconfig and fonts-dejavu-core. FFmpeg is optional for recording. No service, global input hook or network listener is started by this runtime.

## Verify from the project root

```sh
/usr/bin/python3 -m runtime doctor
/usr/bin/python3 -m unittest discover -s runtime/tests -v
/usr/bin/python3 -m runtime smoke
```

The smoke command uses the **offline** profile. It starts two native Qt applications at once, performs two different edits, verifies their saved files, captures PNGs, records hashes and removes their temporary profiles. Overlapping *controller* intervals are not by themselves proof of overlapping application events; use the separate QA gate for that. A failed offline launch must remain a failure, not an excuse to switch profiles silently.

## Minimal controller (trusted, local code only)

```python
from pathlib import Path
from graphics import Computer
from runtime import Fleet

with Fleet(Path.home()/".local/share/aether/profiles", isolation="offline") as fleet:
    box = fleet.create(owner="agent-a", task="Check note entry", width=800, height=500)
    try:
        box.start()
        with Computer(box) as app:
            x, y, w, h = app.describe()["rects"]["entry"]
            app.click(x+w//2, y+h//2)
            app.type_text("Alpha")
            app.press("Return")
            print((box.path/"home"/"work-note.txt").read_text())
            print(len(app.screen_png()), box.metrics())
    finally:
        box.destroy()  # Removes this profile AND its internal logs/evidence.
```

Use separate controller threads for concurrent boxes; keep each launching thread alive until its worker is closed. One worker per box is recommended. Stop recording before pausing or stopping. Keep a verified copy of evidence outside the profile before destroying it. For persistent data within one supervisor lifetime, stop instead of destroying. This API is **not** a network protocol and cannot authenticate users. Clients must not receive arbitrary access to Fleet, Box, application factories, file paths or process handles.

## Semantics and limitations

- A single Fleet owns its in-memory registry. Never point multiple writers at one root. A Box handle is local authority; owner strings are routing labels, not credentials. The synchronous start call provisions the profile. Its running state and startup_ms do **not** prove that an application is ready; check the Computer handshake, fresh frame and observable operation. Surface readiness is included in the smoke command's ready_ms.
- Attach with fleet.attach(box.id, owner, generation=box.generation) for a generation-bound handle. Start/restart issues a new generation. Transfer is permitted only when stopped; it revokes old box handles but **preserves the home and its contents**. Use only for an approved same-trust handoff. Do not use this as a transfer of private state across unrelated principals. The controller can access every profile.
- The offline launcher copies approved cooperative Python payloads into a fresh restricted environment for each launch. It requests private user, network, mount, PID, IPC and UTS namespaces, drops capabilities and maps the box's dedicated writable home at /home/aether. It read-only mounts /usr and /etc/fonts, and uses private /proc, /dev and /tmp. No ambient desktop or workspace is mounted. Never place sensitive files under the exposed system trees or profiles. Worker PID 2 is normal inside *different* PID namespaces. Host process handles refer to supervisors. Each launch is separate even within a box. Additional trusted_payloads are explicit setup-time Python files for cooperative tests; their bytes are captured during Fleet initialization, never selected by the guest.
- Offline requires user namespaces, a compatible unshare/bwrap, /etc/fonts and a merged /usr layout. It fails closed if launch fails; this is not assurance against hostile applications. Host kernel and physical resources are shared. No hard quotas, hostile-code support, private VM or general desktop/browser claim. The default Python Fleet constructor uses **trusted-process** for developer experiments only: it sets a private environment but **does not isolate files, processes or networking**. The product and the smoke example request offline explicitly. Never launch unfamiliar code, shell commands from an external request or real user sessions.
- A lifecycle lock covers one box, not all input. Pause/resume send group signals, not a verified full-guest checkpoint. Stop signals owned process groups, including paused ones, escalates after timeout, waits direct children and closes pipes. Use only non-daemonizing applications. A detached descendant or an exited leader in trusted-process mode is not a guaranteed complete process-tree cleanup. No guarantee of consistent partially written video on abrupt exit. The optional primary=True flag tracks essential processes; ordinary application lifecycle and crashes must also be checked by their controller. Unknown outcomes must not trigger replay of non-idempotent actions.
- Event JSONL and state JSON are diagnostics. They are not an authoritative crash-recovery database; no automatic reconciliation, restart of a vanished supervisor, snapshot/clone/restore, live migration, multiuser authentication or rate guarantees. The snapshot() method reports status, not a disk or RAM image. Do not use stored PIDs as control handles after restart.
- metrics() scans /proc for live members of owned sessions, counting the workers, not only wrapper processes. RSS may double-count shared pages; PSS can be unavailable. During churn, observations are approximate. CPU seconds are for currently live members, not historical lifetime billing. No GPU measurement. Admission is conservative and advisory, using visible available memory, filesystem space, descriptors and visible cgroup PID headroom. Estimates include initial frame buffers and a planning allowance per live box and may double-count memory already in use; the controller does not promise maximum stable concurrency, bounded CPU/RAM, encoder reservations or a full adaptive scheduler.
- Xvfb is an optional **unverified** trusted-process driver, not used by the offline product. It requests a private display with a random Xauthority cookie, no TCP, and validates xdpyinfo/XTEST. No window manager is bundled. On the current cloud, creation of local UNIX sockets returned EPERM. Both an authenticated Xorg dummy display and a Debian Xvfb 21.1.16 test package failed to obtain a local listener. Do not fall back to controlling an existing host display. The dedicated desktop acceptance gate remains blocked.

## Package boundary

Ship runtime/__init__.py, __main__.py, fleet.py, offline.py, resources.py, surfaces.py, tests/test_lifecycle.py, this README and the separate graphics package. Evidence can be regenerated with the commands above. Do not include local dependencies, temporary homes, caches or probe binaries.
