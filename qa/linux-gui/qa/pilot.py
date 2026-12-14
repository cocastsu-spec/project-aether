"""Drive the same visible window via runpy, without calling application internals."""
from pathlib import Path
import sys,runpy,os,json,traceback
sys.path.insert(0,str(Path(__file__).resolve().parent))
from ui_kit import *
from PyQt5.QtCore import QSize
from PyQt5.QtGui import QImage
def one(seq):
    (obj,)=seq;return obj
class Operator(Pilot):
    def label(self,key):
        return self.named(key,QLabel).text()
    def btn(self,key):
        return self.named(key,QPushButton)
    def hit(self,key):
        self.press(self.btn(key))
    def enable(self,key):
        self.wait(lambda:self.btn(key).isEnabled(),'expected enabled '+key,12)
    def disabled(self,*keys):
        for key in keys:check(not self.named(key).isEnabled(),'unexpectedly enabled '+key)
    def ui_select(self,ls,row):
        r=ls.visualItemRect(ls.item(row))
        check(r.intersects(ls.viewport().rect()),'row is scrolled out of view')
        self.press(ls.viewport(),r.intersected(ls.viewport().rect()).center())
        check(ls.currentRow()==row,'failed row selection')
    def listen(self,kind=None):
        rows=[json.loads(v) for v in (self.session/'events.jsonl').read_bytes().splitlines() if v.endswith(b'}')]
        return rows if kind is None else [e for e in rows if e['action']==kind]
    def act(self,kind,trigger,box=None):
        n=len(self.listen(kind));before=now()
        trigger()
        self.wait(lambda:len(self.listen(kind))>n,'receipt '+kind,12)
        row=self.listen(kind)[-1]
        if box:check(row.get('box_id')==box,'misrouted '+kind)
        if 'receipt' in row:
            r=row['receipt']
            check(r['state']=='OBSERVED' and r['accepted_ns']>=before,'receipt '+str(r))
        self.note('observed',name=kind,id=row.get('box_id'),from_ns=before)
        return row
    def start(self):
        self.session=one((Path(os.environ['XDG_STATE_HOME'])/'aether').glob('run-*'))
        self.boxes=self.named('boxes',QListWidget)
        self.profile=self.named('profile',QComboBox)
        self.screen=self.named('screen')
        self.evidence=self.named('evidence',QListWidget)
        self.ids=[];self.notes={};self.tasks={}
        self.frame('01-onboarding')
        check(self.profile.currentIndex()==0 and self.boxes.count()==0,'unexpected default or profiles')
        self.disabled('launch','text','save','append','screenshot','record','stop','destroy')
    def desktop(self):
        self.enter(self.named('task',QLineEdit),'Desktop Test')
        row=self.act('desktop',lambda:self.hit('create'))
        QTest.qWait(320)
        self.frame('02-host-blocked')
        check(self.profile.currentIndex()==0 and self.boxes.count()==0,'unexpected fallback')
        check('BLOCKED' in self.label('status') and 'EPERM' in self.label('status') and 'EPERM' in self.label('permissions'),'missing in-window denial')
        self.disabled('launch','text','save','append','screenshot','record','stop','destroy')
        check(not list((self.session/'.fleet').iterdir()),'phantom profile')
        check(not list(self.session.rglob('*.png')) and not list(self.session.rglob('*.mp4')),'phantom media')
        self.note('blocked',provider=row['provider'],desktop=False)
    def opt_in(self):
        # Actual keyboard traversal of the visible combo, not setCurrentIndex.
        QTest.keyClick(self.profile,Qt.Key_Down)
        check(self.profile.currentIndex()==1 and 'không phải desktop' in self.label('permissions'),'unclear profile')
        self.hit('create')
        check(self.boxes.count()==0 and 'Nhập tên' in self.label('status'),'blank task accepted')
        self.frame('02-explicit-qt')
    def create(self,tag):
        task='Review '+tag+' '+os.urandom(2).hex()
        self.enter(self.named('task',QLineEdit),task)
        row=self.act('create',lambda:self.hit('create'))
        uid=row['box_id'];self.ids.append(uid);self.tasks[uid]=task
        check(row['task']==task and self.boxes.count()==len(self.ids),'wrong created item')
        self.frame(tag+'-03-created')
        self.disabled('text','save','append','screenshot','record','destroy')
        self.enable('launch')
        self.act('start',lambda:self.hit('launch'),uid)
        self.enable('screenshot')
        check(uid in self.label('identity') and task in self.label('title') and 'Đang chạy' in self.label('health'),'wrong selection')
        self.frame(tag+'-04-live')
        return uid
    def canvas(self,x,y):
        screen=self.screen
        size=QSize(1024,640).scaled(screen.width()-24,screen.height()-24,Qt.KeepAspectRatio)
        return QPoint((screen.width()-size.width())//2+round(x*size.width()/1024),
                      (screen.height()-size.height())//2+round(y*size.height()/640))
    def select(self,uid):
        row=one(i for i in range(self.boxes.count()) if uid[:6] in self.boxes.item(i).text())
        different=uid not in self.label('identity')
        self.ui_select(self.boxes,row)
        if different:self.disabled('screenshot','text')
        self.enable('screenshot')
        check(uid in self.label('identity') and self.tasks[uid] in self.label('title'),'selection mismatch')
    def shot(self,uid):
        row=self.act('shot',lambda:self.hit('screenshot'),uid)
        self.enable('screenshot')
        check(row['artifact']['box_id']==uid,'wrong shot ID')
        p=self.session/'evidence'/uid/row['artifact']['file']
        check(p.is_file() and sha(p.read_bytes())==row['artifact']['sha256'],'shot hash')
        n=len(self.listen('shot'))
        check(self.screen.grab().save(str(self.out/('canvas-'+str(n)+'.png'))),'could not capture rendered canvas')
        self.note('canvas',box=uid,file=p.name,proof='canvas-'+str(n)+'.png')
    def write_note(self,tag,uid):
        note='draft-'+tag.lower()+'-'+os.urandom(5).hex()
        self.enter(self.named('text',QLineEdit),note)
        self.act('append',lambda:self.hit('append'),uid)
        self.enable('screenshot')
        path=self.session/'.fleet'/uid/'home'/'work-note.txt'
        check(not path.exists(),'implicit save')
        self.frame(tag+'-07-unsaved')
        row=self.act('save',lambda:self.hit('save'),uid)
        self.enable('screenshot')
        check(path.read_bytes()==(note+'\n').encode() and row['saved_sha256']==sha(path.read_bytes()),'persisted bytes')
        (self.out/(uid+'.txt')).write_bytes(path.read_bytes())
        self.notes[uid]=note
        self.note('bytes',box=uid,sha=sha(path.read_bytes()),note=note)
        self.frame(tag+'-08-saved')
    def close_box(self,tag,uid):
        self.act('exit',lambda:self.hit('quitApp'),uid)
        self.wait(lambda:'đã thoát' in self.label('health'),'worker exit not visible')
        self.enable('stop')
        self.frame(tag+'-13-exited')
        check('Còn giữ' in self.label('health') and 'MiB' not in self.label('metrics'),'bad app/profile distinction')
        self.disabled('save','record','screenshot','quitApp','launch','destroy')
        self.act('stop',lambda:self.hit('stop'),uid)
        self.enable('destroy')
        check('Đã dừng' in self.label('health'),'stopped not visible')
        self.frame(tag+'-14-stopped')
        self.confirm(lambda:self.hit('destroy'),tag+'-15-cancel',False)
        profile=self.session/'.fleet'/uid
        check(profile.is_dir(),'cancel deleted profile')
        self.act('destroy',lambda:self.confirm(lambda:self.hit('destroy'),tag+'-16-confirm',True),uid)
        self.wait(lambda:uid[:6] not in ''.join(self.boxes.item(i).text() for i in range(self.boxes.count())),'destroy not reflected')
        check(not profile.exists(),'profile remains')
        self.frame(tag+'-17-removed')
    def media(self,uid,video=True):
        ext='MP4' if video else 'PNG'
        i=next(i for i in range(self.evidence.count()) if self.evidence.item(i).text().startswith(ext) and uid[:8] in self.evidence.item(i).text())
        self.ui_select(self.evidence,i)
        expected=next(path for path in sorted((self.session/'evidence'/uid).glob('*.'+ext.lower()),reverse=True))
        self.hit('export')
        exported=self.session/'exports'/(uid[:8]+'-'+expected.name)
        check(exported.read_bytes()==expected.read_bytes(),'export mismatch')
        self.note('exported',file=expected.name,id=uid)
        def handle(dlg):
            check(dlg.objectName()=='review','unexpected dialog')
            check(uid in self.named('identity',QLabel,dlg).text(),'review wrong box')
            surface=self.named('playback',QLabel,dlg)
            message=self.named('playbackStatus',QLabel,dlg)
            if video:
                self.wait(lambda:'Đang phát' in message.text(),'video not playing')
                self.frame('11-playing',dlg)
                self.wait(lambda:'Đã phát' in message.text(),'incomplete playback',15)
                check(str(json.loads(Path(str(expected)+'.json').read_bytes())['frames'])+' khung' in message.text(),'decoding count')
                self.frame('12-played',dlg)
            else:
                self.frame('10-still',dlg)
                check(surface.pixmap() and not surface.pixmap().isNull(),'blank review')
            self.press(self.named('closeReview',QPushButton,dlg))
        self.modal(lambda:self.hit('viewMedia'),handle)
    def single(self):
        self.opt_in()
        uid=self.create('A')
        original=self.screen.width()
        self.hit('zoom');QTest.qWait(120)
        check(self.screen.width()>original,'no zoom')
        self.frame('05-zoom')
        self.hit('zoom');QTest.qWait(150)
        self.enable('screenshot');self.shot(uid)
        self.act('record',lambda:self.hit('record'),uid)
        self.wait(lambda:'Dừng quay'==self.btn('record').text(),'recording indicator')
        self.enable('screenshot')
        self.frame('06-recording')
        QTest.qWait(300)
        self.enable('screenshot')
        self.act('pointer',lambda:self.press(self.screen,self.canvas(300,313)),uid)
        self.enable('screenshot')
        self.write_note('A',uid)
        self.shot(uid)
        QTest.qWait(240)
        self.enable('screenshot')
        self.act('swipe',lambda:self.drag(self.screen,self.canvas(56,467),self.canvas(760,467)),uid)
        self.enable('screenshot')
        self.shot(uid)
        self.wait(lambda:'%' in self.label('metrics') and 'MiB' in self.label('metrics'),'no live resource samples')
        self.frame('09-progress')
        self.act('finish',lambda:self.hit('record'),uid)
        self.wait(lambda:self.evidence.count()==4 and 'Quay video'==self.btn('record').text(),'incomplete library')
        self.frame('09-library')
        self.media(uid,False);self.media(uid,True)
        self.close_box('A',uid)
        check(self.evidence.count()==4,'gallery vanished')
    def triad(self):
        self.opt_in()
        tags='ABC'
        for tag in tags:self.create(tag)
        self.frame('T1-three-live')
        for tag,uid in zip(tags,self.ids):
            self.select(uid)
            self.shot(uid)
            self.act('record',lambda:self.hit('record'),uid)
            self.wait(lambda:'Dừng quay'==self.btn('record').text(),'record toggle')
            self.enable('screenshot')
            QTest.qWait(260)
            self.enable('screenshot')
            self.act('pointer',lambda:self.press(self.screen,self.canvas(302,313)),uid)
            self.enable('screenshot')
            self.write_note(tag,uid);self.shot(uid)
        self.frame('T2-three-recorders')
        # No private queue access. Select each box, press on the displayed
        # knob, release at a distinct target, then change selection immediately.
        for uid,x in zip(self.ids,[565,728,922]):
            self.select(uid)
            self.note('request_swipe',id=uid,target=x)
            self.drag(self.screen,self.canvas(56,467),self.canvas(x,467))
        self.wait(lambda:len(self.listen('swipe'))==3,'three gestures did not arrive')
        self.enable('screenshot')
        self.frame('T3-primary-after')
        for uid in self.ids:
            self.select(uid)
            self.shot(uid)
            QTest.qWait(170);self.enable('record')
            self.act('finish',lambda:self.hit('record'),uid)
            self.enable('screenshot')
        self.wait(lambda:self.evidence.count()==12,'missing media')
        self.frame('T4-library')
        self.select(self.ids[0]);self.close_box(tags[0],self.ids[0])
        for tag,uid in zip(tags[1:],self.ids[1:]):
            self.select(uid)
            suffix='-ok-'+os.urandom(3).hex()
            self.enter(self.named('text',QLineEdit),suffix)
            self.act('append',lambda:self.hit('append'),uid)
            self.enable('save')
            self.act('save',lambda:self.hit('save'),uid)
            self.enable('screenshot')
            path=self.session/'.fleet'/uid/'home'/'work-note.txt'
            check(path.read_bytes()==(self.notes[uid]+suffix+'\n').encode(),'peer incorrect after exit')
            (self.out/(uid+'-peer.txt')).write_bytes(path.read_bytes())
            self.note('survivor',id=uid,suffix=suffix,sha=sha(path.read_bytes()))
            self.frame(tag+'-surviving')
        for tag,uid in zip(tags[1:],self.ids[1:]):
            self.select(uid)
            self.close_box(tag,uid)
        check(self.evidence.count()==12,'gallery vanished')
    def execute(self,mode):
        self.start()
        getattr(self,mode)()
        put(self.out/'intent.json',dict(tasks=self.tasks,notes=self.notes,mode=mode,boxes=self.ids))
        self.note('result',test=mode,desktop=False,developer_mode=True,normal_onboarding=False)
def main(launcher,out,mode):
    setup(out);app=QApplication(['Aether'])
    result=[]
    def run():
        p=None;win=None
        try:
            win=one(w for w in app.topLevelWidgets() if w.isVisible() and w.objectName()=='aether')
            p=Operator(app,win,out)
            p.execute(mode);result.append(True)
        except Exception:
            (out/'failure.txt').write_text(traceback.format_exc())
            traceback.print_exc()
            if p:p.frame('failed')
        finally:
            if p:p.finish()
            if win:win.close()
            else:app.quit()
    QTimer.singleShot(150,run)
    sys.argv=[str(launcher),'--verify-ui']
    try:runpy.run_path(str(launcher),run_name='__main__')
    except SystemExit as x:
        check(x.code==0,'launcher exit '+str(x.code))
    check(result==[True],'journey did not finish')
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
