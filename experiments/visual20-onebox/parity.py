"""Shadow check only, no instrumentation in measured profiles."""
import os,sys,json,tempfile,hashlib,shutil,io,struct,zlib
from pathlib import Path
from PIL import Image
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from fastpng import FullRGB
assert not sys.flags.optimize
dest=here/'proof';dest.mkdir(exist_ok=False)
sha=lambda b:hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);src=root/'shadow'
    shutil.copytree(here/'tuned',src)
    p=src/'graphics/_qt_worker.py'
    ref='''                if len(result)<=950000:
                    return result'''
    repl='''                if len(result)<=950000:
                    b=QBuffer()
                    b.open(QIODevice.WriteOnly)
                    if not surface.save(b,"PNG"):
                        raise RuntimeError("Reference failed")
                    (Path.home()/'ref.png').write_bytes(bytes(b.data()))
                    return result'''
    assert p.read_text().count(ref)==1;p.write_text(p.read_text().replace(ref,repl))
    sys.path[:0]=[str(src),str(src/'rc3-broker')]
    from broker import Broker
    b=Broker(root/'fleet')
    _,c=b.pair()
    d,_=c.call('provision',op_id='start',task='Pixel parity')
    assert d.get('state')=='running'
    r=dict(box_id=d['box_id'],generation=1)
    n=root/'fleet'/d['box_id']/'home'
    checks=[];bad={}
    try:
        for i,s in enumerate((None,('click',dict(target='entry')),('type',dict(text='Lá-7Q')),('click',dict(target='button')),('drag',dict(duration_ms=120,value=87)),('click',dict(target='entry')),('type',dict(text='X'*100)),('click',dict(target='button')))):
            if s:
                a,_=c.call(s[0],**s[1],op_id='p'+str(i),**r)
                assert a['receipt']['state']=='OBSERVED'
                if i in [3,7]:assert (n/'work-note.txt').read_bytes()==('Lá-7Q'+('X'*100 if i==7 else '')+'\n').encode()
            if (n/'ref.png').exists():(n/'ref.png').unlink()
            a,data=c.call('capture',**r)
            assert sha(data)==a['sha256']
            other=(n/'ref.png').read_bytes()
            q=Image.open(io.BytesIO(other));z=Image.open(io.BytesIO(data))
            assert z.mode==q.mode=='RGB' and z.size==q.size==(1024,640) and z.info.get('dpi')==q.info.get('dpi') and not z.info.get('icc_profile') and not q.info.get('icc_profile')
            x=FullRGB(data).crop((0,0,1024,640))
            rgba=q.convert('RGBA').tobytes()
            assert rgba==z.convert('RGBA').tobytes()==x.convert('RGBA').tobytes()
            checks.append(dict(i=i,stock=len(other),tuned=len(data),stock_sha=sha(other),tuned_sha=sha(data),rgba_sha=sha(rgba),dpi=q.info.get('dpi')))
            (dest/f'{i}-q.png').write_bytes(other);(dest/f'{i}-t.png').write_bytes(data)
        def repack(raw):
            k=b'IDAT';d=zlib.compress(raw,1)
            return data[:54]+struct.pack('>I',len(d))+k+d+struct.pack('>I',zlib.crc32(k+d))+data[-12:]
        raw=FullRGB(data).block
        for k,v in {'short':data[:-1],'trailing':data+b'k','badcrc':data[:64]+bytes([data[64]^1])+data[65:], 'wrong_filter':repack(b'\x01'+raw[1:]),'overrun':repack(raw+b'x'),'underrun':repack(raw[:-1])}.items():
            try:FullRGB(v)
            except (ValueError,zlib.error):bad[k]=True
            else:raise AssertionError(k)
    finally:
        cleanup=b.close()
    assert not cleanup['profiles'] and not cleanup['ledger']['active_entries']
    (dest/'parity.json').write_text(json.dumps(dict(checks=checks,bad=bad,cleanup=cleanup),indent=2))
    print('parity',len(checks),len(bad),[x['tuned']/x['stock'] for x in checks])
