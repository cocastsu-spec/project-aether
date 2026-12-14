"""Trusted black-box panel + separate JSON-RPC client and private fixture byte reader.
Run against the selected Aether tree only; all outputs go to a new directory.
"""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import time
import traceback

HERE=Path(__file__).resolve().parent
ROOT=Path(sys.argv[1]).resolve()
OUT=Path(sys.argv[2]).resolve()
BASE='1234567890'*8
SUFFIX='suffix'
VN=' Tiếng Việt · Đà Nẵng'
AGENT=' MCP'
DIGEST=lambda d:hashlib.sha256(d).hexdigest()
os.umask(0o077)


def write(name, value):
    p=OUT/(name+'.json')
    temp=p.with_suffix('.part')
    temp.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    temp.rename(p)


def reader(name):
    return json.loads((OUT/(name+'.json')).read_text(encoding='utf-8'))


def ui(panel, server):
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtGui import QInputMethodEvent
    def await_ui(predicate, why):
        end=time.monotonic()+12
        while time.monotonic()<end:
            QApplication.processEvents()
            if predicate():
                return
            QTest.qWait(10)
        raise TimeoutError(why)
    def await_flag(name):
        await_ui(lambda:(OUT/(name+'.json')).exists(),name)
        return reader(name)
    def screenshot(name):
        QApplication.processEvents()
        if not panel.grab().save(str(OUT/(name+'.png'))):
            raise RuntimeError('No panel grab')
    def act(phase, input_text=None):
        await_ui(panel.note.isEnabled,phase+' available')
        if input_text is not None:
            panel.note.setFocus()
            if input_text.isascii():
                QTest.keyClicks(panel.note,input_text)
            else:
                event=QInputMethodEvent()
                event.setCommitString(input_text)
                QApplication.sendEvent(panel.note,event)
            if panel.note.text()!=input_text:
                raise AssertionError('outer note input did not match')
            target=panel.append
        else:
            target=panel.save
        await_ui(target.isEnabled,phase+' enabled')
        previous=panel.last.get('receipt',{}).get('op_id')
        QTest.mouseClick(target,Qt.LeftButton)
        pending=panel.receipt.text()
        await_ui(lambda:panel.last.get('receipt',{}).get('op_id') not in (None,previous),phase+' new receipt')
        receipt=panel.last['receipt']
        await_ui(lambda:panel.frame.get('last_receipt')==receipt,phase+' receipt in selected frame')
        capture(phase,pending)
    def capture(phase,pending=None):
        if panel.frame.get('box_id')!=editor['box_id'] or panel.frame['generation']!=editor['generation']:
            raise AssertionError('wrong selected editor')
        screenshot(phase)
        # Read bytes only from this test's broker-owned profile. No file tools for guests.
        home=server.root/editor['box_id']/'home'
        note=home/'work-note.txt'
        if note.is_symlink() or home.resolve().parent.parent != server.root:
            raise AssertionError('unexpected fixture path')
        raw=note.read_bytes() if note.exists() else None
        if raw is not None:
            (OUT/(phase+'-disk.txt')).write_bytes(raw)
        write(phase,dict(receipt=panel.frame.get('last_receipt'),frame=panel.frame,pending=pending,
                         file_sha256=DIGEST(raw) if raw is not None else None,
                         file_bytes=len(raw) if raw is not None else None))
        await_flag(phase+'-read')
    try:
        write('panel-open',{'broker_id':server.id})
        editor=await_flag('editor')
        await_ui(lambda:panel.frame.get('box_id')==editor['box_id'],'editor frame')
        act('01-input',BASE)
        act('02-first-save')
        act('03-suffix',SUFFIX)
        act('04-second-save')
        act('05-vietnamese',VN)
        act('06-vietnamese-save')
        await_ui(lambda:panel.frame.get('last_receipt',{}).get('op_id')=='mcp-tail','view external change')
        capture('07-external')
        act('08-final-save')
    except Exception:
        write('ui-error',{'error':traceback.format_exc()})
        screenshot('failure')
        raise


def run_peer():
    sys.path.insert(0,str(ROOT/'rc3-broker'))
    from control import serve
    summary=serve(show_panel=True,test_driver=ui)
    write('cleanup',summary)


