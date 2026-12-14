"""Independent PNG + silent H264 verifier for the bundled Qt note fixture only.

No Aether imports. Match rendered glyphs from supplied expectations in a separate
Qt process, then compare *every* decoded video frame to those trusted images,
including progress changes. Strict by design (same font + Qt stack).
"""
from pathlib import Path
from PyQt5.QtWidgets import QApplication,QLabel,QLineEdit
from PyQt5.QtGui import QFont,QImage
from PyQt5.QtCore import Qt
import json,sys,os,subprocess as sp,hashlib,tempfile
from fractions import Fraction
import numpy as np
from PIL import Image
def require(ok,why):
    if not ok:raise ValueError(why)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def read(p):return json.loads(p.read_bytes())
def roi(im,name):
    x,y,w,h,_,_=rects[name]
    s=im.shape[1]/800
    l,r=round(x*s),round(y*s)
    return im[r:r+round(h*s),l:l+round(w*s)]
rects={
 'id':(36,125,730,30,15,'#435d74'),
 'task':(36,72,730,49,29,'#17283d'),
 'entry':(36,218,540,55,17,'#17283d'),
 'progress':(36,302,730,32,16,'#17283d'),
 'status':(36,408,728,51,15,'#425e6c'),
 'slider':(36,340,728,50,13,None)}
def glyphs(image,name,txt,report):
    """Re-render expected Unicode text; asset hashes are NOT a pixel oracle."""
    actual=roi(image,name)
    h,w=actual.shape[:2]
    pts,color=rects[name][-2:]
    font=QFont('DejaVu Sans');font.setPixelSize(round(pts*image.shape[1]/800))
    obj=QLineEdit() if name=='entry' else QLabel()
    obj.resize(w,h)
    obj.setFont(font)
    if name=='entry':
        obj.setStyleSheet('background:white;color:'+color+';border:1px solid #b5c3d4;border-radius:6px;padding:5px;')
    else:
        obj.setTextFormat(Qt.PlainText)
        obj.setStyleSheet('background:#f4f6f9;color:'+color+';'+('font-weight:bold;' if name in ('progress','task') else ''))
    obj.setText(txt)
    im=obj.grab().toImage().convertToFormat(QImage.Format_RGB888)
    ptr=im.bits();ptr.setsize(im.byteCount())
    expected=np.frombuffer(ptr,dtype=np.uint8).reshape(h,-1)[:,:3*w].reshape(h,w,3)
    if name=='entry':
        # Caret can blink at the tail while the worker is focused. Verify
        # exact text only after Save/drag; border focus is a separate state.
        expected=expected[5:-5,5:-5];actual=actual[5:-5,5:-5]
    equal=bool(np.array_equal(expected,actual))
    err=int(np.count_nonzero(np.any(expected!=actual,axis=2)))
    peak=int(np.abs(actual.astype(int)-expected).max())
    report.append(dict(region=name,text=txt,mismatch_px=err,exact=equal,max_channel_error=peak))
    require(peak<=4,f'{name} glyph mismatch: {err} px, peak channel error {peak}')
