#!/usr/bin/env python3
"""Compile/run the C catalog in fresh, private Linux scratch folders. Offline."""
import hashlib, json, os, pathlib as pl, platform, struct, subprocess as sp, tempfile, zlib
SRC = pl.Path(__file__).resolve().with_name("catalog.c")
EXPECTED_SHA256 = "c6a01b74821964b044d35f63a3a1b8bf531eccf6047af4b7c9072acd035b1de5"
N, H, R = 1_000_000, 4096, 32

def emit(x):
    print(json.dumps(x, ensure_ascii=False, separators=(",",":")), flush=True)
def require(cond, text):
    if not cond: raise RuntimeError(text)

def independent_read(path):
    digest = hashlib.sha256()
    def read(f, n):
        data = f.read(n)
        require(len(data) == n, "short file")
        digest.update(data)
        return data
    with path.open("rb") as f:
        h = read(f, H)
        require(struct.unpack("<8sIIII", h[:24]) == (b"AETHCOLD", 1, R, N, zlib.crc32(h[:20])) and not any(h[24:]), "invalid header")
        for i in range(N):
            row = read(f, R)
            require(struct.unpack("<6IBBHI", row) == (i, 1+i%997, i+17, 1+i%13, 1+i%23, 2+i%41, 1,1,0,zlib.crc32(row[:28])), f"invalid row {i}")
        require(f.read(1) == b"", "trailing data")
    require(digest.hexdigest()==EXPECTED_SHA256, "wrong hash")
    return digest.hexdigest()

def launch(where, exe, op, error=None):
    p=sp.run([str(exe),op],cwd=where,capture_output=True,text=True,timeout=40)
    if error is not None:
        require(p.returncode==3 and error in p.stderr, str(p))
        return p.stderr.strip()
    require(p.returncode==0,str(p))
    rows=[json.loads(line) for line in p.stdout.splitlines()]
    require(len(rows)==3 and rows[1][op]==N and rows[-1]['phase']==op, str(rows))
    return rows

def negatives(path, exe):
    out={}
    with path.open('r+b',buffering=0) as f:
        for test,pos,error in [('damaged_header',0,'bad header'), ('damaged_last_record', H+R*N-7,'bad row')]:
            f.seek(pos);saved=f.read(1)
            f.seek(pos);f.write(bytes([saved[0]^0x80]));os.fsync(f.fileno())
            out[test]=launch(path.parent,exe,'verify',error)
            f.seek(pos);f.write(saved);os.fsync(f.fileno())
        f.truncate(H+R*N-1);os.fsync(f.fileno())
        out['truncation']=launch(path.parent,exe,'verify','file size')
    return out

def main():
    os.nice(12)
    emit({'kind':'C11 Linux catalog benchmark, no live worker or application', 'source_sha256':hashlib.sha256(SRC.read_bytes()).hexdigest(),'arch':platform.machine(),'test_fs':sp.check_output(['stat','-fc','%T',str(SRC.parent)],text=True).strip(),'gcc':sp.check_output(['gcc','-dumpfullversion'],text=True).strip(),'cgroup_mount_exists':pl.Path('/sys/fs/cgroup').is_dir(),'budget_decimal_B':100_000_000,'whole_cgroup_proven':False,'process_metrics_exclude':'runner, compiler, page cache, kernel, desktop, app and backing state'})
    with tempfile.TemporaryDirectory(prefix="aether-cold-",dir=SRC.parent) as tmp:
        root=pl.Path(tmp);exe=root/'catalog'
        sp.run(['gcc','-std=c11','-Wall','-Wextra','-Werror','-O2',str(SRC),'-o',str(exe)],check=True,timeout=60)
        for trial in range(1,4):
            with tempfile.TemporaryDirectory(dir=root) as d:
                where=pl.Path(d); path=where/'cold.bin'
                create=launch(where,exe,'create')
                verify=launch(where,exe,'verify')
                if trial==1: digest=independent_read(path)
                else:
                    with path.open("rb") as fh: digest=hashlib.file_digest(fh,"sha256").hexdigest()
                require(digest==EXPECTED_SHA256,"unexpected hash")
                emit({"trial":trial,"create":create,"verify":verify,"sha256":digest,"python_all_fields_checked":N if trial==1 else 0})
                if trial==1:
                    emit({'damage_tests_private_temporary_file':negatives(path,exe)})
    emit({"all_trials_complete":3,"all_damage_rejections":3,"temp_removed":not root.exists()})

if __name__=='__main__': main()

