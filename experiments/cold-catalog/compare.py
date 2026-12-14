#!/usr/bin/env python3
"""Balanced three-way comparison: only the number of records per write changes."""
import hashlib, json, os, pathlib as pl, statistics as st, subprocess as sp, tempfile
from replay_overlay import emit, require, launch, SRC, EXPECTED_SHA256
ARM = [256,2048,8192]
def median(a): return st.median(a)
def main():
    os.nice(12)
    txt=SRC.read_text(encoding='utf8')
    require(txt.count('B=2048,')==1,'batch literal')
    emit({'design':'3 rotations, identical source except B, scratch on same filesystem', 'fs':sp.check_output(['stat','-fc','%T',str(SRC.parent)],text=True).strip(), 'sha256':hashlib.sha256(SRC.read_bytes()).hexdigest()})
    with tempfile.TemporaryDirectory(prefix="catalog-compare-",dir=SRC.parent) as tmp:
        root=pl.Path(tmp)
        runs={k:[] for k in ARM}
        for k in ARM:
            f=root/f'c{k}.c';f.write_text(txt.replace('B=2048,',f'B={k},'))
            sp.run(['gcc','-std=c11','-Wall','-Wextra','-Werror','-O2',str(f),'-o',str(root/f'c{k}')],check=True,timeout=60)
        for r in range(3):
            for k in ARM[r:]+ARM[:r]:
                with tempfile.TemporaryDirectory(dir=root) as d:
                    where=pl.Path(d); path=where/'cold.bin'; exe=root/f'c{k}'
                    result=launch(where,exe,'create')
                    with path.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
                    require(result[1]['batch_rows']==k and digest==EXPECTED_SHA256,'mismatch')
                    emit({'rotation':r+1,'row_count_per_batch':k,'result':result,'output_sha256':digest})
                    runs[k].append(result)
        for k in ARM:
            emit({'rows':k,'batch_buffer_bytes':32*k,'median_total_ns':median([x[1]['total_ns'] for x in runs[k]]),'median_encode_write_ns':median([x[1]['encode_write_ns'] for x in runs[k]]),'max_vmhwm_kib':max(x[2]['vmhwm_kib'] for x in runs[k])})
if __name__=='__main__': main()

