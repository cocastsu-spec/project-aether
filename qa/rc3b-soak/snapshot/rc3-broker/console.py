"""Operator panel. No access to the Fleet, worker factories, or guest filesystem."""
import hashlib
from uuid import uuid4

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QWidget,QHBoxLayout,QVBoxLayout,QLabel,QLineEdit,QPushButton,QSlider,
    QListWidget,QListWidgetItem,QSizePolicy,
)


def caption(text, role=""):
    w=QLabel(text)
    w.setTextFormat(Qt.PlainText)
    if role:
        w.setObjectName(role)
    return w


class Panel(QWidget):
    def __init__(self, client):
        super().__init__()
        self.client=client
        self.frame={}
        self.last={}
        self._captures={}
        self._mutations={}
        self._catalog=None
        self._issue=""
        self._pending={}
        self._restore_focus=False
        self.setWindowTitle("Aether · Shared workspace")
        self.setMinimumSize(870,565)
        area=self.screen().availableGeometry()
        # The offscreen plugin reports a synthetic 800×600 monitor. Native hosts get a fitted window.
        if self.screen().name()=="" and area.width()==800 and area.height()==600:
            self.resize(1180,805)
        else:
            self.resize(min(1180,max(870,area.width()-50)),min(805,max(565,area.height()-70)))
        self.setStyleSheet("""
        QWidget { background:#f3f6fa;color:#183040;font-family:'DejaVu Sans';font-size:14px; }
        QLabel#title {font-size:23px;font-weight:700;}
        QLabel#sub {color:#516779;font-size:13px;}
        QLabel#brand {color:#096959; font-weight:700; font-size:15px;}
        QLabel#scope { background:#dbebe8;color:#085b50;font-weight:600;padding:7px 13px;border-radius:7px;}
        QLabel#shot {border-radius:9px;border:1px solid #b9ccd7;background:white;color:#577280;}
        QLineEdit, QListWidget {background:#fff; border:1px solid #c9d5df;border-radius:7px;padding:9px;}
        QListWidget::item {padding:12px 8px; border-radius:6px;}
        QListWidget::item:selected {background:#dcefea;color:#105948;}
        QPushButton {background:#156d60;color:#fff;border-radius:6px; padding:11px 16px; font-weight:600;}
        QPushButton:disabled {background:#a9b9c4;}
        QPushButton:focus, QLineEdit:focus, QListWidget:focus {border:2px solid #579d93;}
        QSlider:focus {border:2px solid #579d93;border-radius:6px;}
        QSlider::groove:horizontal { background:#cad8e4;height:5px;border-radius:2px;}
        QSlider::handle:horizontal {background:#146153; width:16px;margin:-6px 0;border-radius:8px;}
        """)
        base=QVBoxLayout(self)
        base.setContentsMargins(24,21,24,20)
        base.setSpacing(13)
        top=QHBoxLayout()
        top.addWidget(caption("AETHER    /    LOCAL BROKER","brand"))
        top.addStretch()
        top.addWidget(caption("Qt offscreen   ·   No desktop or network","scope"))
        base.addLayout(top)
        body=QHBoxLayout()
        body.setSpacing(24)
        left=QVBoxLayout()
        left.setSpacing(12)
        self.count=caption("No active boxes","title")
        left.addWidget(self.count)
        self.boxes=QListWidget()
        self.boxes.setFixedWidth(248)
        self.boxes.setAccessibleName("Assigned application boxes")
        left.addWidget(self.boxes)
        left.addWidget(caption("MCP session","brand"))
        session=client.call("capabilities")[0]
        left.addWidget(caption("Broker  "+session["broker_id"][:12],"sub"))
        help_text=caption("Open or remove boxes from the connected agent. The panel can see and edit only this session’s temporary notes.","sub")
        help_text.setWordWrap(True)
        help_text.setFixedWidth(248)
        left.addWidget(help_text)
        body.addLayout(left)
        main=QVBoxLayout()
        main.setSpacing(9)
        self.title=caption("Waiting for a box","title")
        self.title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        main.addWidget(self.title)
        self.screen=caption("Ask the MCP client to provision an offline Qt note.","shot")
        self.screen.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.screen.setMinimumSize(400,220)
        self.screen.setAlignment(Qt.AlignCenter)
        main.addWidget(self.screen,1)
        self.receipt=caption("No completed action in this view.","sub")
        self.receipt.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.receipt.setMinimumHeight(20)
        main.addWidget(self.receipt)
        entry=QHBoxLayout()
        self.note=QLineEdit()
        self.note.setPlaceholderText("Add text to this temporary note")
        self.note.setAccessibleName("Text to append")
        self.note.setMaxLength(128)
        self.append=QPushButton("Append")
        self.save=QPushButton("Save note")
        entry.addWidget(self.note)
        entry.addWidget(self.append)
        entry.addWidget(self.save)
        main.addLayout(entry)
        actions=QHBoxLayout()
        self.slider=QSlider(Qt.Horizontal)
        self.slider.setRange(0,100)
        self.slider.setValue(60)
        self.slider.setAccessibleName("Progress target")
        progress=caption("60%","brand")
        progress.setFixedWidth(58)
        self.slider.valueChanged.connect(lambda v: progress.setText(str(v)+"%"))
        self.move=QPushButton("Move slider")
        target=caption("Target progress","sub")
        target.setBuddy(self.slider)
        actions.addWidget(target)
        actions.addWidget(self.slider)
        actions.addWidget(progress)
        actions.addWidget(self.move)
        main.addLayout(actions)
        body.addLayout(main)
        base.addLayout(body)
        for n in ("boxes","screen","note","append","save","slider","move","receipt"):
            getattr(self,n).setAccessibleDescription("Aether "+n)
        self.boxes.currentItemChanged.connect(self._switch)
        self.note.returnPressed.connect(self.append.click)
        self.note.textChanged.connect(self._buttons)
        for first,second in ((self.boxes,self.note),(self.note,self.append),
            (self.append,self.save),(self.save,self.slider),(self.slider,self.move)):
            self.setTabOrder(first,second)
        self.append.clicked.connect(lambda: self._act("append",text=self.note.text()))
        self.save.clicked.connect(lambda: self._act("click",target="button"))
        self.move.clicked.connect(lambda: self._act("drag",value=self.slider.value(),duration_ms=1300))
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(180)
        self.refresh()

    def _current(self):
        row=self.boxes.currentItem()
        if row:
            d=row.data(Qt.UserRole)
            return d["box_id"],d["generation"]

    def _switch(self,*_):
        self.frame={}
        self.last={}
        self._issue=""
        self._restore_focus=False
        self.screen.setText("Loading this box…" if self._current() else "Waiting for an application…")
        self.title.setText("Waiting for a box")
        self.receipt.setText("No completed action in this view.")
        self.note.clear()
        self.slider.setValue(60)
        self._buttons()

    def _buttons(self):
        key=self._current()
        ok=bool(key and self.frame and key not in self._mutations and key not in self._pending and
                not self.frame.get("quarantined") and self.last.get("error") not in
                ("outcome_unknown","quarantined","cleanup_pending"))
        for b in (self.note,self.append,self.save,self.slider,self.move):
            b.setEnabled(ok and (b!=self.append or bool(self.note.text().strip())))
        if ok and self._restore_focus:
            self._restore_focus=False
            self.note.setFocus(Qt.OtherFocusReason)

    def _status(self,text):
        self.receipt.setToolTip(text)
        self.receipt.setText(self.receipt.fontMetrics().elidedText(text,Qt.ElideRight,self.receipt.width()-3))

    def _act(self, name, **params):
        key=self._current()
        if not key or not self.frame or key in self._mutations or key in self._pending:
            return
        p=dict(box_id=key[0],generation=key[1],op_id="panel-"+uuid4().hex,**params)
        self._issue=""
        self._restore_focus=self.note.hasFocus()
        self._mutations[key]=self.client.submit(name,**p)
        self._status("Pending   ·   "+name+"   ·   waiting for the app")
        self._buttons()

    def refresh(self):
        boxes=self.client.call("list")[0].get("boxes",[])
        if boxes!=self._catalog:
            before=self._current()
            self._catalog=boxes
            self.count.setText("%s box%s"%(len(boxes),"" if len(boxes)==1 else "es"))
            self.boxes.blockSignals(True)
            self.boxes.clear()
            chosen=0
            for i,d in enumerate(boxes):
                task=self.boxes.fontMetrics().elidedText(d["task"],Qt.ElideRight,192)
                status="held" if d["quarantined"] else d["state"]
                item=QListWidgetItem(f"{task}\n{status}  ·  {d['box_id'][:8]}")
                item.setData(Qt.UserRole,d)
                item.setData(Qt.AccessibleTextRole,d["task"]+" · "+d["box_id"])
                item.setToolTip(d["task"]+" · "+d["box_id"])
                self.boxes.addItem(item)
                if before==(d["box_id"],d["generation"]):
                    chosen=i
            if boxes:
                self.boxes.setCurrentRow(chosen)
            self.boxes.blockSignals(False)
            if before!=self._current():
                self._switch()
        key=self._current()
        self._pending={(d["box_id"],d["generation"]):d["pending"] for d in boxes if d.get("pending")}
        for target,future in list(self._mutations.items()):
            if future.done():
                self._mutations.pop(target)
                if target==key:
                    try:
                        self.last=future.result()[0]
                    except Exception:
                        self.last={"error":"outcome_unknown"}
                    if "error" in self.last:
                        error=self.last["error"]
                        if error in ("outcome_unknown","quarantined","cleanup_pending"):
                            self._issue="Outcome unknown. Inspect the receipt before retrying."
                        else:
                            self._issue={"invalid_arguments":"Enter printable text, not only whitespace.",
                              "entry_too_long":"The note would exceed 512 characters.",
                              "busy":"The box is busy. Wait for pending operations."}.get(error,"Action declined. Check the selected box.")
                        self._status(self._issue)
                    elif self.last["receipt"]["action"]=="append":
                        self.note.clear()
        for target,future in list(self._captures.items()):
            if future.done():
                self._captures.pop(target)
                if target!=key:
                    continue
                try:
                    info,img=future.result()
                    pix=QPixmap()
                    if ("error" in info or info["box_id"]!=key[0] or info["generation"]!=key[1]
                          or hashlib.sha256(img).hexdigest()!=info["sha256"] or not pix.loadFromData(img,"PNG")):
                        raise ValueError()
                    self.screen.setPixmap(pix.scaled(self.screen.width()-6,self.screen.height()-6,Qt.KeepAspectRatio,Qt.SmoothTransformation))
                    self.frame=info
                    self.title.setText("Note   /   "+key[0][:8]+"   ·   generation "+str(key[1]))
                    rc=info.get("last_receipt")
                    if rc and rc.get("state")=="UNKNOWN":
                        self._issue="Outcome unknown. Inspect the receipt before retrying."
                    if rc and not self._issue:
                        self._status(f"{rc['action']}   ·   {rc['source']}   ·   {rc['state']}   ·   {rc['op_id'][:42]}    ·    frame {info['sha256'][:12]}")
                except Exception:
                    self.screen.setText("No verified live frame. Check the session.")
                    self.frame={}
        if key in self._mutations or key in self._pending:
            self._status("Pending   ·   "+self._pending.get(key,{}).get("action","input")+"   ·   waiting for the app")
        elif self._issue:
            self._status(self._issue)
        elif self.last.get("receipt",{}).get("sequence",0)>self.frame.get("last_receipt",{}).get("sequence",0):
            self._status("Action completed   ·   refreshing frame")
        if key and key not in self._captures:
            self._captures[key]=self.client.submit("capture",box_id=key[0],generation=key[1])
        self._buttons()
