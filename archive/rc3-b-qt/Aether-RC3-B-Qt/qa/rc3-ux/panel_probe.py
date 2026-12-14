"""Independent QtTest instrumentation only. No changes to broker objects or code."""
from __future__ import annotations
from pathlib import Path
import json
import sys
import threading
import time
import traceback
from PyQt5.QtWidgets import QApplication, QWidget, QLabel, QLineEdit, QPushButton, QSlider, QListWidget
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest

run = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(Path(sys.argv[2]).resolve()/'rc3-broker'))
from control import serve


def mark(name, payload):
    f=run/(name+'.json')
    tmp=f.with_suffix('.part')
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2)+'\n')
    tmp.rename(f)


def await_true(predicate, why, timeout=12):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        QApplication.processEvents()
        if predicate():
            return
        QTest.qWait(10)
    raise TimeoutError(why)


def wait_mark(name):
    f=run/(name+'.json')
    await_true(f.is_file, name)
    return json.loads(f.read_text())


def review(panel, server):
    app=QApplication.instance()
    widgets=(QLineEdit,QPushButton,QSlider,QListWidget)
    def snap(name):
        app.processEvents()
        assert panel.grab().save(str(run/(name+'.png')))
        fields=[]
        for w in panel.findChildren(QWidget):
            if not isinstance(w,widgets+(QLabel,)) or not w.isVisible():
                continue
            fields.append({'class':type(w).__name__,'name':w.objectName(),'accessible':w.accessibleName(),
                           'label':(w.text() if hasattr(w,'text') else None),'enabled':w.isEnabled(),
                           'tooltip':w.toolTip(),'focus':int(w.focusPolicy()),'placeholder':w.placeholderText() if isinstance(w,QLineEdit) else None,
                           'w':w.width(),'h':w.height()})
        mark(name,{'width':panel.width(),'height':panel.height(),'fields':fields})
    def rows():
        return [panel.boxes.item(i).data(Qt.UserRole) for i in range(panel.boxes.count())]
    def select(uid):
        i=next(i for i,r in enumerate(rows()) if r['box_id']==uid)
        if panel.boxes.currentRow()!=i:
            panel.boxes.setFocus()
            QTest.keyClick(panel.boxes,Qt.Key_Home)
            for _ in range(i):
                QTest.keyClick(panel.boxes,Qt.Key_Down)
        await_true(lambda: (panel.frame or {}).get('box_id')==uid and panel.boxes.currentRow()==i,'select '+uid)
    try:
        QTest.qWait(250)
        snap('01-empty')
        mark('panel-ready',{'broker_id':server.id})
        config=wait_mark('provisioned')
        a,b=config['a']['box_id'], config['b']['box_id']
        await_true(lambda:len(rows())==2,'two boxes')
        select(b)
        await_true(panel.note.isEnabled,'Can append')
        mark('selected',{'rows':rows(),'frame':panel.frame,
             'names':[panel.boxes.item(i).data(Qt.AccessibleTextRole) for i in range(panel.boxes.count())]})
        snap('02-editor')
        panel.boxes.setFocus()
        QTest.keyClick(panel.boxes, Qt.Key_Tab)
        first=app.focusWidget()
        mark('focus-entry', {'first':first.accessibleName(), 'note_reachable':first is panel.note})
        wait_mark('drag-started')
        QTest.qWait(290)
        panel.note.setFocus()
        QTest.keyClicks(panel.note, 'orchid')
        await_true(panel.append.isEnabled,'append enabled',1)
        tab=[]
        for _ in range(6):
            QTest.keyClick(app.focusWidget(),Qt.Key_Tab)
            active=app.focusWidget()
            tab.append(active.accessibleName() or active.text())
        mark('tab-order',{'order':tab})
        panel.append.setFocus()
        QTest.keyClick(panel.append,Qt.Key_Space)
        snap('03-busy')
        await_true(lambda: (panel.last or {}).get('receipt',{}).get('action')=='append','panel type')
        mark('entered',{'last':panel.last,'receipt_label':panel.receipt.text()})
        await_true(panel.save.isEnabled,'Save enabled')
        panel.save.setFocus()
        QTest.keyClick(panel.save,Qt.Key_Space)
        await_true(lambda: (panel.last or {}).get('receipt',{}).get('action')=='click','panel save')
        mark('saved',{'last':panel.last})
        wait_mark('mcp-updated')
        QTest.qWait(950)
        select(a)
        QTest.qWait(450)
        snap('04-slider')
        mark('slider-visible',{'rows':rows(),'frame':panel.frame})
        select(b)
        QTest.qWait(750)
        snap('05-editor')
        mark('editor-visible',{'frame':panel.frame,'last':panel.last})
        size=panel.size()
        minimum=panel.minimumSizeHint().expandedTo(panel.minimumSize())
        panel.resize(870,565)
        QTest.qWait(750)
        snap('06-minimum')
        panel.resize(size)
        # Empty input must fail visibly or be disabled, never mutate on Enter.
        blank_enabled=panel.append.isEnabled()
        panel.note.setFocus()
        QTest.keyClick(panel.note,Qt.Key_Return)
        QTest.qWait(450)
        snap('06b-blank')
        mark('empty-input',{'enabled':blank_enabled,'label':panel.receipt.text(),'last':panel.last})
        select(a)
        panel.slider.setFocus()
        QTest.keyClick(panel.slider, Qt.Key_End)
        panel.move.setFocus()
        QTest.keyClick(panel.move,Qt.Key_Space)
        QTest.qWait(180)
        snap('06c-moving')
        select(b)
        QTest.qWait(1450)
        snap('06d-late-result')
        mark('late',{'frame':panel.frame,'title':panel.title.text(),'receipt_label':panel.receipt.text(),
                     'target':panel.slider.value()})
        select(a)
        panel.note.setFocus()
        QTest.keyClicks(panel.note,'pending')
        mark('retire-now',{'before':rows(),'draft':panel.note.text()})
        wait_mark('retired')
        await_true(lambda:len(rows())==1 and rows()[0]['box_id']==b,'one survivor')
        QTest.qWait(500)
        snap('07-survivor')
        mark('survivor-visible',{'after':rows(),'frame':panel.frame,'draft':panel.note.text(),
                                 'append_enabled':panel.append.isEnabled()})
        wait_mark('all-gone')
        await_true(lambda:not rows(),'gone')
        QTest.qWait(200)
        snap('08-after')
        mark('done',{'frame':panel.frame,'note_enabled':panel.note.isEnabled(),
                     'append_enabled':panel.append.isEnabled()})
        return
    except Exception:
        mark('panel-error',{'trace':traceback.format_exc()})
        snap('error')
        raise


if __name__=='__main__':
    result=serve(show_panel=True,test_driver=review)
    mark('cleanup',result)
