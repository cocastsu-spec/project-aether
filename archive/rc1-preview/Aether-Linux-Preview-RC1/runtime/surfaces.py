"""Surface drivers. A driver must not attach to an ambient desktop."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import selectors
import shutil
import socket
import struct
import subprocess as sp


class SurfaceUnavailable(RuntimeError):
    """This host cannot support a requested graphical mode."""


class Offscreen:
    """One native Qt application process owns its own offscreen surface."""
    name = 'qt-offscreen'
    capabilities = {
        'surface': 'application',
        'input': 'Qt events in worker process',
        'desktop': False,
        'host_input': False,
        'external_windows': False,
    }

    def start(self, env, path, width, height, spawn):
        env['QT_QPA_PLATFORM'] = 'offscreen'
        env['QT_AUTO_SCREEN_SCALE_FACTOR'] = '0'
        env['QT_SCALE_FACTOR'] = '1'
        return None  # No display daemon. Application readiness is a separate handshake.


class Xvfb:
    """Dedicated X11 server, local transports, MIT-MAGIC-COOKIE-1 only."""
    name = 'xvfb'
    capabilities = {
        'surface': 'virtual X11 display',
        'input': 'per-display X11',
        'desktop': False,  # No WM is provisioned by this driver.
        'host_input': False,
        'external_windows': True,
    }

    def __init__(self, executable=None, timeout=5):
        self.executable = executable
        self.timeout = timeout

    def start(self, env, path, width, height, spawn):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM):
                pass
        except OSError as exc:
            raise SurfaceUnavailable(f'Cannot create a local X11 socket: {exc}') from exc
        exe = self.executable or shutil.which('Xvfb', path=env['PATH'])
        if not exe:
            raise SurfaceUnavailable('Xvfb executable absent; install xserver-common and xvfb')
        probe = shutil.which('xdpyinfo', path=env['PATH'])
        if not probe:
            raise SurfaceUnavailable('Missing xdpyinfo; install x11-utils')
        # Wildcard family with a unique cookie: X chooses the display atomically.
        fields = (b'', b'', b'MIT-MAGIC-COOKIE-1', secrets.token_bytes(16))
        authority = path / 'run' / 'Xauthority'
        with authority.open('xb') as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(b'\xff\xff' + b''.join(struct.pack('!H', len(v)) + v for v in fields))
        env['XAUTHORITY'] = str(authority)
        reader, writer = os.pipe()
        try:
            try:
                server = spawn([str(Path(exe).resolve()), '-nolisten', 'tcp', '-noreset',
                                '-auth', str(authority), '-displayfd', str(writer),
                                '-screen', '0', f'{width}x{height}x24'],
                               pass_fds=(writer,))
            finally:
                os.close(writer)
            with selectors.DefaultSelector() as wait:
                wait.register(reader, selectors.EVENT_READ)
                if not wait.select(self.timeout):
                    raise SurfaceUnavailable('X11 readiness timeout')
                number = os.read(reader, 32).strip()
            if not number.isdigit() or server.poll() is not None:
                raise SurfaceUnavailable('X11 failed to allocate its own display; see server log')
            env['DISPLAY'] = ':' + number.decode('ascii')
            result = sp.run([probe], env=env, cwd=env['HOME'], stdin=sp.DEVNULL,
                            capture_output=True, timeout=self.timeout)
            if result.returncode or b'XTEST' not in result.stdout:
                raise SurfaceUnavailable('X11 authenticated connection or XTEST unavailable')
            return server
        finally:
            os.close(reader)
