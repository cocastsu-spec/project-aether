from pathlib import Path
path=Path('dual.py')
s=path.read_text()
s=s.replace("  self.win.deleteLater()\n  QApplication.sendPostedEvents(None,QEvent.DeferredDelete)","  assert not self.drag and not self.bar.isSliderDown()")
s=s.replace(" def progress(self,n):",""" def reset(self,g):
  # Reuse only pre-created widgets, not data or credentials.
  self.gen=g;self.key=secrets.token_hex(16);self.seq=0
  self.path=root/f'doc-{self.i}-{g}.txt'
  self.focus=None;self.pointer=(0,0);self.drag=False;self.rev=0
  self.title.setText('Workspace %03d  /  generation %d'%(self.i,g))
  self.edit.setText('');self.edit.setModified(False)
  self.bar.setValue(0);self.updates=0;self.value.setText('0%')
  self.state.setText('New note')
  assert not self.path.exists() and not self.edit.isUndoAvailable()
 def progress(self,n):""")
s=s.replace("  v=views[i]=View(i,gens[i])","  v=views[i]=pool[i];v.reset(gens[i])")
s=s.replace("if len(sys.argv)==5:", """def roi(pixels):
 h=sha256()
 for y,n in ((104,64),(204,70),(490,64)):h.update(memoryview(pixels)[y*4096:(y+n)*4096])
 return h.hexdigest()
if len(sys.argv)!=5:
 assert sys.stdin.readline().strip()=='pool'
pool={}
for i in (1,2):
 frame=imgs[i][1]
 pool[i]=View(i,0)
 pool[i].render()
if len(sys.argv)!=5:print('pooled',flush=True)
if len(sys.argv)==5:""")
s=s.replace('sha256(pixels).hexdigest()', 'roi(pixels)')
s=s.replace("if op=='entry':v.click", "if op=='entry':v.click")
path.write_text(s)