def thumb(image):
    sub=roi(image,'slider')
    h,w=sub.shape[:2]
    band=sub[h//2-9:h//2-4]
    r,g,b=[band[:,:,i].astype(int) for i in range(3)]
    xs=np.where((r<75)&(g>66)&(g<150)&(b<120))[1]
    require(len(xs)>16,'slider knob is absent')
    return float(np.median(xs))
def stream(path,w,h):
    args=['ffmpeg','-nostdin','-v','error','-xerror','-threads','1','-i',str(path),'-threads','1','-f','rawvideo','-pix_fmt','rgb24','pipe:1']
    with sp.Popen(args,stdout=sp.PIPE) as p:
        n=h*w*3
        while True:
            b=p.stdout.read(n)
            if not b:break
            require(len(b)==n,'truncated video frame')
            yield np.frombuffer(b,dtype=np.uint8).reshape(h,w,3)
        require(p.wait(timeout=5)==0,'decode error')
def dist(a,b,region):
    u,v=roi(a,region),roi(b,region)
    if region=='entry':u,v=u[6:-6,6:-6],v[6:-6,6:-6]
    # Error at the union of foreground ink, avoiding blank-margin dilution.
    mask=(u[:,:,0]<195)|(v[:,:,0]<195)
    require(mask.sum()>50,'blank glyph region')
    return round(float(np.abs(u[mask].astype(np.float32)-v[mask]).mean()),3)
def verify(folder,task,box,note,generation=1,revision=1,expected_slider=None):
    require(box==folder.name,'evidence directory mismatch')
    rc1=(folder/'actions.jsonl').exists()
    if rc1:
        rows=[json.loads(v) for v in (folder/'actions.jsonl').read_text().splitlines()]
        shots=[folder/v['png'] for v in rows if 'png' in v]
        clip,=[folder/v['mp4'] for v in rows if 'mp4' in v]
        for row in rows:
            for ext in ('png','mp4'):
                if ext in row:
                    require(row['sha256']==sha((folder/row[ext]).read_bytes()),'RC1 hash')
                    require((row['box_id'],row['task'],row['generation'])==(box,task,generation),'RC1 metadata')
        meta=read(clip.with_suffix('.json'))
    else:
        shots=sorted(folder.glob('*.png'))
        clip,=folder.glob('*.mp4')
        for path in shots+[clip]:
            row=read(Path(str(path)+'.json'))
            require(row['sha256']==sha(path.read_bytes()) and row['file']==path.name,'sidecar mismatch')
            require((row['box_id'],row['task'],row['generation'],row['backend'])==(box,task,generation,'qt-offscreen'),'metadata mismatch')
        meta=row
    require(meta['sha256']==sha(clip.read_bytes()) and (meta['box_id'],meta['task'],int(meta['generation']))==(box,task,generation),'video metadata')
    require(len(shots)==3,'expected exactly empty, saved and moved captures')
    report=dict(backend='qt-offscreen',task=task,box_id=box,note=note,checks=[],stills=[],clip=clip.name,sha256=meta['sha256'])
    stills=[np.asarray(Image.open(s).convert('RGB')) for s in shots]
    h,w=stills[0].shape[:2]
    require((w,h)==((800,500) if rc1 else (1024,640)),'wrong dimensions')
    for i,im in enumerate(stills):
        require(im.shape==(h,w,3),'PNG shape')
        report['stills'].append(dict(file=shots[i].name,sha256=sha(shots[i].read_bytes()),thumb=thumb(im)))
        glyphs(im,'id',box,report['checks']);glyphs(im,'task',task,report['checks'])
        if i>0 and not (i==1 and rc1):glyphs(im,'entry',note,report['checks'])
        glyphs(im,'status',('Saved   ·   work-note.txt   ·   revision '+str(revision)) if i>0 else 'No notes saved yet',report['checks'])
        pct=expected_slider if i==2 else 0
        if pct is not None:glyphs(im,'progress',f'Progress   ·   {pct}%',report['checks'])
    require(dist(stills[0],stills[1],'entry')>30 and dist(stills[0],stills[1],'status')>30,'unchanged text or status')
    require(thumb(stills[2])-thumb(stills[1])>200,'no slider movement')
    probe=json.loads(sp.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type,codec_name,width,height,nb_frames,duration,avg_frame_rate','-of','json',str(clip)]))
    report['stream'],=probe['streams'];st=report['stream']
    require((st['codec_name'],st['codec_type'],st['width'],st['height'])==('h264','video',w,h),'unsupported streams or dimensions')
    require(int(st['nb_frames'])==meta['frames'] and Fraction(st['avg_frame_rate'])==meta['fps'],'frame count/fps mismatch')
    off=meta['sample_offsets_ns']
    require(len(off)==meta['frames'] and all(x<y for x,y in zip(off,off[1:])) and 0<=off[0]<off[-1]<=meta['elapsed_ns'],'bad sample timeline')
    report.update(sampling_elapsed_ns=meta['elapsed_ns'],skipped_frames=meta['skipped_frames'])
    frames=[]
    for i,f in enumerate(stream(clip,w,h)):
        row=dict(n=i,time_ns=off[i],rgb_sha256=sha(f.tobytes()),thumb=thumb(f))
        for name in ['id','task']:
            row[name]=dist(f,stills[0],name);require(row[name]<16,f'{name} wrong video frame {i}')
        for key in ('entry','status'):
            row[key]=[dist(f,s,key) for s in stills]
        row['state']='empty' if max(row[k][0] for k in ('entry','status'))<18 else ('saved' if max(min(row[k][1:]) for k in ('entry','status'))<18 else 'transition')
        frames.append(row)
    require(len(frames)==meta['frames'] and len(frames)>5,'decode mismatch')
    require(frames[0]['state']=='empty' and frames[-1]['state']=='saved','before/after video states missing')
    track=[x['thumb'] for x in frames]
    require(abs(track[0]-thumb(stills[0]))<3 and abs(track[-1]-thumb(stills[2]))<3 and all(x<=y+2 for x,y in zip(track,track[1:])),'wrong slider path')
    mid={x for x in track if track[0]+5<x<track[-1]-5}
    require(len(mid)>=1,'no intermediate movement')
    report.update(frames=frames,intermediate_positions=len(mid),gate='PASS_QT_MEDIA_ONLY',silent=True)
    return report
if __name__=='__main__':
    folder,task,note,target,out=sys.argv[1:]
    assert not os.environ.get('DISPLAY') and not os.environ.get('WAYLAND_DISPLAY')
    with tempfile.TemporaryDirectory(dir=Path(out).parent) as scratch:
        os.environ.update(QT_QPA_PLATFORM='offscreen',XDG_RUNTIME_DIR=scratch,HOME=scratch,XDG_CACHE_HOME=scratch)
        app=QApplication(['PixelOracle'])
        path=Path(folder)
        result=verify(path,task,path.name,Path(note).read_text().rstrip('\n'),expected_slider=int(target) if target!='-' else None)
        with open(out,'x') as dst:json.dump(result,dst,ensure_ascii=False,indent=2)
        print(result['gate'],result['stream'],result['intermediate_positions'])
