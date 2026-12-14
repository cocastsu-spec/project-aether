#!/usr/bin/env python3
"""Convenience launcher for a private Linux Aether checkpoint, with no network setup."""
from __future__ import annotations
import argparse
from hashlib import sha256
import os
from pathlib import Path, PurePosixPath
import platform
import shutil
import subprocess
import tempfile
import sys

ROOT = Path(__file__).resolve().parent
SYS = '/usr/bin/python3'
MANIFEST = ROOT / 'SHA256SUMS'


def validate():
    inventory = {}
    if not MANIFEST.is_file() or MANIFEST.is_symlink():
        raise ValueError('Missing regular SHA256SUMS')
    for row in MANIFEST.read_text(encoding='utf-8').splitlines():
        digest, rel = row.split('  ', 1)
        if (not rel or len(digest) != 64 or rel in inventory or '\\' in rel
                or any(part in ('', '.', '..') for part in rel.split('/'))
                or rel.startswith('/') or rel == 'SHA256SUMS'):
            raise ValueError('Unexpected manifest entry')
        f = ROOT / PurePosixPath(rel)
        if f.resolve() != f or not f.is_file() or sha256(f.read_bytes()).hexdigest() != digest:
            raise ValueError('Missing or changed file: ' + rel)
        inventory[rel] = digest
    if 'aether.py' not in inventory:
        raise ValueError('Launcher not in manifest')
    return inventory


def install(base):
    files = validate()
    if base.is_symlink() or base.exists():
        raise FileExistsError('Choose a new installation directory, not an existing one')
    base.mkdir(parents=True, mode=0o700, exist_ok=False)
    for rel, digest in files.items():
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        data = (ROOT / rel).read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError('Source changed during installation: '+rel)
        with path.open('xb') as f:
            f.write(data)
    shutil.copyfile(MANIFEST, base / MANIFEST.name)
    (base / 'aether.py').chmod(0o700)
    return subprocess.call([sys.executable, '-B', str(base / 'aether.py'), 'check'])


def run():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode', required=True)
    for cmd in ('check','doctor','smoke','ui','test'):
        sub.add_parser(cmd)
    for cmd in ('install','verify-ui','qa','record'):
        p = sub.add_parser(cmd)
        p.add_argument('output', type=Path)
        if cmd == 'qa':
            p.add_argument('--n', type=int, default=3)
            p.add_argument('--record', type=int, default=0)
    a = parser.parse_args()
    if a.mode == 'check':
        print('Integrity OK:',len(validate()),'files. This is a consistency check, not a signature.')
        return 0
    if a.mode == 'install':
        return install(a.output.expanduser().absolute())
    if platform.system() != 'Linux' or sys.version_info < (3,11):
        parser.error('Linux with Python 3.11+ is required for running this build.')
    if not Path(SYS).is_file():
        parser.error('Missing system /usr/bin/python3, see README.md.')
    common = dict(cwd=ROOT,env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
    if a.mode == 'doctor':
        args=[SYS,'-B','-m','runtime','doctor']
    elif a.mode == 'ui':
        args=[SYS,'-B','-m','ui']
    elif a.mode == 'smoke':
        args=[SYS,'-B','-m','runtime','smoke','--isolation','offline']
    elif a.mode == 'test':
        args=[sys.executable,'-B','-m','unittest','discover','-s','runtime/tests','-v']
    else:
        out = a.output.expanduser().absolute()
        if out.exists() or out.is_symlink():
            parser.error('Output must not already exist.')
        if a.mode == 'verify-ui':
            args=[SYS,'-B','-m','ui','--verify',str(out)]
        elif a.mode == 'qa':
            args=[sys.executable,'-B','qa/gui_gate.py','--mode','offline','--n',str(a.n),'--record',str(a.record),'--out',str(out)]
        else:
            args=[SYS,'-B','-m','graphics.verify',str(out),'--isolation','offline']
    if a.mode == 'verify-ui':
        with tempfile.TemporaryDirectory(prefix='aether-verify-') as private:
            common['env'].update(XDG_RUNTIME_DIR=private, XDG_CACHE_HOME=private, HOME=private)
            return subprocess.call(args, **common)
    return subprocess.call(args, **common)

if __name__ == '__main__':
    try:
        raise SystemExit(run())
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc))
