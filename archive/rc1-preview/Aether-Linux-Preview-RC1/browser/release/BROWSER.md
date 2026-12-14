# Aether / offline Firefox feasibility gate

**PASS for a narrow, stand-alone test:** two independent Firefox ESR processes rendered synthetic local HTML, ran JavaScript and returned distinct screenshots without a display server or a listening automation port. This experiment is **not** integrated into the Aether Fleet or UI, does not accept external URLs, and does not establish interactive browser automation, persistent identity, video, a general desktop, OS-level pointer independence or security against hostile workloads.

## Reproduce

On an authorized Debian Linux host as a **non-root** user, use a trusted, currently maintained Firefox ESR installation, util-linux (unshare), bubblewrap, Python 3 and Pillow. This script installs nothing. It needs kernel permission for the user and network namespaces, private mounts and child processes. No desktop session, shell service or remote WebDriver endpoint is required. Keep Firefox’s sandbox enabled. Use new output paths for every invocation.

    /usr/bin/python3 -I browser_gate.py --out ./new-browser-evidence

The default executable is /usr/lib/firefox-esr/firefox-esr. If testing a separately verified, extracted Debian package, pass `--firefox-dir /your/private/extract/usr/lib/firefox-esr` before `--out`. Do not point it at an untrusted browser tree. The binary is not included. Debian updates old versions; the exact previous package may no longer be on mirrors. The binary and script hashes are in [the report](evidence/report.json). A missing dependency, denied namespace, bad capture, timeout or insufficient overlap is not a pass. The executable returns 0 for a recorded pass, otherwise nonzero. Missing required modules and invalid output paths can fail before the report is written.

## What happened in this run

- At a two-worker barrier, each job launches its own unprivileged Firefox ESR using [Mozilla's headless screenshot CLI](https://hacks.mozilla.org/2017/12/using-headless-mode-in-firefox/) and an explicitly selected new profile. It uses its own offline network namespace, private PID, IPC, UTS and mount environment via unshare and bubblewrap, read-only system and browser files, temporary home, no inherited user profile or ambient display. The UI is not hidden behind a real desktop. Neither disabling the browser sandbox nor turning on a remote debugging server is part of this invocation. This is a fixed, trusted fixture test; the runner is not designed to execute user-provided pages.
- The generated page changes its original “Script pending” heading, draws its own chart and paints a barcode using JavaScript. The 160-bit barcode encodes a fresh per-box 64-bit nonce plus two 48-bit wall-clock millisecond timestamps from inside that page. The checker reads real pixels, requires the correct challenge and dimensions, rejects a mismatched nonce, and checks in-page time against process lifetime. Compare the [A capture](evidence/A.png) and [B capture](evidence/B.png) and the report's hashes.
- Both workers exited with code 0. The observed process intervals overlap by 1626 ms; in-page intervals overlap by 400 ms. Each page deliberately runs about 420 ms of bounded synthetic arithmetic before painting to make overlap observable. These are **not** performance measurements or a guarantee of two cores executing the same instruction at the same instant. They establish overlapping execution windows, not click/typing concurrency. A heavily loaded compatible host may show too little overlap to pass. Profiles are ephemeral and removed before reporting success.
- The earlier WebKitGTK MiniBrowser test required a display. This Firefox result changes only the headless, offline rendering gate, not the X11/Wayland prerequisite or desktop gate.

## Dependency provenance

The experiment used [Debian's trixie Firefox ESR](https://packages.debian.org/trixie/amd64/firefox-esr), unpacked with dpkg-deb in temporary project space, not installed. The [Debian archive](https://deb.debian.org/debian/dists/trixie/) InRelease signature was verified with sqv using the distribution keyring. SHA-256 of main/binary-amd64/Packages.xz matched the signed release; the package hash matched its record in that index. See [the provenance record](provenance.json). Versions are experiment provenance only, not a recommendation to pin older browser builds.

## Next verification gate

Implement a bounded Fleet browser driver with fixed local navigation, lifecycle/ownership, receipts, evidence paths and fail-closed host checks. Then have a different reviewer independently verify browser-level input, state separation, survivor after peer termination, and repeatable resource use. Until then, classify websites, interaction and Fleet integration as NOT RUN.
