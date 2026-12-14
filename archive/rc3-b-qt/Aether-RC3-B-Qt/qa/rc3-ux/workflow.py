"""Independent reviewer: one external JSON-RPC client plus the real Qt panel."""
import hashlib
import json
import os
from pathlib import Path
import sys
import subprocess
import time

HERE=Path(__file__).resolve().parent
ROOT=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else HERE.parent.parent
sys.path.insert(0,str(ROOT/'rc2-agent-api'))
from verify import Client,ref

out=HERE/sys.argv[1]
out.mkdir(mode=0o700)
(out/'tmp').mkdir(mode=0o700)
(out/'run').mkdir(mode=0o700)
os.umask(0o077)
summ={}
checks={}

def mark(name,d):
    f=out/(name+'.json')
    t=f.with_suffix('.part')
    t.write_text(json.dumps(d, ensure_ascii=False, indent=2)+'\n')
    t.rename(f)


def wait(name):
    f=out/(name+'.json')
    error=out/'panel-error.json'
    end=time.monotonic()+17
    while not f.exists():
        if error.exists():
            raise RuntimeError(error.read_text())
        if p.poll() is not None or time.monotonic()>end:
            raise RuntimeError('Panel did not reach '+name)
        time.sleep(.015)
    return json.loads(f.read_text())


def check(name, condition):
    checks[name]=bool(condition)
    mark('checks',checks)


def witness(c):
    c.initialize()
    caps=c.call('capabilities')
    panel=wait('panel-ready')
    check('broker_matches',caps['broker_id']==panel['broker_id'])
    check('scope_is_not_desktop',not caps['browser'] and not caps['desktop'] and caps['isolation']=='offline')
    first=c.submit('provision',op_id='rc3-lens-a',task='Xem lại ghi chú độc lập — mẫu 1')
    second=c.submit('provision',op_id='rc3-lens-b',task='Xem lại ghi chú độc lập — mẫu 2')
    a,b=ref(c.done(first)),ref(c.done(second))
    mark('provisioned',{'a':a,'b':b})
    selected=wait('selected')
    check('box_id_generation_match',sorted([ref(row) for row in selected['rows']],key=str)==sorted([a,b],key=str) and ref(selected['frame'])==b and a!=b)
    check('long_tasks_have_accessible_identity', all(r['task'] in str(n) and r['box_id'] in str(n) for r,n in zip(selected['rows'],selected['names'])))
    mov=c.submit('drag',**a,op_id='rc3-slider',value=83,duration_ms=1850)
    mark('drag-started',{'a':a})
    entered=wait('entered')
    saved=wait('saved')
    move=c.done(mov)
    note=c.call('observe',**b)
    mark('events',{'drag':move,'note':note})
    check('keyboard_navigation',wait('focus-entry')['note_reachable'] and len(set(wait('tab-order')['order']))==6)
    check('ui_commit_seen_by_mcp',note['text']=='orchid' and note['save_clicks']==1)
    check('states_independent',move['text']=='' and move['slider']==83 and note['slider']==0)
    mt=[e['time_ns'] for e in move['events'] if e['kind']=='move' and e['widget']=='slider']
    kt=[e['time_ns'] for e in note['events'] if e['kind'] in ('input','key') and e['widget']=='entry']
    check('app_events_inside_peer_drag',len(mt)>=10 and len(kt)>=5 and min(mt)<min(kt)<max(kt)<max(mt))
    receipts=[]
    for op in (entered,saved):
        expected=op['last']['receipt']
        actual=c.call('receipt',op_id=expected['op_id'])['receipt']
        receipts.append(actual)
    check('ui_receipts_visible_over_stdio',all(r['source']=='panel' and ref(r)==b and r['state']=='OBSERVED' for r in receipts))
    c.call('click',op_id='rc3-focus',target='entry',**b)
    updated=c.call('type',**b,op_id='rc3-push',text='-MCP')
    check('MCP_update',updated['text']=='orchid-MCP')
    mark('mcp-updated',{'action':updated,'receipts':receipts})
    left=wait('slider-visible')
    right=wait('editor-visible')
    check('panel_selection_tracks_both',ref(left['frame'])==a and ref(right['frame'])==b)
    captures=[c.capture(a,out/'mcp-slider.png'),c.capture(b,out/'mcp-editor.png')]
    mark('mcp-frames',captures)
    wait('retire-now')
    after=wait('late')
    check('reset_target_on_switch',after['target']!=100)
    check('disable_blank_append',not wait('empty-input')['enabled'])
    check('pending_receipt_visible', all(any('Pending' in (f['label'] or '') for f in wait(stage)['fields']) for stage in ('03-busy','06c-moving')))
    check('small_viewport',wait('06-minimum')['height']<=565 and wait('06-minimum')['width']<=870)
    app_after=after['frame']
    after_update=c.call('observe', **a)
    check('late_result_not_applied_to_B',ref(app_after)==b and app_after['last_receipt']['op_id']=='rc3-push' and after_update['slider']==100)
    check('blank_did_not_mutate',c.call('observe', **b)['text']=='orchid-MCP')
    stale={**a,'generation':a['generation']-1}
    c.call('destroy','stale_generation',op_id='rc3-stale',**stale)
    check('stale_ref_did_not_retire_A',len(c.call('list')['boxes'])==2)
    old=c.call('destroy',op_id='rc3-retire',**a)
    mark('retired',old)
    survivor=wait('survivor-visible')
    check('no_leaked_draft',survivor['draft']=='')
    check('survivor_remains_usable',c.call('observe',**b)['text']=='orchid-MCP')
    mark('all-gone',c.call('destroy',op_id='rc3-retire-last',**b))
    gone=wait('done')
    check('no_phantom_controls',not gone['note_enabled'] and not gone['append_enabled'] and not gone['frame'])


source={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
        for part in ['rc3-broker','graphics','runtime','rc2-agent-api','rc2-scheduler'] for p in (ROOT/part).glob('*.py')}
mark('source',source)
with (out/'stderr.log').open('wb') as stderr:
    p=subprocess.Popen(['/usr/bin/python3','-I','-B',str(HERE/'panel_probe.py'),str(out),str(ROOT)],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,bufsize=0,
        env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','XDG_CACHE_HOME':str(out/'tmp'),
             'TMPDIR':str(out/'tmp'),'XDG_RUNTIME_DIR':str(out/'run'),'QT_QPA_PLATFORM':'offscreen'})
    try:
        witness(Client(p))
    finally:
        p.stdin.close()
        p.wait(timeout=25)
    final=wait('cleanup')
    check('clean_eof',p.returncode==0 and final['transport']=='eof' and not final['profiles'] and not final['cleanup_pending'] and not final['ledger']['active_entries'])
    check('source_unchanged',all(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==stamp for path,stamp in source.items()))
    print(json.dumps(checks))
    if not all(checks.values()):
        raise SystemExit(1)
