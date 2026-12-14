from pathlib import Path
s=Path('views.py').read_text()
s=s.replace("and k in (0,1,3)","and k==0").replace('def frame(v):','scratch=None\ndef frame(v):\n global scratch').replace(' im=w.grab().toImage()', ''' if scratch is None:scratch=QImage(1024,640,QImage.Format_RGB32)
 w.render(scratch)
 im=scratch''')
s=s.replace('  for i in sorted({0,1,n}):', '''  parity=[]
  for i in sorted({0,1,n,*range(10,n,10)}):
   v=views[i]
   im=frame(v)
   stock=v[0].grab().toImage().convertToFormat(QImage.Format_RGB32)
   a=sha(im.constBits().asstring(im.sizeInBytes()))
   b=sha(stock.constBits().asstring(stock.sizeInBytes()))
   assert a==b
   parity.append(dict(box=i,full_rgb32_sha256=a,qt_grab_sha256=b))
  meta['parity_after_measurement']=parity
  for i in sorted({0,1,n}):''')
Path('pooled.py').write_text(s)