def client():
    OUT.mkdir(mode=0o700,parents=True,exist_ok=False)
    (OUT/'tmp').mkdir(mode=0o700)
    (OUT/'xdg').mkdir(mode=0o700)
    verify=ROOT/'rc2-agent-api'/'verify.py'
    if not verify.is_file():
        verify=HERE.parent.parent/'rc2-agent-api'/'verify.py'
    if DIGEST(verify.read_bytes())!='25ad8452d162d9a2c2ed973a829d7487ef04d34046e76ffedaac91742321c715':
        raise ValueError('Unexpected external stdio test client')
    sys.path.insert(0,str(verify.parent))
    from verify import Client,ref
    source={str(p.relative_to(ROOT)):DIGEST(p.read_bytes()) for part in ('runtime','graphics','rc3-broker','rc2-scheduler','rc2-agent-api')
            for p in (ROOT/part).glob('*.py')}
    source['rc2-scheduler/rc1.json']=DIGEST((ROOT/'rc2-scheduler'/'rc1.json').read_bytes())
    write('source',source)
    write('reviewer',dict(acceptance=DIGEST(Path(__file__).read_bytes()),stdio_client=DIGEST(verify.read_bytes())))
    checks={}
    def check(name,test):
        checks[name]=bool(test)
        write('checks',checks)
    def wait(name):
        end=time.monotonic()+16
        while not (OUT/(name+'.json')).exists():
            if (OUT/'ui-error.json').exists():
                raise RuntimeError(reader('ui-error')['error'])
            if p.poll() is not None or time.monotonic()>end:
                raise RuntimeError('Panel stopped protecting '+name)
            time.sleep(.01)
        return reader(name)
    def read(phase,expected,stored,revision,dirty):
        q=wait(phase)
        row=c.call('observe',**editor)
        write(phase+'-agent',row)
        got=c.call('receipt',op_id=q['receipt']['op_id'])['receipt']
        check(phase+'_identity',ref(row)==ref(q['frame'])==editor and got==q['receipt'] and got['broker_id']==broker_id and got['source']==('mcp' if phase=='07-external' else 'panel'))
        check(phase+'_visible',row['text']==expected)
        check(phase+'_status',row.get('dirty') is dirty and row.get('saved_revision')==revision and
              row.get('status_text','').startswith('Unsaved changes' if dirty else 'Saved'))
        file=OUT/(phase+'-disk.txt')
        if stored is None:
            check(phase+'_bytes',not file.exists() and q['file_bytes'] is None)
        else:
            raw=(stored+'\n').encode()
            check(phase+'_bytes',file.exists() and file.read_bytes()==raw and q['file_sha256']==DIGEST(raw))
        if phase!='07-external':
            check(phase+'_pending','Pending' in q['pending'])
        write(phase+'-read',{'received':True})
        return row
    env={'LANG':'C.UTF-8','PATH':'/usr/bin:/bin','TMPDIR':str(OUT/'tmp'),'XDG_RUNTIME_DIR':str(OUT/'xdg'),
         'XDG_CACHE_HOME':str(OUT/'tmp'),'QT_QPA_PLATFORM':'offscreen'}
    with (OUT/'stderr.log').open('wb') as stderr:
        p=subprocess.Popen(['/usr/bin/python3','-I','-B',str(Path(__file__).resolve()),str(ROOT),str(OUT),'--operator'],
            env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,bufsize=0)
        try:
            c=Client(p)
            c.initialize()
            caps=c.call('capabilities')
            broker_id=wait('panel-open')['broker_id']
            check('scope',caps['broker_id']==broker_id and not caps['desktop'] and not caps['network'])
            editor=ref(c.call('provision',task='Kiểm tra ghi chú',op_id='primary'))
            write('editor',editor)
            read('01-input',BASE,None,0,True)
            read('02-first-save',BASE,BASE,1,False)
            x=read('03-suffix',BASE+SUFFIX,BASE,1,True)
            check('suffix_at_80',x['text'].find(SUFFIX)==80)
            read('04-second-save',BASE+SUFFIX,BASE+SUFFIX,2,False)
            read('05-vietnamese',BASE+SUFFIX+VN,BASE+SUFFIX,2,True)
            read('06-vietnamese-save',BASE+SUFFIX+VN,BASE+SUFFIX+VN,3,False)
            c.call('click',target='entry',op_id='mcp-focus',**editor)
            c.call('type',text=AGENT,op_id='mcp-tail',**editor)
            read('07-external',BASE+SUFFIX+VN+AGENT,BASE+SUFFIX+VN,3,True)
            read('08-final-save',BASE+SUFFIX+VN+AGENT,BASE+SUFFIX+VN+AGENT,4,False)
        finally:
            p.stdin.close()
            p.wait(timeout=25)
        final=wait('cleanup')
        check('cleanup',p.returncode==0 and final['transport']=='eof' and final['profiles']==0 and not final['cleanup_pending'] and not final['ledger']['active_entries'])
    check('source_unchanged',all(DIGEST((ROOT/k).read_bytes())==v for k,v in source.items()))
    report=dict(status='PASS_TEMPORARY_NOTE' if all(checks.values()) else 'FAIL',scope='cooperative Qt only; synthetic offscreen QTest and UTF-8 input event; private in-session disk read; no IME/window-manager/restart claim',
                suffix_at=x['text'].find(SUFFIX),checked=len(checks),failed=[n for n,ok in checks.items() if not ok],
                box_id=editor['box_id'],generation=editor['generation'],broker_id=broker_id)
    write('report',report)
    print(json.dumps(report))
    if report['failed']:
        raise SystemExit(1)


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[3]=='--operator':
        run_peer()
    elif len(sys.argv)==3:
        client()
    else:
        raise SystemExit('usage: acceptance.py AETHER_ROOT NEW_OUTPUT')
