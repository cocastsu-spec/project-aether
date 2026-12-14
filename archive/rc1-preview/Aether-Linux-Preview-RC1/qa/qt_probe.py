"""Cooperative Qt QA fixture; real widget event observations, no input injection."""
import hashlib
import json
import os
from pathlib import Path
import time

from PyQt5.QtCore import QEvent, QObject, Qt
from PyQt5.QtWidgets import (QFrame, QLabel, QLineEdit, QPushButton, QSlider,
                             QStyle, QStyleOptionSlider, QWidget)


def tint(data):
    return '#' + hashlib.sha256(data.encode()).hexdigest()[:6]


class ProbeSlider(QSlider):
    def grip(self):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        rect = self.style().subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderHandle, self)
        point = self.mapTo(self.window(), rect.center())
        return [point.x(), point.y()]


class Observe(QObject):
    TYPES = {QEvent.MouseButtonPress: 'down', QEvent.MouseButtonRelease: 'up',
             QEvent.MouseMove: 'move', QEvent.KeyPress: 'key'}

    def __init__(self, root, sink):
        super().__init__(root)
        self.sink = sink

    def eventFilter(self, obj, ev):
        kind = self.TYPES.get(ev.type())
        if kind and obj.objectName() in ('entry','button','slider'):
            details = ({'key':ev.key(),'value':ev.text()} if kind=='key'
                       else {'x':ev.x(), 'y':ev.y(), 'buttons':int(ev.buttons())})
            self.sink(kind, widget=obj.objectName(), **details)
        return False


def create(width, height, box_id, task):
    root = QWidget()
    root.resize(width,height)
    root.setWindowTitle('Aether QA · ' + str(task))
    root.setObjectName('probe')
    root.setStyleSheet("""
    QWidget#probe { background: #16253b; }
    QLabel { background:transparent; color:#eff5ff; font-family: 'DejaVu Sans'; font-size:16px; }
    QLabel#hint { color:#adc5df; font-size:14px }
    QLabel#title { font-size:26px; font-weight:bold; }
    QLineEdit { color:#13253f; background:#edf5ff; border:2px solid #829abc;
                border-radius:6px; padding:8px; font-family: 'DejaVu Sans Mono'; font-size:18px; }
    QLineEdit:focus { border:3px solid #4bd7c3; }
    QPushButton { background:#8bebd2; color:#122d3c; border:1px solid #71d8be;
                  border-radius:6px; font-size:16px; font-weight:bold; }
    QPushButton:pressed { background:#31af98; }
    """)
    log = (Path.home() / 'probe-events.jsonl').open('x', encoding='utf-8', buffering=1)
    def label(x,y,w,h,text,name='label'):
        child = QLabel(text,root)
        child.setGeometry(x,y,w,h)
        child.setObjectName(name)
        return child
    tag, dynamic = QFrame(root),QFrame(root)
    tag.setGeometry(20,20,36,36)
    dynamic.setGeometry(68,20,36,36)
    tag.setStyleSheet('background:' + tint(str(box_id) + '/' + str(task)))
    label(124,16,width-140,48,'AETHER  /  ' + str(task),'title')
    label(20,75,width-40,32,'Computer   ' + str(box_id),'hint')
    label(20,127,width-40,32,'Type into this field while another computer is dragging.')
    entry = QLineEdit(root)
    entry.setObjectName('entry')
    entry.setGeometry(20,170,width-230,56)
    button = QPushButton('Click here',root)
    button.setObjectName('button')
    button.setGeometry(width-190,170,170,56)
    label(20,250,width-40,32,'Drag the handle. Other windows must remain responsive.')
    slider = ProbeSlider(Qt.Horizontal,root)
    slider.setObjectName('slider')
    slider.setGeometry(20,300,width-40,50)
    slider.setRange(0,100)
    slider.setValue(20)
    summary = label(20,372,width-40,36,'')
    label(20,430,width-40,32,'Two markers: box identity and current control state.','hint')
    clicks = 0
    def render():
        dynamic.setStyleSheet('background:' +
                              tint(f'{entry.text()}:{clicks}:{slider.value()}'))
        button.setText('Clicks: ' + str(clicks))
        summary.setText(f'Field length: {len(entry.text())}     ·     Clicks: {clicks}     ·     Slider: {slider.value()}')
    def record(kind, **kwargs):
        event = dict(t=time.monotonic_ns(),box=str(box_id),task=str(task),pid=os.getpid(),
                     kind=kind,text=entry.text(),clicks=clicks,slider=slider.value(),
                     grip=slider.grip(),**kwargs)
        log.write(json.dumps(event,separators=(',',':'))+'\n')
    def on_click():
        nonlocal clicks
        clicks += 1
        render()
        record('clicked')
    def on_edit(_):
        render()
        record('edited')
    def on_slide(_):
        render()
        record('slid')
    root.probeObserver = Observe(root,record)
    for item in (entry,button,slider):
        item.installEventFilter(root.probeObserver)
    button.clicked.connect(on_click)
    entry.textChanged.connect(on_edit)
    slider.valueChanged.connect(on_slide)
    render()
    # Inspect only the QA supervisor's synthetic canaries, never external data.
    proof=Path.home()/'probe-input.json'
    if proof.is_file():
        cfg=json.loads(proof.read_text())
        posture=dict(
            home_write=False,
            home_read=cfg.get('identity')==box_id,
            supervisor_canary_visible=Path(cfg['canary']).is_file(),
            peer_canary_visible=Path(cfg['peer']).is_file(),
            supervisor_env_visible='AETHER_QA_SENTINEL' in os.environ,
            no_ambient_display=not any(os.environ.get(k) for k in ('DISPLAY','WAYLAND_DISPLAY')),
            namespaces={k:os.readlink('/proc/self/ns/'+k) for k in ('pid','mnt','ipc','net','uts','user')},
            uid=os.geteuid(), gid=os.getegid())
        own=Path.home()/'probe-output.txt'
        own.write_text(str(box_id))
        posture['home_write']=own.read_text()==str(box_id)
        record('posture',**posture)
    record('ready')
    return root
