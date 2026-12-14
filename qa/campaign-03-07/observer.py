"""Cooperative test app: no external display access; event log is written only in this box."""
import json,os,time
from pathlib import Path
from PyQt5.QtCore import QEvent,QObject,Qt,QT_VERSION_STR
from PyQt5.QtWidgets import QApplication,QWidget,QLabel,QLineEdit,QPushButton,QSlider
def obj(w):return w.objectName() if w is not None else None
class Observe(QObject):
    types={getattr(QEvent,x):x for x in ('MouseButtonPress','MouseButtonRelease','MouseButtonDblClick','MouseMove','Wheel','KeyPress','KeyRelease','Shortcut','ShortcutOverride','InputMethod','FocusIn','FocusOut','FocusAboutToChange','WindowActivate','WindowDeactivate','Enter','Leave','HoverEnter','HoverMove','HoverLeave')}
    def __init__(self,w,log):
        super().__init__(w);self.w=w;self.log=log
    def eventFilter(self,o,e):
        name=self.types.get(e.type())
        if name and isinstance(o,QWidget) and o.window() is self.w:
            data={}
            if name in ('KeyPress','KeyRelease','ShortcutOverride'):data=dict(key=e.key(),text=e.text(),modifiers=int(e.modifiers()))
            if name=='InputMethod':data=dict(text=e.commitString())
            if name.startswith('Mouse'):data=dict(x=e.x(),y=e.y(),buttons=int(e.buttons()),button=int(e.button()))
            if name in ('FocusIn','FocusOut'):data=dict(reason=int(e.reason()))
            if name=='Wheel':data=dict(delta=e.angleDelta().y())
            self.log(name,widget=obj(o),**data)
        return False
def create(width,height,box_id,task):
    app=QApplication.instance()
    if app.platformName()!='offscreen' or os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY'):
        raise RuntimeError('Only a private offscreen surface is permitted')
    w=QWidget();w.setObjectName('root');w.setFixedSize(width,height);w.setWindowTitle('Aether / '+task)
    w.setStyleSheet("""
    QWidget { background:#f3f5fa; color:#16243a;font-family:'DejaVu Sans';font-size:16px; }
    QLabel#title { color:#0e6455;font-size:27px;font-weight:700; }
    QLabel#identity {color:#435b76;font-size:16px;}
    QLineEdit {background:white;color:#112642;border:2px solid #bdcada;padding:7px;border-radius:6px;font-size:21px;font-family:'DejaVu Sans Mono';}
    QLineEdit:focus {border:2px solid #267d70;}
    QPushButton {background:#126654;color:white;font-weight:bold;border-radius:6px;}
    QSlider::groove:horizontal {height:6px;border-radius:3px;background:#cad8e2;}
    QSlider::sub-page:horizontal {background:#368274;}
    QSlider::handle:horizontal {width:20px;margin:-7px 0;background:#13524c;border-radius:10px;}
    """)
    def add(widget,name,x,y,width,height):
        widget.setObjectName(name);widget.setGeometry(x,y,width,height);return widget
    add(QLabel('AETHER    /    '+task,w),'title',36,17,952,46)
    add(QLabel('Box   '+box_id+'     /     '+os.environ['AETHER_OWNER'],w),'identity',36,65,950,34)
    def field(label,name,y):
        add(QLabel(label,w),name+'caption',36,y,900,30)
        return add(QLineEdit(w),name,36,y+30,952,55)
    source=field('1   Type the marker here. Select all and copy.','entry',106)
    view=field('2   Local Qt clipboard, observed by this application','pasteboard',201)
    view.setReadOnly(True);view.setFocusPolicy(Qt.NoFocus)
    dest=field('3   Paste from this box only.','destination',296)
    caption=add(QLabel('Position 0%',w),'position',36,408,940,36)
    slider=add(QSlider(Qt.Horizontal,w),'slider',36,447,952,45);slider.setRange(0,100)
    btn=add(QPushButton('Save comparison',w),'button',36,516,245,60)
    result=add(QLabel('Ready',w),'result',312,516,676,60)
    add(QLabel('Cooperative Qt  /  isolated process clipboard  /  no host desktop',w),'footer',36,595,952,30)
    home=Path.home();clip=app.clipboard()
    stream=(home/'inputs.jsonl').open('x',encoding='utf-8',buffering=1)
    number=0
    def record(kind,**extra):
        nonlocal number
        number+=1
        row=dict(n=number,ns=time.monotonic_ns(),box=box_id,kind=kind,focus=obj(app.focusWidget()),
                 src=source.text(),dst=dest.text(),clipboard=view.text(),slider=slider.value(),**extra)
        stream.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n')
    def changed(mode):
        view.setText(clip.text());record('ClipboardChanged',mode=int(mode),actual=clip.text())
    def saved():
        payload=dict(box=box_id,task=task,src=source.text(),dst=dest.text(),clipboard=clip.text(),slider=slider.value())
        (home/'comparison.json').write_bytes((json.dumps(payload,ensure_ascii=False,sort_keys=True)+'\n').encode())
        equal=source.text()==dest.text()==clip.text() and bool(source.text())
        result.setText(('MATCH   /   ' if equal else 'DIFFERENCE   /   ')+dest.text())
        record('Saved',equal=bool(equal),actual=clip.text())
    def slide(val):
        caption.setText('Position '+str(val)+'%');record('SliderChanged')
    w.spy=Observe(w,record);app.installEventFilter(w.spy)
    app.focusChanged.connect(lambda a,b:record('FocusChanged',old=obj(a),new=obj(b)))
    clip.changed.connect(changed)
    clip.dataChanged.connect(lambda:record('ClipboardDataChanged',actual=clip.text()))
    source.textChanged.connect(lambda _:record('SourceEdited'))
    dest.textChanged.connect(lambda _:record('DestinationEdited'))
    btn.clicked.connect(saved);slider.valueChanged.connect(slide)
    record('Ready',qt=QT_VERSION_STR,platform=app.platformName(),actual=clip.text(),task=task,owner=os.environ['AETHER_OWNER'],
        pid=os.getpid(),generation=os.environ['AETHER_GENERATION'],namespaces={k:os.readlink('/proc/self/ns/'+k) for k in ('pid','ipc','mnt','net','user','uts')})
    return w
