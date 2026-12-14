# Cloud probes • 2026-12-13 (UTC)

These observations apply to the execution environment exposed for this test, not necessarily its physical host. Each child was disposable and ran only diagnostic commands. Status here is **probe output**; no complete box, GUI, fleet, latency or security result follows from a shell succeeding. Numeric namespace IDs are ephemeral. Compare the child and parent of one run, not IDs from different invocations.

## Host inventory at 07:33:47–07:34:06

Observed: Debian 13 (trixie), Linux 6.18.64 x86_64, UID 1000, nproc 9, /proc/meminfo MemTotal 10206448 kB, MemAvailable 9519708 kB, no swap reported. Workspace overlay showed 60 GiB available. These are visibility measurements, not a resource entitlement or a box count. Python 3.12.16, Bubblewrap 0.12.0, util-linux unshare 2.41.5 and FFmpeg 7.1.6 present.

Inventory commands: uname -srmo; nproc; id -u; head -3 /etc/os-release; inspect MemTotal/MemAvailable/SwapTotal in /proc/meminfo and df -h for the workspace; stat listed device/controller paths; command -v for each tool; tool --version or -version. Selected output at 07:34:00 (missing files are a measured limitation):

```text
Linux 6.18.64 x86_64 GNU/Linux
9
stat: cannot statx '/sys/fs/cgroup': No such file or directory
stat: cannot statx '/dev/kvm': No such file or directory
stat: cannot statx '/dev/dri': No such file or directory
stat: cannot statx '/proc/pressure': No such file or directory
Xvfb not in PATH
weston not in PATH
sway not in PATH
cage not in PATH
xdpyinfo /usr/bin/xdpyinfo
xauth /usr/bin/xauth
chromium /usr/bin/chromium
google-chrome not in PATH
firefox not in PATH
ffmpeg /usr/bin/ffmpeg
rustc not in PATH
cargo not in PATH
bwrap /usr/bin/bwrap
unshare /usr/bin/unshare
runsc not in PATH
firecracker not in PATH
qemu-system-x86_64 not in PATH
```

Tools absent from PATH at this time may subsequently be staged under project-local directories. The existence of Chromium or FFmpeg says nothing yet about whether it launches under a particular profile.

## 1. Separate namespaces and a failed all-in-one operation

Use read-only test programs. Record each step’s own return code rather than the enclosing shell's last command.

```sh
unshare --user --map-root-user --mount --pid --ipc --net --fork -- /usr/bin/true
bwrap --unshare-all --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --proc /proc --dev /dev -- /usr/bin/true
```

```text
Sun Dec 13 07:34:15 UTC 2026
unshare_rc=0
bwrap: loopback: Failed to create NETLINK_ROUTE socket: Operation not permitted
bwrap_rc=1
```

The specific Bubblewrap invocation failed while configuring loopback. Repeating it unchanged would not test a different hypothesis. Ask whether namespace separation itself works even without configuring loopback.

```sh
printf 'outer PID= %s UID= %s\n' "$$" "$(id -u)"
for n in user mnt pid ipc net uts; do printf '%s ' "$n"; readlink /proc/self/ns/$n; done
unshare --user --map-root-user --mount --pid --ipc --net --uts --fork --mount-proc -- /bin/sh -c 'printf "inner PID= %s UID= %s\n" "$$" "$(id -u)"; for n in user mnt pid ipc net uts; do printf "%s " "$n"; readlink /proc/self/ns/$n; done; cat /proc/net/dev'
```

```text
Sun Dec 13 07:34:27 UTC 2026
outer PID= 2 UID= 1000
user user:[4026532432]
mnt mnt:[4026532363]
pid pid:[4026532365]
ipc ipc:[4026532364]
net net:[4026532366]
uts uts:[4026532217]
inner PID= 1 UID= 0
user user:[4026532225]
mnt mnt:[4026532226]
pid pid:[4026532433]
ipc ipc:[4026532292]
net net:[4026532434]
uts uts:[4026532257]
Inter-|   Receive                                                |  Transmit
 face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed
    lo:       0       0    0    0    0     0          0         0        0       0    0    0    0     0       0          0
rc=0
```

All six namespace IDs differed from the parent. The mapped child UID 0 is namespace-local. The result alone does not hide files because a mount namespace starts with a copy of the parent’s mount view.

## 2. Private network first, then a minimized mount tree

Hypothesis: keep the network namespace private and leave loopback unconfigured. Let Bubblewrap restrict the filesystem, processes, IPC, environment and capabilities. This is an offline probe; it deliberately does not connect an interface, mount the host workspace, or bind a shared desktop. The outer network namespace is essential. Do **not** run the inner operation alone and describe it as offline.

```sh
printf 'outer net '; readlink /proc/self/ns/net
unshare --user --map-current-user --net -- \
  bwrap --unshare-pid --unshare-ipc --unshare-uts --clearenv --setenv PATH /usr/bin \
  --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin \
  --proc /proc --dev /dev --tmpfs /tmp --tmpfs /home --new-session --die-with-parent --cap-drop ALL -- \
  /usr/bin/sh -c 'printf "inner PID= %s UID= %s\n" "$$" "$(id -u)"; printf "inner net "; readlink /proc/self/ns/net; cat /proc/net/dev; if test ! -e /workspace; then echo workspace_hidden; else echo workspace_visible; exit 10; fi; ls -A /'
```

First run with map-root-user (namespace-local mapped root):

```text
Sun Dec 13 07:34:59 UTC 2026
outer net net:[4026532296]
inner PID= 2 UID= 0
inner net net:[4026532224]
Inter-|   Receive                                                |  Transmit
 face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed
    lo:       0       0    0    0    0     0          0         0        0       0    0    0    0     0       0          0
workspace_hidden
bin
dev
home
lib
lib64
proc
tmp
usr
rc=0
```

Repeat with map-current-user (command above; prefer this for the next test):

```text
Sun Dec 13 07:35:08 UTC 2026
outer net net:[4026532296]
inner PID= 2 UID= 1000
inner net net:[4026532256]
Inter-|   Receive                                                |  Transmit
 face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed
    lo:       0       0    0    0    0     0          0         0        0       0    0    0    0     0       0          0
workspace_hidden
bin
dev
home
lib
lib64
proc
tmp
usr
rc=0
```

The second child reported UID 1000, a network namespace different from its parent, only loopback in the interface listing, and no visible /workspace. This does **not** establish general data isolation, safe execution of arbitrary binaries, or a full network policy. Next: use a dedicated, immutable application payload and only per-box files, test a private GUI with a brokered channel, then compare two concurrent instances with sentinel data and prove cleanup. No arbitrary host shell, host input, remote site or real credential is needed.

