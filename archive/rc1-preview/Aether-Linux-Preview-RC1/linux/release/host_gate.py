#!/usr/bin/env python3
"""Unprivileged, no-network Linux display prerequisites. NOT a security certification."""
import os, sys, shutil, stat, json, socket, tempfile, pathlib, platform, errno
from ctypes.util import find_library
from datetime import datetime, timezone
from time import monotonic_ns
P=pathlib.Path
def main():
    root=P(sys.argv[1] if len(sys.argv)>1 else '.').resolve()
    result={'observed_utc': datetime.now(timezone.utc).isoformat(), 'kernel':platform.release(),
      'uid':os.geteuid(), 'arch':platform.machine(), 'host_devices_present':{f:P(f).exists() for f in ['/dev/uinput','/dev/dri','/dev/kvm']},
      'installed_bins':{b:bool(shutil.which(b)) for b in ['sway','wayland-info','wtype','grim','wf-recorder','Xorg','Xvfb','xauth','xkbcomp','ffmpeg','chromium']},
      'libraries':{lib:find_library(lib) for lib in ['wayland-server','wayland-client','xkbcommon','X11','Xtst','Xfixes']}}
    try:
        result['shm_available_bytes']=shutil.disk_usage('/dev/shm').free
    except OSError: result['shm_available_bytes']=None
    phase='make_private_runtime'
    t=monotonic_ns()
    try:
        with tempfile.TemporaryDirectory(prefix='wl-', dir=root) as runtime:
            info=os.stat(runtime)
            if stat.S_IMODE(info.st_mode)!=0o700 or info.st_uid!=os.geteuid():
                raise PermissionError(errno.EACCES,'private directory required')
            phase='socket(AF_UNIX, SOCK_STREAM)'
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                endpoint=str(P(runtime)/'probe')
                phase='bind(private pathname)'
                sock.bind(endpoint);sock.listen(1);sock.settimeout(2)
                phase='self_connect'
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as con:
                    con.settimeout(2);con.connect(endpoint)
                    peer,_=sock.accept()
                    with peer: 
                        peer.settimeout(2)
                        con.sendall(b'A'); assert peer.recv(1)==b'A'
                os.unlink(endpoint)
        result['unix_stream']={'status':'READY_FOR_FURTHER_TESTING'}
    except (OSError,AssertionError) as exc:
        no=getattr(exc,'errno',None)
        result['unix_stream']={'status':'BLOCKED','stage':phase,'errno':no,'symbol':errno.errorcode.get(no),'error':str(exc)}
    result['probe_ms']=round((monotonic_ns()-t)/1e6,3)
    print(json.dumps(result,indent=2))
    return 0 if result['unix_stream']['status'].startswith('READY') else 2
if __name__=='__main__': sys.exit(main())
