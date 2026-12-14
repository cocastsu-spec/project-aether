"""Read-only independent replay over raw PNG/ROI files, callbacks and receipts."""
from pathlib import Path
from PIL import Image
import json,math,statistics,sys,hashlib,base64,zlib
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here/'Aether-Visual20-Linux/measure')]
import oracle,fastpng
sha=lambda b:hashlib.sha256(b).hexdigest()
def stats(a):
    a=sorted(a)
    return dict(n=len(a),median=statistics.median(a),p95=a[math.ceil(.95*len(a))-1],max=max(a),over20=sum(v>20 for v in a))
assert not sys.flags.optimize
cat=oracle.load(here/'Aether-Visual20-Linux/measure/golden')
audit={}
for group,dirs in [('A',['A1','A2']),('B',['B1','B2']),('ROI',['ROI']),('MERGED',['MERGED'])]:
    allrows=[];cold=[];mem=[];ps=[];boxes=set()
    for d in dirs:
        root=here/d;report=json.loads((root/'summary.json').read_text())
        assert not report['remaining'] and all(not x['profiles'] and not x['ledger']['active_entries'] for x in report['cleanup'])
        mem.append(report['memory'])
        for i,tr in enumerate(report['starts']):
            dd=root/str(i); g=tr['initial']
            cold.append(tr['cold_ms']);ps.append(tr['provision'])
            box=g['grant']['box_id'];assert box not in boxes;boxes.add(box)
            p=dd/'A-cold.png';image=Image.open(p);image.load()
            assert sha(p.read_bytes())==g['cold']['sha256'] and sha(image.crop((21,80,975,206)).tobytes())==g['cold']['identity']
            if group!='A':assert fastpng.FullRGB(p.read_bytes()).crop((0,0,1024,640)).tobytes()==image.tobytes()
            for line in (dd/'events.jsonl').read_text().splitlines():
                z=json.loads(line); t=z['t']; rc=z['receipt'];nr=z['next_receipt'];e=z['expected'];a=z['a']['op']
                p=dd/z['frame']['file']; assert sha(p.read_bytes())==z['frame']['sha256']
                assert box==rc['box_id']==nr['box_id']==e['box_id'] and rc['generation']==nr['generation']==e['generation'] and rc['sequence']<nr['sequence']
                assert t['t0']<=t['tx']<=rc['accepted_ns']<=rc['started_ns']<=z['events'][-1]['time_ns']<=rc['finished_ns']<=t['rx']<=t['frame_rx']<=t['verified_ready']<=t['next_tx']<=t['next_sent']<=t['next_rx']
                ev=z['next_events']
                assert t['next_tx']<=nr['accepted_ns']<=nr['started_ns']<=ev[0]['time_ns']<=ev[-1]['time_ns']<=nr['finished_ns']<=t['next_rx']
                if p.suffix=='.png':
                    oracle.receipt_check(rc,e);q=Image.open(p)
                    if group=='B':assert fastpng.FullRGB(p.read_bytes()).crop((0,0,1024,640)).tobytes()==q.tobytes()
                    assert sha(q.crop((21,80,975,206)).tobytes())==g['cold']['identity']
                    tok=oracle.pixels(q,(0,0),e,cat)
                else:
                    tok=oracle.verify(json.loads(p.read_text()),rc,e,cat)
                assert oracle.decide(tok)==z['next_command'] and [(x['kind'],x['widget']) for x in ev]==[(q,z['next_command']['target']) for q in ('press','release')]
                assert z['note_sha']==sha((z['next_state']['text']+'\n').encode())
                if a=='drag':assert z['events'][-1]['time_ns']-z['events'][0]['time_ns']>=120000000
                for field,dt in [('total',t['next_sent']-t['t0']),('next_app',ev[0]['time_ns']-t['t0']),('effect',t['next_sent']-z['events'][-1]['time_ns'])]:
                    assert z[field]==dt/1e6
                z['effect_to_app']=(ev[0]['time_ns']-z['events'][-1]['time_ns'])/1e6
                allrows.append(z)
    item=dict(cold_ms=cold,provision_ms=ps,boxes=len(boxes),memory_max={k:max(z[k] for z in mem) for k in mem[0]})
    for a in ('click','type','drag'):
        item[a]={k:stats([z[k] for z in allrows if z['a']['op']==a]) for k in ('total','effect','next_app','effect_to_app')}
    audit[group]=item
print(json.dumps(audit,indent=2))
