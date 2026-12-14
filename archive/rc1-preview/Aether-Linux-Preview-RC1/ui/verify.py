"""Headless slot, keyboard and image checks through actual console controls."""
import hashlib
import json
from pathlib import Path
import time

from PyQt5.QtCore import QTimer, Qt, QPoint
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QDialog, QMessageBox


def run(w, app):
    def await_ui(predicate, desc):
        end=time.monotonic()+20
        while time.monotonic()<end:
            app.processEvents()
            if predicate():
                return
            QTest.qWait(10)
        raise AssertionError(desc)

    def done(s):
        await_ui(lambda: s.pending is None,'pending: '+s.op)
        assert not s.error, s.error

    def grab(name):
        app.processEvents()
        assert w.grab().save(str(w.home/name))

    def new(owner,task):
        blank=[]
        def provision():
            popup=app.activeModalWidget()
            if not isinstance(popup,QDialog):
                return
            blank.append(not popup.ok.isEnabled())
            popup.owner.setText(owner)
            popup.task.setText(task)
            QTest.mouseClick(popup.ok,Qt.LeftButton)
        QTimer.singleShot(15,provision)
        QTest.mouseClick(w.add,Qt.LeftButton)
        assert blank==[True]
        s=w.selected
        assert s and s.box.owner==owner
        return s

    def click(control):
        assert control.isEnabled(),control.text()
        QTest.mouseClick(control,Qt.LeftButton)

    def remove(s):
        def accept():
            modal=app.activeModalWidget()
            QTest.mouseClick(modal.button(QMessageBox.Yes),Qt.LeftButton)
        QTimer.singleShot(20,accept)
        click(w.erase)
        await_ui(lambda:s.box.id not in w.rows, 'box removal')
        assert not s.box.path.exists()

    app.processEvents()
    w.watch.stop()  # deterministic screenshots, still polls real worker results
    assert not w.shot.isEnabled() and not w.note.isEnabled()
    grab('empty.png')
    a=new('Linh','Kiểm tra ghi chú')
    b=new('Quân','Đối chiếu đơn hàng')
    done(a)
    done(b)
    assert a.info['pids'] and b.info['pids'] and set(a.info['pids']).isdisjoint(b.info['pids'])
    assert a.info['backend']==b.info['backend']=='qt-offscreen'
    assert a.info['capabilities']['isolation']==b.info['capabilities']['isolation']=='offline'
    assert not a.info['capabilities']['desktop']
    assert a.frame!=b.frame and a.frame and b.frame
    w.note.setText('Dòng ghi chú riêng cho Quân')
    QTest.keyClick(w.note, Qt.Key_Return)
    done(b)
    assert (b.box.path/'home'/'work-note.txt').read_text()=='Dòng ghi chú riêng cho Quân\n'
    assert not (a.box.path/'home'/'work-note.txt').exists()
    w.list.setCurrentItem(a.item)
    click(w.record)
    done(a)
    assert a.recording and not b.recording and not w.lifecycle.isEnabled()
    w.note.setText('Kiểm tra chữ tiếng Việt')
    click(w.commit)
    done(a)
    assert (a.box.path/'home'/'work-note.txt').read_text()=='Kiểm tra chữ tiếng Việt\n'
    r=w.preview.target()
    def point(x,y):
        return QPoint(r.x()+round(x*r.width()/800),r.y()+round(y*r.height()/500))
    QTest.mousePress(w.preview,Qt.LeftButton,pos=point(46,365))
    QTest.mouseRelease(w.preview,Qt.LeftButton,pos=point(570,365))
    done(a)
    assert a.worker.state()['slider']>50 and b.worker.state()['slider']==0
    click(w.record)
    done(a)
    assert not a.recording and a.history[0]['frames'] >= 2
    video=a.archive/a.history[0]['mp4']
    assert video.stat().st_size > 0 and a.history[0]['sha256']==hashlib.sha256(video.read_bytes()).hexdigest()
    assert not list(b.archive.glob('*.mp4'))
    click(w.shot)
    done(a)
    pinned=a.history[0]
    capture=a.archive/pinned['png']
    assert pinned['box_id']==a.box.id and pinned['task']==a.info['task']
    assert hashlib.sha256(capture.read_bytes()).hexdigest()==pinned['sha256']
    click(w.lifecycle)
    done(a)
    assert a.info['state']=='paused' and not w.note.isEnabled()
    assert b.box.state=='running'
    click(w.lifecycle)
    done(a)
    assert w.note.isEnabled()
    w.poll()
    done(a)
    done(b)
    grab('console.png')
    ids=[a.info,b.info]
    click(w.stop)
    done(a)
    assert not a.info['pids'] and a.info['state']=='stopped'
    click(w.lifecycle)
    done(a)
    assert a.info['generation']==2
    remove(a)
    assert capture.exists() and video.exists()
    assert w.selected is b
    click(w.shot)
    done(b)
    assert b.history[0]['box_id']==b.box.id
    remove(b)
    assert not w.fleet.list()
    (w.home/'report.json').write_text(json.dumps({
        'scope':'Real Qt application surfaces. No full desktop or browser tested.',
        'backend':app.platformName(), 'assertions':'passed', 'boxes_before_cleanup':ids,
        'checks':['empty state','required fields','two distinct supervised apps','offline profile',
                  'Vietnamese note via Enter and button','per-box file contents','mapped drag',
                  'opt-in recording and per-box MP4 digest','capture identity + digest','pause + peer survival','resume','stop','restart generation',
                  'confirmed destruction','remaining box capture','destroy all profiles'],
        'remaining_boxes':len(w.fleet.list())
    },indent=2,ensure_ascii=False))
