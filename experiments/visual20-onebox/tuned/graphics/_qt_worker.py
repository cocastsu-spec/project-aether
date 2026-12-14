"""An explicitly cooperative Qt worker. It owns one QApplication and never opens a host display."""
from __future__ import annotations

import base64
import hashlib
import zlib
import collections
from itertools import islice
import math
import importlib.util
import json
import os
import sys
import time
import tempfile
from pathlib import Path

from PyQt5.QtCore import (QBuffer, QEvent, QIODevice, QObject, QPoint, QPointF, QRect,
                          QSocketNotifier, Qt, QTimer, QT_VERSION_STR)
from PyQt5.QtGui import (QImage, QInputMethodEvent, QKeySequence, QMouseEvent, QWheelEvent)
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (QApplication, QLabel, QLineEdit, QPushButton,
                             QSlider, QWidget)


def make_demo(width, height, box_id, task):
    """Small, honest user-facing form used to exercise the native toolkit."""
    window = QWidget()
    window.setObjectName("workspace")
    window.setWindowTitle("Aether · " + box_id)
    window.setFixedSize(width,height)
    scale=min(width/800, height/500, 1.55)
    window.setStyleSheet("""
    QWidget { background: #f4f6f9; color: #17283d; font-family: 'DejaVu Sans'; }
    QPushButton { background: #146658; color: white; border-radius: 6px; font-weight:bold; }
    QPushButton:pressed { background: #0e5146; }
    QPushButton:focus { border: 2px solid #86c9bc; }
    QLineEdit { background:white; border:1px solid #b5c3d4; border-radius:6px; padding: 5px; }
    QLineEdit:focus { border:2px solid #167365; }
    QSlider::groove:horizontal { background:#c5d4de; height:6px; border-radius:3px; }
    QSlider::sub-page:horizontal { background:#216c60; border-radius:3px; }
    QSlider::handle:horizontal { width:20px; margin:-7px 0; background: #146658; border-radius:10px; }
    """)
    def place(widget, name, x,y,w,h,points=13):
        widget.setObjectName(name)
        widget.setAccessibleName(name)
        widget.setGeometry(round(x*width/800),round(y*height/500),round(w*width/800),round(h*height/500))
        f=widget.font()
        f.setPixelSize(max(8,round(points*scale)))
        widget.setFont(f)
        return widget
    def label(name, text, x, y, w, h, size, style=""):
        widget=QLabel(window)
        widget.setTextFormat(Qt.PlainText)
        place(widget,name,x,y,w,h,size)
        if style:
            widget.setStyleSheet(style)
        widget.setText(widget.fontMetrics().elidedText(text,Qt.ElideRight,widget.width()-2))
        return widget
    label("brand","AETHER    /    QT WORKSPACE",36,20,415,32,14,"color:#16685b; font-weight:bold")
    label("badge","OFFSCREEN",626,20,138,32,12,"color:#16685b; background:#dcece7;border-radius:7px").setAlignment(Qt.AlignCenter)
    label("title",task,36,72,730,49,29,"font-weight:bold")
    label("identity",box_id,36,125,730,30,15,"color:#435d74")
    label("caption","Work note",36,181,450,30,16,"font-weight:bold")
    entry=place(QLineEdit(window),"entry",36,218,540,55,17)
    entry.setPlaceholderText("Type a note for this task")
    button=place(QPushButton("Save note",window),"button",590,218,174,55,16)
    slider=place(QSlider(Qt.Horizontal,window),"slider",36,340,728,50)
    slider.setRange(0,100)
    slider.setValue(0)
    pct=label("progress","Progress   ·   0%",36,302,730,32,16,"font-weight:bold")
    slider.valueChanged.connect(lambda n:pct.setText(f"Progress   ·   {n}%"))
    status=label("status","No notes saved yet",36,408,728,51,15,"color:#425e6c")
    saved=[0]
    baseline=[""]
    def refresh_status(text):
        dirty=text != baseline[0]
        window.setProperty("note_dirty",dirty)
        window.setProperty("saved_revision",saved[0])
        if dirty:
            status.setText("Unsaved changes" + (f"   ·   last save: revision {saved[0]}" if saved[0] else ""))
        elif saved[0]:
            status.setText(f"Saved   ·   work-note.txt   ·   revision {saved[0]}")
        else:
            status.setText("No notes saved yet")
    entry.textChanged.connect(refresh_status)
    refresh_status(entry.text())

    def save():
        path=Path(os.environ["HOME"])/"work-note.txt"
        pending=None
        try:
            if path.is_symlink():
                raise OSError("Invalid note target")
            with tempfile.NamedTemporaryFile(dir=path.parent,prefix=".draft-",delete=False) as buf:
                pending=Path(buf.name)
                payload=(entry.text()+"\n").encode("utf-8")
                if buf.write(payload)!=len(payload):
                    raise OSError("Short write")
            os.replace(pending,path)
            pending=None
            baseline[0]=entry.text()
            saved[0]+=1
            refresh_status(entry.text())
        except OSError:
            status.setText("Save failed   ·   check the note before retrying")
        finally:
            if pending is not None:
                try:
                    pending.unlink(missing_ok=True)
                except OSError:
                    pass
    button.clicked.connect(save)
    entry.returnPressed.connect(button.click)
    return window


