"""Local desktop console for the Aether cooperative runtime; no remote listener."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import tempfile
import time

from PyQt5.QtCore import QPoint, QRect, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QFont, QKeySequence, QPainter, QPen, QPixmap, QPolygonF
from PyQt5.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QPushButton, QShortcut, QSizePolicy, QVBoxLayout, QWidget,
)
from runtime import Fleet
from .session import Session

QSS = """
* { color:#182f37; font-size:14px; }
QMainWindow, QDialog { background:#f1f5f5; }
QFrame#panel { background:white; border:1px solid #d6e0e1; border-radius:13px; }
QFrame#header { background:#102d36; }
QLabel#brand { color:white; font-weight:700; font-size:25px; }
QLabel#white { color:#d7e7eb; }
QLabel#status { color:#abe7cf; font-size:13px; }
QLabel#heading { font-size:20px; font-weight:700; }
QLabel#strong { font-size:14px; font-weight:700; }
QLabel#sub { color:#536971; font-size:13px; }
QLabel#caps { color:#47636b; font-size:12px; font-weight:bold; }
QLabel#mono { color:#405c65; font-size:12px; font-family:'DejaVu Sans Mono'; }
QLabel#warning { color:#804815; background:#fff0d8; border-radius:8px; padding:9px; font-size:13px; }
QLabel#error { color:#991d38; background:#ffedf0; border-radius:6px; padding:6px; }
QLineEdit { background:white; border-radius:7px; border:1px solid #bdccce; padding:8px 10px; }
QPushButton { background:white; border:1px solid #bdd0d1; border-radius:7px; font-size:13px;
              font-weight:600; padding:8px 11px; }
QPushButton:hover { background:#eff7f6; border-color:#0d756a; }
QPushButton:pressed { background:#c8e3df; }
QPushButton#primary { background:#0b685e; color:white; border-color:#0b685e; }
QPushButton#primary:hover { background:#0c524c; }
QPushButton#new { background:#a5f1cd; color:#113a36; border-color:#a5f1cd; padding:10px 15px; }
QPushButton#new:hover { background:#c1ffdf; }
QPushButton#danger { color:#a62e40; }
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#danger:disabled, QLineEdit:disabled
  { background:#f1f4f4; color:#88999e; border-color:#e0e8e8; }
QLineEdit:focus, QPushButton:focus, QPushButton#new:focus, QPushButton#primary:focus,
QPushButton#danger:focus, QListWidget:focus { border:2px solid #338df6; }
QListWidget { outline:none; border:1px solid transparent; background:transparent; }
QListWidget::item { border-radius:8px; padding:4px; }
QListWidget::item:selected { background:#ddf2eb; color:#113a36; }
QListWidget::item:hover:!selected { background:#f0f5f5; }
QLabel#tag { color:#126758; font-weight:bold; background:#def4ea; border-radius:6px; padding:5px; font-size:12px; }
QLabel#muted { color:#695125; background:#fff2d6; border-radius:6px; padding:5px; font-size:12px; }
QToolTip { background:#102d36; color:white; padding:5px; border:none; }
"""
STATE = {'created':'Mới tạo','running':'Đang chạy','paused':'Tạm dừng','stopped':'Đã dừng',
         'failed':'Lỗi','destroyed':'Đã xoá','starting':'Đang mở','stopping':'Đang dừng'}
TITLES = {'start':'Mở ứng dụng','pause':'Tạm dừng','resume':'Tiếp tục','stop':'Dừng',
          'destroy':'Xoá box','save':'Lưu ghi chú','click':'Nhấp chuột','drag':'Kéo thả',
          'capture':'Chụp ảnh','refresh':'Cập nhật', 'record':'Bắt đầu quay','finish':'Lưu video'}


def label(text, kind='sub', wrap=False):
    item = QLabel()
    item.setTextFormat(Qt.PlainText)
    item.setObjectName(kind)
    item.setText(text)
    item.setWordWrap(wrap)
    return item


def button(title, callback, kind='normal', tip=''):
    item = QPushButton(title)
    item.setObjectName(kind)
    item.clicked.connect(callback)
    item.setCursor(Qt.PointingHandCursor)
    item.setAccessibleName(title)
    item.setToolTip(tip or title)
    return item


def panel(name='panel', direction=QVBoxLayout, margins=16, gap=12):
    item=QFrame()
    item.setObjectName(name)
    row=direction(item)
    row.setContentsMargins(margins,margins,margins,margins)
    row.setSpacing(gap)
    return item,row


def line():
    frame=QFrame()
    frame.setFixedHeight(1)
    frame.setStyleSheet('background:#dfe7e8;')
    return frame


class Logo(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(38,40)

    def paintEvent(self, event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for offset, color in ((14,'#2a887d'),(7,'#5bc5ab'),(0,'#a5f1cd')):
            p.setBrush(QColor(color))
            p.drawPolygon(QPolygonF([QPoint(1,12+offset),QPoint(19,2+offset),
                                     QPoint(37,12+offset),QPoint(19,22+offset)]))


class Preview(QWidget):
    action = pyqtSignal(str,tuple)

    def __init__(self):
        super().__init__()
        self.image=QPixmap()
        self.press=None
        self.caption='Tạo box để bắt đầu'
        self.interactive=False
        self.setAccessibleName('Khung xem ứng dụng Qt')
        self.setMinimumSize(360,225)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)

    def target(self):
        if self.image.isNull():
            return QRect()
        size=self.image.size().scaled(self.width()-24,self.height()-24,Qt.KeepAspectRatio)
        return QRect((self.width()-size.width())//2,(self.height()-size.height())//2,
                     size.width(),size.height())

    def locate(self, p):
        rect=self.target()
        if self.interactive and rect.contains(p):
            return ((p.x()-rect.x())*self.image.width()//rect.width(),
                    (p.y()-rect.y())*self.image.height()//rect.height())

    def mousePressEvent(self, ev):
        if ev.button()==Qt.LeftButton:
            self.press=self.locate(ev.pos())

    def mouseReleaseEvent(self, ev):
        pos=self.locate(ev.pos())
        if pos is not None and self.press is not None and ev.button()==Qt.LeftButton:
            x,y=self.press
            op='click' if abs(pos[0]-x)+abs(pos[1]-y)<5 else 'drag'
            self.action.emit(op, pos if op=='click' else self.press+pos)
        self.press=None

    def paintEvent(self, ev):
        p=QPainter(self)
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#17343c'))
        p.drawRoundedRect(self.rect(),10,10)
        if not self.image.isNull():
            p.drawPixmap(self.target(),self.image)
        if self.caption:
            if not self.image.isNull():
                p.fillRect(self.target(),QColor(12,39,48,191))
            p.setPen(QColor('#ecfffb'))
            p.drawText(self.rect().adjusted(15,15,-15,-15),Qt.AlignCenter|Qt.TextWordWrap,self.caption)


class Provision(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('Tạo box')
        self.setFixedWidth(430)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(22,22,22,22)
        layout.setSpacing(14)
        layout.addWidget(label('Tạo box','heading'))
        layout.addWidget(label('Ứng dụng Qt offscreen · 800 × 500','strong'))
        layout.addWidget(label('Chỉ chạy ứng dụng ghi chú đi kèm ở chế độ offline. Không phải desktop riêng hay sandbox bảo mật. Không nhập dữ liệu nhạy cảm.','warning',True))
        self.owner=QLineEdit()
        self.task=QLineEdit()
        for key,field,cap,hint in (('Agent',self.owner,32,'Ví dụ: Linh'),('Nhiệm vụ',self.task,64,'Ví dụ: Kiểm tra nhập liệu')):
            layout.addWidget(label(key,'strong'))
            field.setMaxLength(cap)
            field.setPlaceholderText(hint)
            field.setAccessibleName(key)
            field.textChanged.connect(self.validate)
            layout.addWidget(field)
        row=QHBoxLayout()
        row.addStretch()
        row.addWidget(button('Huỷ',self.reject))
        self.ok=button('Tạo và chạy',self.accept,'primary')
        self.ok.setDefault(True)
        row.addWidget(self.ok)
        layout.addLayout(row)
        self.validate()

    def validate(self):
        self.ok.setEnabled(all(w.text().strip() and w.text().isprintable() for w in (self.owner,self.task)))


class Console(QMainWindow):
    def __init__(self, home):
        super().__init__()
        self.setWindowTitle('Aether · Bảng điều khiển')
        self.resize(1330,815)
        self.setMinimumSize(1170,670)
        self.home=home
        self.fleet=Fleet(home/'profiles',isolation='offline')
        self.rows={}
        self.selected=None
        self.drawn=None
        self.closing=False
        page=QWidget()
        self.setCentralWidget(page)
        layout=QVBoxLayout(page)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        bar,head=panel('header',QHBoxLayout,0)
        bar.setFixedHeight(72)
        head.setContentsMargins(24,0,22,0)
        head.addWidget(Logo())
        head.addWidget(label('Aether','brand'))
        head.addSpacing(10)
        head.addWidget(label('/    Bảng điều khiển','white'))
        head.addStretch()
        self.summary=label('','status')
        head.addWidget(self.summary)
        head.addSpacing(14)
        self.add=button('+  Tạo box',self.provision,'new','Tạo box  ·  Ctrl+N')
        head.addWidget(self.add)
        layout.addWidget(bar)
        body=QHBoxLayout()
        body.setSpacing(14)
        body.setContentsMargins(18,18,18,14)
        layout.addLayout(body,1)
        left,l=panel(margins=13)
        left.setFixedWidth(228)
        l.addWidget(label('Các box','heading'))
        l.addWidget(label('Phiên hiện tại','sub'))
        self.list=QListWidget()
        self.list.setSpacing(2)
        self.list.setAccessibleName('Danh sách box')
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.currentItemChanged.connect(self.switch)
        l.addWidget(self.list,1)
        l.addWidget(line())
        l.addWidget(label('PHẠM VI','caps'))
        l.addWidget(label('Ứng dụng Qt offscreen','strong'))
        l.addWidget(label('Hồ sơ offline cho tác vụ tin cậy. Không kết nối mạng ngoài.','sub',True))
        l.addWidget(label('Chưa có desktop đầy đủ trong giao diện này.','warning',True))
        body.addWidget(left)
        middle,m=panel(margins=16)
        body.addWidget(middle,1)
        title=QHBoxLayout()
        self.task=label('Chưa có box','heading')
        self.task.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        title.addWidget(self.task,1)
        self.badge=label('','tag')
        title.addWidget(self.badge)
        m.addLayout(title)
        self.who=label('','sub')
        self.who.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        m.addWidget(self.who)
        self.preview=Preview()
        self.preview.action.connect(lambda op, args: self.request(op,*args))
        m.addWidget(self.preview,1)
        self.error=label('','error',True)
        m.addWidget(self.error)
        self.note=QLineEdit()
        self.note.setMaxLength(180)
        self.note.setAccessibleName('Nội dung ghi chú')
        self.note.setPlaceholderText('Ghi chú cho box này · Enter để lưu')
        self.note.returnPressed.connect(self.save)
        self.note.textChanged.connect(self.edit)
        fields=QHBoxLayout()
        fields.addWidget(self.note,1)
        self.commit=button('Lưu ghi chú',self.save,'primary')
        fields.addWidget(self.commit)
        m.addLayout(fields)
        m.addWidget(line())
        actions=QHBoxLayout()
        self.lifecycle=button('Tạm dừng',self.toggle,tip='Chạy / Tạm dừng / Tiếp tục  ·  Ctrl+P')
        self.stop=button('Dừng',lambda: self.request('stop'))
        self.shot=button('Chụp ảnh',lambda: self.request('capture'),tip='Chụp ảnh  ·  Ctrl+S')
        self.record=button('Quay video',lambda: self.request('finish' if self.selected.recording else 'record'),
                           tip='Ghi riêng ứng dụng đang chọn. Ảnh và video có thể chứa văn bản trên màn hình.')
        self.erase=button('Xoá box',self.confirm,'danger')
        for w in (self.lifecycle,self.stop,self.shot,self.record):
            actions.addWidget(w)
        actions.addStretch()
        actions.addWidget(self.erase)
        m.addLayout(actions)
        right,r=panel(margins=14)
        right.setFixedWidth(249)
        body.addWidget(right)
        r.addWidget(label('Tiến trình giám sát','heading'))
        self.worker=label('','mono')
        r.addWidget(self.worker)
        self.resources=label('','sub')
        self.resources.setToolTip('RSS và CPU ước tính của tiến trình trực tiếp, không phải toàn máy.')
        r.addWidget(self.resources)
        r.addWidget(line())
        history=QHBoxLayout()
        history.addWidget(label('Nhật ký','heading'))
        history.addStretch()
        self.count=label('')
        history.addWidget(self.count)
        r.addLayout(history)
        self.trail=QListWidget()
        self.trail.setAccessibleName('Nhật ký thao tác; Enter để xem chi tiết')
        self.trail.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.trail.itemActivated.connect(self.details)
        r.addWidget(self.trail,1)
        self.path=button('Thư mục bằng chứng',self.archive)
        r.addWidget(self.path)
        foot=QHBoxLayout()
        foot.setContentsMargins(22,0,22,13)
        foot.addWidget(label('Ctrl+N  Tạo box     ·     Ctrl+P  Chạy / Tạm dừng     ·     Ctrl+S  Chụp ảnh'))
        foot.addStretch()
        foot.addWidget(label('Bản thử nghiệm   /   Phiên cục bộ'))
        layout.addLayout(foot)
        QShortcut(QKeySequence('Ctrl+N'),self,activated=self.add.click)
        QShortcut(QKeySequence('Ctrl+P'),self,activated=self.lifecycle.click)
        QShortcut(QKeySequence('Ctrl+S'),self,activated=self.shot.click)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.consume)
        self.timer.start(32)
        self.watch=QTimer(self)
        self.watch.timeout.connect(self.poll)
        self.watch.start(2000)
        self.render()

    def provision(self):
        dlg=Provision(self)
        if dlg.exec_()!=QDialog.Accepted:
            return
        try:
            box=self.fleet.create(owner=dlg.owner.text().strip(), task=dlg.task.text().strip(),
                                  backend='qt-offscreen',width=800,height=500)
            s=Session(box,self.home/'evidence')
            s.draft=''
            item=QListWidgetItem()
            item.setData(Qt.UserRole,box.id)
            item.setSizeHint(QSize(165,69))
            s.item=item
            self.rows[box.id]=s
            self.list.addItem(item)
            self.list.setCurrentItem(item)
            self.request('start')
        except Exception as exc:
            QMessageBox.warning(self,'Không tạo được box',str(exc))

    def switch(self, current, _previous):
        self.selected=self.rows.get(current.data(Qt.UserRole)) if current else None
        self.preview.press=None
        self.note.setText(self.selected.draft if self.selected else '')
        self.render()

    def edit(self):
        s=self.selected
        if s:
            s.draft=self.note.text()
        self.commit.setEnabled(self.note.isEnabled() and bool(self.note.text().strip()))

    def save(self):
        if self.note.isEnabled() and self.note.text().strip():
            self.request('save',self.note.text())

    def toggle(self):
        if self.selected:
            mode=self.selected.info['state']
            self.request({'running':'pause','paused':'resume'}.get(mode,'start'))

    def request(self, op, *args):
        s=self.selected
        if s and not self.closing and s.submit(op,*args):
            s.error=''
            self.render()

    def poll(self):
        for s in self.rows.values():
            if s.info['state']=='running' and not s.error and s.pending is None and not (self.selected is s and (self.note.hasFocus() or self.preview.press is not None)):
                s.submit('refresh')
        self.render()

    def consume(self):
        dirty=False
        for uid,s in list(self.rows.items()):
            if not s.pending or not s.pending.done():
                continue
            dirty=True
            try:
                info,frame,event,error,stats=s.pending.result()
                s.info=info
                s.stats=stats
                s.error=error or ''
                if event:
                    s.history.insert(0,event)
                if frame:
                    s.frame=frame
                if s.op=='save' and not error:
                    s.draft=''
                    if self.selected is s:
                        self.note.clear()
                if info['state']=='destroyed':
                    del self.rows[uid]
                    self.list.takeItem(self.list.row(s.item))
                    s.executor.shutdown(wait=False)
            except Exception as exc:
                s.error=str(exc)
                s.info=s.box.snapshot()
            s.pending=None
        if dirty:
            self.render()

    def render(self):
        n=sum(s.info['state']=='running' and not s.error for s in self.rows.values())
        self.summary.setText(f'{n} đang chạy   /   {len(self.rows)} box')
        for s in self.rows.values():
            i=s.info
            status='Có lỗi' if s.error else STATE[i['state']]
            if s.pending and s.op!='refresh':
                status=TITLES[s.op]+'…'
            if s.recording:
                status='Đang quay'
            text=self.list.fontMetrics().elidedText(i['owner'],Qt.ElideRight,162)
            s.item.setText(text+'\n'+status+'  ·  '+i['box_id'][:6])
            s.item.setToolTip(i['task'])
        s=self.selected
        i=s.info if s else {}
        state=i.get('state','')
        busy=bool(s and s.pending)
        active=bool(s and state=='running' and not busy and not s.error)
        self.task.setText(self.task.fontMetrics().elidedText(i.get('task','Chưa có box'),Qt.ElideRight,max(300,self.task.width()-8)))
        self.task.setToolTip(i.get('task',''))
        self.who.setText(f"{i['owner']}   /   {i['box_id'][:10]}   /   Lần chạy {i['generation']}" if s else
                         'Tạo một box cho mỗi agent và giao nhiệm vụ cụ thể.')
        self.badge.setVisible(bool(s))
        self.badge.setText(('Có lỗi' if s.error else STATE[state]) if s else '')
        if busy and s.op!='refresh':
            self.badge.setText(TITLES[s.op]+'…')
        self.badge.setObjectName('tag' if state=='running' and not s.error else 'muted')
        self.badge.style().unpolish(self.badge)
        self.badge.style().polish(self.badge)
        if self.drawn is not (s.frame if s else None):
            self.drawn=s.frame if s else None
            px=QPixmap()
            if self.drawn:
                px.loadFromData(self.drawn,'PNG')
            self.preview.image=px
        self.preview.interactive=active
        self.preview.setCursor(Qt.CrossCursor if active else Qt.ArrowCursor)
        self.preview.caption=('Chọn “+  Tạo box” để mở ứng dụng đầu tiên.' if not s else
                              'Mất kết nối · Dừng box để khởi động lại' if s.error else
                              'Đang mở ứng dụng…' if busy and s.op=='start' else
                              'Tạm dừng · Ảnh gần nhất' if state=='paused' else
                              'Đã dừng · Bấm Chạy để mở lại' if state=='stopped' else
                              'Bấm Chạy để bắt đầu' if state=='created' else '')
        self.preview.update()
        self.error.setVisible(bool(s and s.error))
        self.error.setText(s.error[:200] if s else '')
        self.note.setEnabled(active)
        self.edit()
        self.lifecycle.setEnabled(bool(s and not busy and state in ('running','paused','created','stopped') and
                                       (not s.error or state=='stopped')))
        self.lifecycle.setText({'running':'Tạm dừng','paused':'Tiếp tục'}.get(state,'Chạy'))
        self.stop.setEnabled(bool(s and not busy and state in ('paused','running','failed')))
        self.shot.setEnabled(active)
        recording=bool(s and s.recording)
        self.record.setEnabled(bool(active or (recording and not busy)))
        self.record.setText('Dừng quay' if recording else 'Quay video')
        if recording:
            self.lifecycle.setEnabled(False)
            self.stop.setEnabled(False)
        self.erase.setEnabled(bool(s and not busy and not recording))
        self.path.setEnabled(bool(s))
        self.worker.setText(('PID  '+', '.join(str(pid) for pid in i['pids'])) if s and i['pids'] else 'Chưa có tiến trình')
        stats=s.stats if s else {}
        self.resources.setText('RSS  '+stats.get('rss','—')+'  ·  CPU  '+stats.get('cpu','—'))
        events=s.history if s else []
        self.count.setText(str(len(events)))
        stamp=(i.get('box_id'),len(events))
        if getattr(self,'stamp',None)!=stamp:
            self.stamp=stamp
            self.trail.clear()
            for event in events[:100]:
                action=TITLES[event['action']]
                line=('Lỗi: ' if event.get('error') else '')+action
                line+='\n'+event['at'][11:19]+' UTC   ·   '+str(event['ms'])+' ms'
                item=QListWidgetItem(line)
                item.setSizeHint(QSize(175,56))
                item.setData(Qt.UserRole,event)
                item.setToolTip('Enter · Xem chi tiết')
                self.trail.addItem(item)

    def details(self,item):
        e=item.data(Qt.UserRole)
        dlg=QDialog(self)
        dlg.setWindowTitle(TITLES[e['action']])
        v=QVBoxLayout(dlg)
        from json import dumps
        data=label(dumps(e,ensure_ascii=False,indent=2),'mono')
        data.setTextInteractionFlags(Qt.TextSelectableByMouse|Qt.TextSelectableByKeyboard)
        v.addWidget(data)
        if e.get('png'):
            img=QPixmap(str(self.home/'evidence'/e['box_id']/e['png']))
            shot=QLabel()
            if not img.isNull():
                shot.setPixmap(img.scaled(560,350,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            else:
                shot.setText('Không tìm thấy ảnh.')
            v.addWidget(shot)
        v.addWidget(button('Đóng',dlg.accept))
        dlg.exec_()

    def archive(self):
        s=self.selected
        if not s:
            return
        dialog=QMessageBox(self)
        dialog.setWindowTitle('Bằng chứng cục bộ')
        dialog.setTextFormat(Qt.PlainText)
        dialog.setText(str(s.archive))
        dialog.setInformativeText('Tệp actions.jsonl ghi lại các thao tác. Ảnh PNG và video MP4 chỉ lưu khi bạn yêu cầu. Xoá box sẽ không xoá bằng chứng.')
        dialog.setTextInteractionFlags(Qt.TextSelectableByMouse|Qt.TextSelectableByKeyboard)
        dialog.exec_()

    def confirm(self):
        s=self.selected
        if s and QMessageBox.question(self,'Xoá box?',
            f"Xoá box {s.box.id[:8]} và ghi chú cục bộ? Bằng chứng sẽ được giữ lại.",
            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            if s is self.selected:
                self.request('destroy')

    def closeEvent(self,ev):
        self.closing=True
        self.timer.stop()
        self.watch.stop()
        jobs=[s.executor.submit(s._execute,'stop',()) for s in self.rows.values()]
        errors=[]
        for job in jobs:
            try:
                result=job.result()
                if result[3]:
                    errors.append(result[3])
            except Exception as exc:
                errors.append(str(exc))
        try:
            self.fleet.close()
        except Exception as exc:
            errors.append(str(exc))
        for s in self.rows.values():
            s.executor.shutdown(wait=True)
        if errors:
            QMessageBox.warning(self,'Lỗi khi dừng tác vụ','\n'.join(errors))
        ev.accept()


def main():
    parser=argparse.ArgumentParser(description='Aether native cooperative application console')
    parser.add_argument('--verify',metavar='OUTPUT',type=Path,help='run the embedded UI walkthrough in offscreen mode')
    args=parser.parse_args()
    if args.verify:
        os.environ['QT_QPA_PLATFORM']='offscreen'
    elif not (os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY')):
        parser.error('Interactive Qt needs a graphical session. To verify headlessly: --verify OUTPUT')
    base=(args.verify if args.verify else Path(os.environ.get('XDG_STATE_HOME',Path.home()/'.local/state'))/'aether')
    base.mkdir(mode=0o700,parents=True,exist_ok=True)
    home=Path(tempfile.mkdtemp(prefix='run-',dir=base))
    app=QApplication(['Aether'])
    app.setStyle('Fusion')
    app.setFont(QFont('Inter',10))
    app.setStyleSheet(QSS)
    w=Console(home)
    w.show()
    if args.verify:
        from .verify import run
        try:
            run(w,app)
        finally:
            w.close()
        print(home)
        return 0
    return app.exec_()
