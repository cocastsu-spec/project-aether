from pathlib import Path
import hashlib
h=lambda s:hashlib.sha256(s.encode()).hexdigest()
n=Path('original.py').read_text()
b=Path('original_bench.py').read_text()
assert h(n)=='5587194f21bd41106d1e2939ed811d9e2650163db8db93bf44896d87a6f9b303'
assert h(b)=='8f818c8154313dd8bcde98cd8456f3e337651a63e600fa8dcd67c0b367913c34'
n=n.replace("  self.path.write_bytes(", "  spans['write_start']=now()\n  spans['write_cpu_start']=time.process_time_ns()\n  self.path.write_bytes(").replace("  self.rev+=1;", "  spans['write_cpu_end']=time.process_time_ns()\n  spans['write_end']=now()\n  self.rev+=1;")
n=n.replace("  self.win.render(frame)", "  spans['raster_start']=now()\n  spans['raster_cpu_start']=time.process_time_ns()\n  self.win.render(frame)").replace("  self.seq+=1","  spans['raster_cpu_end']=time.process_time_ns()\n  spans['raster_end']=now()\n  self.seq+=1")
n=n.replace("home=View(0,0)","spans={}\nhome=View(0,0)").replace(" out(act(json.loads(raw)))"," spans={'accepted':now()}\n receipt=act(json.loads(raw))\n out({**receipt,'spans':spans})")
Path('instrumented.py').write_text(n)
b=b[:b.index("cal,oracle=trial")]
b=b.replace("N=int(sys.argv[2]) if len(sys.argv)>2 else 100", """N=100
assert len(sys.argv)==2
CHUNK=16384
def fullverify(frame,blocks):
 return all(frame[j*CHUNK:(j+1)*CHUNK]==part for j,part in enumerate(blocks)) and len(blocks)*CHUNK==len(frame)
base_oracle=json.loads((here/'original_hashes.json').read_text())
# Dictionary is strictly a verification oracle, never used to generate application pixels.
def index(frame,tiles):
 blocks=[]
 for j in range(0,rawsize,CHUNK):
  data=frame[j:j+CHUNK]
  if data not in tiles: tiles[data]=len(tiles)
  blocks.append(tiles[data])
 return blocks""")
b=b.replace("def trial(tag,oracle):","def trial(tag,oracle,mode):").replace(" rows=[];memory=[];ref={};negative=[]"," rows=[];memory=[];ref={};negative=[];tiles={}")
b=b.replace("   return key==sha(frame)", "   return fullverify(frame,key) if mode=='B' else key==sha(frame)")
b=b.replace("str(here/'notes.py')","str(here/'instrumented.py')")
b=b.replace("if not calibrate:assert h==oracle['home']", "assert h==base_oracle['home']")
b=b.replace("    return r,tx,sent,rx","    spans=r.pop('spans')\n    if not r.get('error'):r['spans']=spans\n    return r,tx,sent,rx")
b=b.replace("     assert r['frame']==[i,gens[i],seq[i]];ref[k]=sha(frame)", """     assert r['frame']==[i,gens[i],seq[i]] and sha(frame)==base_oracle[k]
     ref[k]=index(frame,tiles)""")
b=b.replace("    verified=now()", """    pixels_ok=now()
    data_sha=None
    if op=='save':
     data=doc(i).read_bytes()
     assert data==(notes[i]+'\\n').encode()
     data_sha=sha(data)
    verified=now()""")
b=b.replace("row=dict(name=k", "row=dict(verified_sha=data_sha,pixels_ok=pixels_ok,name=k")
b=b.replace("    if i in (1,2,3,N):take('after-%03d'%i)", "    if i in (1,44,100) and tag in ('A1','B1'):take('after-%03d'%i)")
b=b.replace(";take('drag-%03d'%i)", "")
b=b.replace("  if calibrate:(out/'oracle.json').write_text(json.dumps(ref,indent=2))", """  if calibrate:
   assert set(ref)==set(base_oracle)
   # Store the reference dictionary without needing raw reference sheets per view.
   import zlib
   with (out/'tiles.z').open('wb') as fp:
    z=zlib.compressobj(3)
    for block in tiles:fp.write(z.compress(block))
    fp.write(z.flush())
   (out/'refs.json').write_text(json.dumps(ref))
   print('calibration blocks',len(tiles),'bytes',len(tiles)*CHUNK,flush=True)""")
b=b.replace("  report=dict(app_cpu", "  report=dict(mode=mode,load_ms=load_ms,app_cpu")
b+="""
import zlib
load_ms=0
if len(sys.orig_argv)<2:raise RuntimeError()
if os.getenv('AETHER_TRIAL') is None:
 import shutil
 trial('reference',None,'ref')
 for tag in ('A1','B1','B2','A2','A3','B3'):
  sub=dict(os.environ,AETHER_TRIAL=tag,AETHER_ROOT=str(out.resolve()))
  subprocess.run(['/usr/bin/python3','-IB',str(here/'bench.py'),str(out/tag)],env=sub,check=True,timeout=35)
else:
 tag=os.environ['AETHER_TRIAL']
 base=Path(os.environ['AETHER_ROOT'])
 before=now()
 if tag[0]=='A':ora=base_oracle
 else:
  # Stream decompression; avoid concurrently materializing two complete dictionaries.
  ids=json.loads((base/'refs.json').read_text());ids.pop('home')
  count=max(max(v) for v in ids.values())+1
  assert count<10000
  z=zlib.decompressobj();buf=(base/'tiles.z').read_bytes();db=[]
  while not z.eof:
   part=z.decompress(buf,CHUNK);buf=z.unconsumed_tail
   if not part:break
   assert len(part)==CHUNK
   db.append(part)
  assert len(db)==count and z.eof and not z.unused_data
  ora={k:tuple(db[q] for q in v) for k,v in ids.items()}
  del ids,db,buf,z
  # Negative control checks all slices, not just text/ROI.
  item=ora['1:1:1:open'];fake=bytearray(b''.join(item)); assert fullverify(fake,item)
  for pos in (0,CHUNK-1,rawsize//2,rawsize-1):
   fake[pos]^=1;assert not fullverify(fake,item);fake[pos]^=1
  del fake
 load_ms=(now()-before)/1e6
 data,_=trial(tag,ora,tag[0])
 print(tag, data['app_ready_ms'],len(data['rows']),max(m['Rss'] for m in data['memory']),flush=True)
"""
Path('bench.py').write_text(b)
