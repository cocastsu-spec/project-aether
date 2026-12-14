"""Narrow edge cases for the optimized Qt fixture; no network or host control."""
from pathlib import Path
import sys,os,time,tempfile,hashlib,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'candidate'/'rc3-broker'))
from broker import Broker
def check(v):
    if not v: raise RuntimeError("missing assertion")
with tempfile.TemporaryDirectory(dir=root/'runs') as tmp:
    broker=Broker(Path(tmp)/'profiles')
    try:
        panel,client=broker.pair()
        setup,_=client.call('provision',op_id='boot',task='Test / gesture limits')
        ref={k:setup[k] for k in ('box_id','generation')}
        actor=broker._actors[ref['box_id']]
        t0=time.monotonic_ns()
        d,_=client.call('drag',**ref,op_id='two_seconds',duration_ms=2000,value=100)
        e=d['events']
        check(e[0]['kind']=='press' and e[-1]['kind']=='release' and d['slider']==100)
        moves=[a for a in e if a['kind']=='move' and a['buttons']&1]
        check(len(e)==122 and len(moves)==120)
        check(e[-1]['time_ns']-e[0]['time_ns']>=2_000_000_000)
        check(e[0]['x']<moves[0]['x']<moves[-1]['x'] and len({a['x'] for a in moves})==120)
        check(e[-1]['x']==moves[-1]['x'])
        text='a'*100+'ø'+'á'*12
        d,_=panel.call('append',**ref,op_id='append-0',text=text)
        check(d['text']==text and d['dirty'] and len(d['events'])==128)
        history=actor.app.state()['events']
        check(len(history)>128 and history[-128:]==d['events'] and history[-128:]==actor.app.state(history=128)['events'])
        check(actor.app.state(history=0)['events']==[])
        for bad in (-1,4097,True,'128'):
            try: actor.app.state(history=bad)
            except ValueError: pass
            else: raise RuntimeError('invalid history limit accepted')
        d,_=client.call('click',**ref,op_id='save-1',target='button')
        check(d['save_clicks']==1 and not d['dirty'])
        body=(actor.box.path/'home'/'work-note.txt').read_bytes()
        check(body==(text+'\n').encode())
        reprobe=dict(status='PASS_EDGE_QT_ONLY',source_manifest=hashlib.sha256((root/'candidate'/'SOURCE.sha256').read_bytes()).hexdigest(),
            drag_events_on_public_channel=len(e),held_ms=(e[-1]['time_ns']-e[0]['time_ns'])/1e6,unique_motion_points=len(set(a['x'] for a in moves)),
            full_event_history=len(history),latest_128_identical=True,empty_tail=True,invalid_limits_denied=4,saved_utf8_bytes=len(body))
    finally:
        cleanup=broker.close()
    check(not cleanup['profiles'] and not cleanup['ledger']['active_entries'])
    reprobe['cleanup']=cleanup
print(json.dumps(reprobe,indent=2))
