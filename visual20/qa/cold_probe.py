"""Untimed whole-frame check: verify transport crops against separate PNG and B2 reference."""
from pathlib import Path
import sys,json,base64,zlib
sys.path.insert(0,str(Path(__file__).resolve().parent))
from reference import *
def decode(v):
    x,y,w,h=v['rect']
    raw=zlib.decompress(base64.b64decode(v['data'],validate=True))
    must(sha(raw)==v['sha256'] and len(raw)==4*w*h,'bad transport')
    return Image.frombytes('RGBA',(w,h),raw)
def probe(out,w,r):
    preflight(out,w,r,visual=True)
    must(oracle.load(ref)==r['catalog'],'baseline disagreement')
    checks=[]
    for t in S:
        for k,(label,op,args,token) in enumerate(program(t)):
            if token is None:continue
            row=next(row for row in w[t].log if row['arguments'].get('op_id')==label+'-'+t)
            v=row['data']['visual'];x,y,width,height=v['rect'];raw=decode(v)
            photo=image(out/f'{t}-{label}.png')
            whole=photo.crop((x,y,x+width,y+height))
            prior=program(t)[k-1][0]
            crop=oracle.CROP[op]
            pre=image(out/f'{t}-{prior}.png').crop(crop).convert('RGB')
            post=photo.crop(crop).convert('RGB')
            diff=ImageChops.difference(pre,post)
            n=sum(1 for rgb in zip(*[band.tobytes() for band in diff.split()]) if any(rgb))
            expected=image(ref/f'{t}-{label}.png').crop(crop).convert('RGB')
            checks.append(dict(seat=t,tag=label,token=token,changed_rgb_pixels=n,
                bbox=diff.getbbox(),rgba_eq_whole=raw.tobytes()==whole.tobytes(),
                reference_pixels_equal=expected.tobytes()==post.tobytes()))
            must(checks[-1]['rgba_eq_whole'] and checks[-1]['reference_pixels_equal'],'render mismatch')
            must((label=='repeat')==(n==0),'incorrect visual delta')
    r['checks']=checks
if __name__=='__main__':
    ref=Path(sys.argv[2]).resolve()
    launch(Path(sys.argv[1]).resolve(),Path(sys.argv[3]).resolve(),NEW,probe)
