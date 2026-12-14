"""Own disposable note. Test one long pre-existing line then append a suffix."""
from pathlib import Path
import sys,hashlib,json,os
HERE=Path(__file__).resolve().parent
src=HERE/'snapshot'/'rc3-broker'
sys.path.insert(0,str(src))
from broker import Broker
out=Path(sys.argv[1]).resolve()
out.mkdir(mode=0o700,exist_ok=False)
r={'source':hashlib.sha256((src/'broker.py').read_bytes()).hexdigest()}
b=Broker(out/'live')
panel,agent=b.pair()
try:
    box=agent.call('provision',task='Apricot | A',op_id='begin')[0]
    ref={k:box[k] for k in ('box_id','generation')}
    r['ref']=ref
    expected=''
    for i,part in enumerate(['a01a02a03a04a05a06a07a08a09','a10','suffix'],1):
        expected+=part
        edit=panel.call('append',op_id='edit'+str(i),text=part,**ref)[0]
        saved=agent.call('click',op_id='save'+str(i),target='button',**ref)[0]
        seen=panel.call('observe',**ref)[0]
        file=out/'live'/ref['box_id']/'home'/'work-note.txt'
        d,raw=panel.call('capture',**ref)
        (out/f'after-{i}.png').write_bytes(raw)
        r.setdefault('steps',[]).append(dict(part=part,expected=expected,actual=edit['text'],
          observed=seen['text'],saved_text=saved['text'],saved_file=file.read_text().rstrip('\n'),
          save_count=seen['save_clicks'],edit_receipt=edit['receipt'],save_receipt=saved['receipt'],
          screenshot_sha256=d['sha256']))
    r['match']=all(s['expected']==s['actual']==s['saved_file']==s['observed']==s['saved_text'] for s in r['steps'])
    agent.call('destroy',op_id='destroy',**ref)
finally:
    result=b.close()
    r['clean']=not (out/'live').exists() and not result['profiles'] and not result['ledger']['active_entries'] and not result['cleanup_pending']
    (out/'repro.json').write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps(r))
if not r['match'] or not r['clean']:sys.exit(1)
