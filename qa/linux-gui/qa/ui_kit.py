"""A supervised Qt Test operator. Only interacts with the visible widgets of the app it starts."""
from pathlib import Path
import os,time,json,hashlib,traceback,sys
from PyQt5.QtCore import QPoint,QTimer,Qt,QEvent,QObject,QPointF
from PyQt5.QtGui import QInputMethodEvent,QMouseEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication,QMessageBox,QWidget,QLabel,QPushButton,QLineEdit,QDialog,QListWidget,QMainWindow,QComboBox
now=time.monotonic_ns
def check(test,msg):
    if not test:raise RuntimeError(msg)
def sha(v):return hashlib.sha256(v).hexdigest()
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
class Observer(QObject):
    def __init__(self):
        super().__init__();self.events=[]
    def eventFilter(self,obj,event):
        if not isinstance(obj,QWidget):return False
        n=event.type()
        names={QEvent.MouseButtonPress:'down',QEvent.MouseButtonRelease:'up',QEvent.KeyPress:'key',QEvent.InputMethod:'input',QEvent.FocusIn:'focusIn',QEvent.FocusOut:'focusOut',QEvent.MouseMove:'move'}
        if n not in names:return False
        row=dict(t=now(),kind=names[n],widget=obj.objectName(),accessible=obj.accessibleName(),cls=obj.metaObject().className())
        if n==QEvent.KeyPress:row.update(key=event.key(),text=event.text())
        elif n==QEvent.InputMethod:row.update(text=event.commitString())
        elif n in (QEvent.MouseButtonPress,QEvent.MouseButtonRelease,QEvent.MouseMove):row.update(x=event.x(),y=event.y(),buttons=int(event.buttons()))
        self.events.append(row);return False
class Pilot:
    def __init__(self,app,window,out):
        self.app=app;self.win=window;self.out=out
        self.log=[];self.spy=Observer();app.installEventFilter(self.spy)
        check(app.platformName()=='offscreen' and not os.getenv('DISPLAY') and not os.getenv('WAYLAND_DISPLAY'),'no outside input')
    def note(self,action,**kw):
        self.log.append(dict(t=now(),utc_ns=time.time_ns(),action=action,**kw))
    def wait(self,predicate,reason,timeout=10):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            self.app.processEvents()
            if predicate():return
            QTest.qWait(15)
        raise TimeoutError(reason)
    def frame(self,name,source=None):
        win=source or self.win
        self.app.processEvents()
        check(win.isVisible(),'invisible '+name)
        dest=self.out/(name+'.png');check(not dest.exists(),'frame exists '+name)
        pm=win.grab();check(pm.save(str(dest)),'PNG failure '+name)
        labels=[x.text() for x in win.findChildren(QLabel) if x.isVisible() and x.text()]
        buttons=[(x.text(),x.isEnabled()) for x in win.findChildren(QPushButton) if x.isVisible()]
        clean=lambda s:s.replace(str(self.out),'<QA>')
        self.note('window',name=name,sha=sha(dest.read_bytes()),size=[pm.width(),pm.height()],labels=[clean(x) for x in labels],buttons=buttons)
    def named(self,name,cls=QWidget,source=None):
        hits=[w for w in (source or self.win).findChildren(cls) if w.isVisible() and name in (w.objectName(),w.accessibleName())]
        check(len(hits)==1,'UI control '+name+' not found or ambiguous')
        return hits[0]
    def button(self,name,source=None):
        candidates=[x for x in (source or self.win).findChildren(QPushButton) if x.isVisible() and x.text()==name]
        check(len(candidates)==1,'button '+name+' not found')
        return candidates[0]
    def press(self,w,point=None):
        check(w.isVisible() and w.isEnabled(),'disabled '+w.objectName())
        self.note('click',control=w.objectName(),label=w.text() if isinstance(w,QPushButton) else w.accessibleName())
        QTest.mouseClick(w,Qt.LeftButton,pos=point or w.rect().center())
    def enter(self,w,text):
        self.press(w);QTest.keyClick(w,Qt.Key_A,Qt.ControlModifier)
        QTest.keyClicks(w,text)
        check(w.text()==text,'incorrect text through keyboard')
        self.note('typed',text=text)
    def drag(self,w,src,dst):
        check(w.isVisible() and w.isEnabled(),'disabled canvas')
        self.note('drag',start=[src.x(),src.y()],target=[dst.x(),dst.y()])
        QTest.mousePress(w,Qt.LeftButton,pos=src)
        for i in range(1,7):
            p=src+(dst-src)*i/6
            ev=QMouseEvent(QEvent.MouseMove,QPointF(p),QPointF(w.mapToGlobal(p)),Qt.NoButton,Qt.LeftButton,Qt.NoModifier)
            self.app.sendEvent(w,ev);QTest.qWait(10)
        QTest.mouseRelease(w,Qt.LeftButton,pos=dst)
    def modal(self,trigger,handler):
        passed=[]
        def callback():
            popup=self.app.activeModalWidget()
            try:
                check(popup is not None,'no active confirmation')
                handler(popup)
                passed.append(True)
            except Exception as exc:
                passed.append(str(exc))
                if popup:popup.reject()
        QTimer.singleShot(70,callback);trigger()
        check(passed==[True],'dialog: '+repr(passed))
    def confirm(self,trigger,tag,yes):
        def accept(w):
            self.frame(tag,w)
            self.press(w.button(QMessageBox.Yes if yes else QMessageBox.No))
        self.modal(trigger,accept)
    def finish(self):
        (self.out/'operator.jsonl').write_text(''.join(json.dumps(v,ensure_ascii=False)+'\n' for v in self.log),encoding='utf8')
        (self.out/'qt-inputs.jsonl').write_text(''.join(json.dumps(v,ensure_ascii=False)+'\n' for v in self.spy.events),encoding='utf8')
        self.app.removeEventFilter(self.spy)
def setup(path):
    check(path.is_dir() and not os.getenv('DISPLAY') and not os.getenv('WAYLAND_DISPLAY'),'desktop not allowed here')
    private=path/'private';private.mkdir(mode=0o700,exist_ok=False)
    for key in ('HOME','XDG_STATE_HOME','XDG_CONFIG_HOME','XDG_RUNTIME_DIR','XDG_CACHE_HOME','TMPDIR'):
        directory=private/key;directory.mkdir(mode=0o700);os.environ[key]=str(directory)
    os.environ['QT_QPA_PLATFORM']='offscreen'