class _Observer(QObject):
    def __init__(self,window):
        super().__init__(window)
        self.window=window
        self.events=collections.deque(maxlen=4096)

    def eventFilter(self,obj,e):
        names={QEvent.MouseButtonPress:"press", QEvent.MouseButtonRelease:"release",
               QEvent.MouseButtonDblClick:"double", QEvent.MouseMove:"move", QEvent.KeyPress:"key",
               QEvent.Wheel:"wheel", QEvent.InputMethod:"input"}
        if e.type() in names and isinstance(obj,QWidget) and obj.window() is self.window:
            item=dict(kind=names[e.type()], time_ns=time.monotonic_ns(), widget=obj.objectName())
            if e.type()==QEvent.KeyPress:
                item.update(text=e.text(),key=e.key())
            elif e.type()==QEvent.InputMethod:
                item.update(text=e.commitString())
            elif e.type()!=QEvent.Wheel:
                item.update(x=e.x(),y=e.y(),buttons=int(e.buttons()))
            self.events.append(item)
        return False


class _Surface:
    def __init__(self, app, factory):
        self.app=app
        self.box=os.environ["AETHER_BOX_ID"]
        self.task=os.environ["AETHER_TASK"]
        self.width=int(os.environ["AETHER_WIDTH"])
        self.height=int(os.environ["AETHER_HEIGHT"])
        self.fast_demo=factory is make_demo
        self.window=factory(self.width,self.height,self.box,self.task)
        self.window.show()
        self.window.activateWindow()
        self.app.processEvents()
        self.children={w.objectName():w for w in self.window.findChildren(QWidget) if w.objectName()}
        self.observer=_Observer(self.window)
        self.app.installEventFilter(self.observer)
        self.pos=QPoint(0,0)
        self.held=None
        self.clicks=0
        if isinstance(self.children.get("button"),QPushButton):
            self.children["button"].clicked.connect(self.clicked)

    def clicked(self):
        self.clicks+=1

    def describe(self):
        rects={}
        for name,w in self.children.items():
            q=w.mapTo(self.window,QPoint(0,0))
            rects[name]=[q.x(),q.y(),w.width(),w.height()]
        return dict(width=self.window.width(),height=self.window.height(),rects=rects,
                    widgets=rects,backend="qt-offscreen",scope="cooperative-widget",
                    box_id=self.box,task=self.task,qt=QT_VERSION_STR,pid=os.getpid(),
                    generation=os.environ.get("AETHER_GENERATION"))

    def state(self, history=4096):
        # Do not serialize the whole session journal on each pointer action.
        # Unbounded/untrusted limits are never accepted over the private pipe.
        if type(history) is not int or not 0 <= history <= 4096:
            raise ValueError("history out of range")
        tail = list(islice(reversed(self.observer.events), history))
        tail.reverse()
        entry,slider=self.children.get("entry"),self.children.get("slider")
        status=self.children.get("status")
        return dict(clock_ns=time.monotonic_ns(),text=entry.text() if isinstance(entry,QLineEdit) else None,clicks=self.clicks,
                    dirty=self.window.property("note_dirty"),
                    saved_revision=self.window.property("saved_revision"),
                    status_text=status.text() if isinstance(status,QLabel) else None,
                    slider=slider.value() if isinstance(slider,QSlider) else None,
                    focus=self.focused(),events=tail,box_id=self.box,task=self.task)

    def visual_state(self, action, target, op_id, sequence):
        """Only the fixed cooperative note's own post-action pixels."""
        rects={("click","entry"):(36,266,952,96), ("type",None):(36,266,952,96),
               ("click","button"):(36,510,952,72), ("drag",None):(36,376,952,132)}
        rect=rects[(action,target)]
        if (self.window.width(),self.window.height())!=(1024,640):
            raise ValueError("Unsupported visual profile")
        # One Qt event-loop turn; nobody else receives this box's actions
        # until the actor's response is committed. Do not reuse prior frames.
        self.app.processEvents()
        frame=self.window.grab(QRect(*rect)).toImage().convertToFormat(QImage.Format_RGBA8888)
        rendered=time.monotonic_ns()
        if (frame.isNull() or frame.width()!=rect[2] or frame.height()!=rect[3]
                or frame.bytesPerLine()!=rect[2]*4):
            raise RuntimeError("Unusable visual region")
        raw=frame.constBits().asstring(rect[2]*rect[3]*4)
        live=self.state(128)
        live["visual"]=dict(action=action,op_id=op_id,sequence=sequence,box_id=self.box,
            generation=int(os.environ["AETHER_GENERATION"]),saved_revision=live["saved_revision"],
            rendered_ns=rendered,rect=rect,size=[1024,640],format="RGBA8888",codec="zlib-1",
            sha256=hashlib.sha256(raw).hexdigest(),
            data=base64.b64encode(zlib.compress(raw,1)).decode("ascii"))
        return live

    def point(self,x,y):
        if type(x) is not int or type(y) is not int or not self.window.rect().contains(x,y):
            raise ValueError("Point must be inside this surface")
        return QPoint(x,y)

    def at(self,p):
        return self.window.childAt(p) or self.window

    def pointer(self):
        return dict(x=self.pos.x(),y=self.pos.y(),widget=self.at(self.pos).objectName(),
                    held=self.held is not None)

    def windows(self):
        return [dict(id=1,title=self.window.windowTitle(),x=0,y=0,
                     width=self.window.width(),height=self.window.height())]

    def focused(self):
        widget=self.app.focusWidget()
        return widget.objectName() if widget else None

    def focus(self,window):
        if window!=1:
            raise ValueError("Unknown cooperative window")
        self.window.activateWindow()
        return self.focused()

    def hover(self,x,y):
        p=self.point(x,y)
        self.pos=p
        w=self.held or self.at(p)
        local=w.mapFrom(self.window,p)
        e=QMouseEvent(QEvent.MouseMove,QPointF(local),QPointF(p),QPointF(self.window.mapToGlobal(p)),
                      Qt.NoButton,Qt.LeftButton if self.held else Qt.NoButton,Qt.NoModifier)
        self.app.sendEvent(w,e)

    def click(self,x,y,button=1,count=1):
        if button not in (1,2,3) or count not in (1,2):
            raise ValueError("Unsupported button/count")
        p=self.point(x,y)
        w=self.at(p)
        self.pos=p
        if w.focusPolicy() & Qt.ClickFocus:
            w.setFocus(Qt.MouseFocusReason)
        qtbutton={1:Qt.LeftButton,2:Qt.MiddleButton,3:Qt.RightButton}[button]
        local=w.mapFrom(self.window,p)
        QTest.mouseClick(w,qtbutton,Qt.NoModifier,local)
        if count==2:
            QTest.mouseDClick(w,qtbutton,Qt.NoModifier,local)
            QTest.mouseRelease(w,qtbutton,Qt.NoModifier,local)

    def drag(self,x1,y1,x2,y2,duration=.25):
        start,end=self.point(x1,y1),self.point(x2,y2)
        if not 0 <= duration <= 5:
            raise ValueError("Drag duration must be 0..5 seconds")
        self.pos=start
        self.held=w=self.at(start)
        # Keep the 60 Hz sample budget (120 moves plus press and release
        # at the public 2 s maximum). Sample early if the linear path can
        # already produce a real pixel; never force a minimum displacement.
        n=max(2,math.ceil(duration*60))
        QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,w.mapFrom(self.window,start))
        origin=time.monotonic_ns()
        span_ns=round(duration*1_000_000_000)
        extent=max(abs(x2-x1),abs(y2-y1))
        # Wait strictly past half a pixel on the dominant axis, avoiding
        # ties-to-even. If that is too slow, keep the original cadence.
        lead_ns=max(4_000_000,span_ns//(2*extent)+1) if extent else span_ns
        early=lead_ns<span_ns//n
        try:
            for i in range(1,n+1):
                if early:
                    at_ns=lead_ns+(span_ns-lead_ns)*(i-1)//(n-1)
                    fraction=at_ns/span_ns
                else:
                    at_ns=span_ns*i//n
                    fraction=i/n
                deadline=origin+at_ns
                while (left:=deadline-time.monotonic_ns())>0:
                    QTest.qWait((left+999_999)//1_000_000)
                self.hover(round(x1+(x2-x1)*fraction),round(y1+(y2-y1)*fraction))
        finally:
            QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,w.mapFrom(self.window,end))
            self.held=None

    def scroll(self,steps):
        if type(steps) is not int or not -60 <= steps <= 60:
            raise ValueError("Scroll steps must be -60..60")
        w=self.at(self.pos)
        e=QWheelEvent(QPointF(w.mapFrom(self.window,self.pos)),QPointF(self.window.mapToGlobal(self.pos)),
                      QPoint(),QPoint(0,steps*120),Qt.NoButton,Qt.NoModifier,Qt.NoScrollPhase,False)
        self.app.sendEvent(w,e)

    def target(self):
        obj=self.app.focusWidget()
        if obj is None or obj.window() is not self.window:
            raise ValueError("Click a focusable widget before typing")
        return obj

    def press(self,combo):
        if not isinstance(combo,str) or not combo:
            raise ValueError("Invalid shortcut")
        seq=QKeySequence(combo,QKeySequence.PortableText)
        if seq.count()!=1 or (seq[0]&~int(Qt.KeyboardModifierMask)) in (0,Qt.Key_unknown):
            raise ValueError("Unknown shortcut")
        key=seq[0]
        mods=int(Qt.KeyboardModifierMask)&0xffffffff
        QTest.keyClick(self.target(),key&~mods,Qt.KeyboardModifiers(key&mods))

    def type_text(self,text,interval=0):
        if not isinstance(text,str) or len(text)>4096 or not 0<=interval<=.5 or len(text)*interval>8:
            raise ValueError("At most 4096 characters and 8 seconds of typing delay")
        if any((ord(ch)<32 and ch not in ("\t","\n")) or ord(ch)==127 for ch in text):
            raise ValueError("Unsupported control character")
        for ch in text:
            w=self.target()
            if ch in ("\t","\n"):
                QTest.keyClick(w,Qt.Key_Tab if ch=="\t" else Qt.Key_Return)
            elif ord(ch)<127:
                QTest.keyClicks(w,ch)
            else:
                e=QInputMethodEvent()
                e.setCommitString(ch)
                self.app.sendEvent(w,e)
            if interval:
                QTest.qWait(round(interval*1000))

    def png(self):
        # Low-latency lossless RGB PNG for the exact, opaque Visual20 profile.
        # Never retain previous frames or change alpha/channel semantics.
        surface = self.window.grab()
        if (self.fast_demo and (surface.width(),surface.height())==(1024,640)
                and surface.devicePixelRatio()==1 and not surface.hasAlphaChannel()):
            import struct
            img=surface.toImage().convertToFormat(QImage.Format_RGB888)
            if (not img.isNull() and img.bytesPerLine()==3072 and hasattr(img,"colorSpace")
                    and not img.colorSpace().isValid()):
                # Scanline 0 = filter None, then exactly 3072 RGB bytes.
                p=img.constBits()
                p.setsize(640*3072)
                raw=memoryview(p)
                lines=bytearray(640*3073)
                dst=memoryview(lines)
                for y in range(640):
                    dst[y*3073+1:(y+1)*3073]=raw[y*3072:(y+1)*3072]
                def chunk(key,data):
                    crc=zlib.crc32(data,zlib.crc32(key))
                    return struct.pack('>I',len(data))+key+data+struct.pack('>I',crc)
                head=struct.pack('>IIBBBBB',1024,640,8,2,0,0,0)
                density=struct.pack('>IIB',img.dotsPerMeterX(),img.dotsPerMeterY(),1)
                result=(b"\x89PNG\r\n\x1a\n"+chunk(b'IHDR',head)+chunk(b'pHYs',density)+
                        chunk(b'IDAT',zlib.compress(lines,1))+chunk(b'IEND',b''))
                if len(result)<=950000:
                    return result
        b=QBuffer()
        b.open(QIODevice.WriteOnly)
        if not surface.save(b,"PNG"):
            raise RuntimeError("QWidget capture unavailable")
        return bytes(b.data())

    def screen(self,window=None):
        if window not in (None,1):
            raise ValueError("Unknown cooperative window")
        self.app.processEvents()
        return base64.b64encode(self.png()).decode("ascii")


def _factory():
    if len(sys.argv)==1:
        return make_demo
    # Development-only, explicitly trusted application module. Never exposed to remote callers.
    spec=importlib.util.spec_from_file_location("aether_local_cooperative_app",sys.argv[1])
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.create


def main():
    if os.environ.get("QT_QPA_PLATFORM")!="offscreen" or any(os.environ.get(k) for k in ("DISPLAY","WAYLAND_DISPLAY")):
        raise RuntimeError("Qt cooperative mode requires an explicit offscreen-only environment")
    app=QApplication([])
    if app.platformName()!="offscreen":
        raise RuntimeError("Qt loaded a different platform")
    app.setQuitOnLastWindowClosed(False)
    s=_Surface(app,_factory())
    ops={name:getattr(s,name) for name in ("describe","state","visual_state","windows","focused","focus","pointer","hover",
                                         "click","drag","scroll","press","type_text","screen")}
    spec=importlib.util.spec_from_file_location("aether_recorder",Path(__file__).with_name("_record.py"))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    recorder=module.Recorder(s)
    ops.update(start_recording=recorder.start,stop_recording=recorder.stop)
    print(json.dumps({"ok":s.describe()}),flush=True)
    reader=QSocketNotifier(sys.stdin.fileno(),QSocketNotifier.Read)
    def read(_fd):
        reader.setEnabled(False)
        try:
            line=sys.stdin.readline()
            if not line:
                app.quit()
                return
            msg=json.loads(line)
            if msg["op"]=="close":
                app.quit()
                return
            result=ops[msg["op"]](*msg["args"])
            app.processEvents()
            response={"ok":result}
        except Exception as exc:
            response={"error":str(exc)}
        print(json.dumps(response),flush=True)
        reader.setEnabled(True)
    reader.activated.connect(read)
    result=app.exec_()
    if recorder.encoder is not None:
        recorder.stop()
    return result


if __name__=="__main__":
    raise SystemExit(main())
