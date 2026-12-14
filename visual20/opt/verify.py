"""Recheck all saved pixel evidence without starting browsers, apps, or a broker."""
from pathlib import Path
import base64,copy,hashlib,json,sys,zlib
from PyQt5.QtGui import QImage
here=Path(__file__).resolve().parent; run=here/'runs'
sys.path.insert(0,str(here))
from pixel_client import REGIONS,sha,need
def read(p):return json.loads(p.read_bytes())
def checked(folder,name):
    for line in (folder/name).read_text().splitlines():
        h,f=line.split('  ')
        p=(folder/f).resolve()
        need(p.is_relative_to(folder) and sha(p.read_bytes())==h,'checksum')
    return sha((folder/name).read_bytes())
def crop(p,xy):
    im=QImage.fromData(p.read_bytes(),'PNG')
    need((im.width(),im.height())==(1024,640),'full shape')
    c=im.copy(*xy).convertToFormat(QImage.Format_RGBA8888)
    return c.constBits().asstring(xy[2]*xy[3]*4)
def clean(d):need(not d['profiles'] and not d['cleanup_pending'] and not d['ledger']['active_entries'],'leak')
def audit(frame,rc,ref,sample,op,revision,started,arrived,rect,expected):
    need(rc['state']=='OBSERVED' and rc['op_id']==op and rc['source']=='mcp','receipt')
    for k in ['action','op_id','broker_id','sequence','box_id','generation']:
        need(frame[k]==rc[k] and (k not in ref or rc[k]==ref[k]),'binding')
    need(frame['saved_revision']==revision and frame['rect']==list(rect) and frame['size']==[1024,640],'layout')
    need(frame['format']=='RGBA8888' and frame['codec']=='zlib-1','format')
    need(started<=rc['accepted_ns']<=rc['started_ns']<=sample[0]<=frame['rendered_ns']<=sample[1]<=sample[2]<=rc['finished_ns']<=arrived,'time')
    meta={k:v for k,v in frame.items() if k not in ("data","binding_sha256")}
    need(sha(json.dumps(meta,sort_keys=True,separators=(",",":")).encode("ascii"))==frame["binding_sha256"],"metadata")
    dec=zlib.decompressobj()
    raw=dec.decompress(base64.b64decode(frame['data'],validate=True),len(expected)+1)
    need(dec.eof and not dec.unused_data and not dec.unconsumed_tail and raw==expected,'pixel payload')
    need(sha(raw)==frame['sha256'],'pixel digest')
pins={x:checked(here/x,'SOURCE.sha256') for x in ('baseline','candidate')}
base=run/'integration1';demo=run/'demo1'
for build in pins:
    summary=read(base/f'{build}-report.json');clean(summary['cleanup'])
    need(summary['pin']==pins[build] and not any(summary['children']),'pin')
    if build=='candidate':need(summary['foreign_denials']==6 and summary['no_capture_denials']==3,'permission')
count=0;chains=0
s=read(demo/'summary.json');clean(s['cleanup']);need(s['manifest']==pins['candidate'],'demo build')
for seat in 'ABC':
    expected_bytes=('Qt '+seat+' Đã lưu\n').encode()
    for build in pins:
        need((base/f'{build}-{seat}.txt').read_bytes()==expected_bytes== (base/f'baseline-{seat}.txt').read_bytes(),'saved')
    need(s['files'][seat]==sha(expected_bytes),'demo file')
    rows=read(base/f'candidate-{seat}.json')
    need(len(rows['rows'])==7 and rows['seat']==seat,'row count')
    expected={};prev=-1
    for ident,revision,row in zip(('focus','first','save','drag','focus2','unicode','save2'),(0,0,1,1,1,1,2),rows['rows']):
        rc=row['receipt'];need(row['op_id']==ident and rc['sequence']>prev,'freshness');prev=rc['sequence']
        target='button' if ident.startswith('save') else 'entry' if ident.startswith('focus') else None
        rect=REGIONS[rc['action'],target]
        trusted=crop(base/f'baseline-{seat}-{ident}.png',rect);expected[ident]=trusted
        png=base/f'candidate-{seat}-{ident}.png'
        need(crop(png,rect)==trusted and sha(png.read_bytes())==row['full_sha256'],'golden/live')
        audit(row['visual'],rc,rows['ref'],row['sample'],ident,revision,row['sent'],row['received'],rect,trusted)
        need('stale_replay' in row['rejects'] and (ident!='save' or len(row['rejects'])==14),'negative')
        count+=1
    test=read(demo/f'{seat}.json');log=test['log']
    need([r['label'] for r in log]==['first','save','drag','focus2','unicode','save2','finish'],'chain')
    for a,b in zip(log,log[1:]):
        if a['label']=='focus2':continue
        rev={'first':0,'save':1,'drag':1,'unicode':1,'save2':2}[a['label']]
        rc=a['receipt'];f=a['visual'];rect=REGIONS[rc['action'],'button' if a['label'].startswith('save') else None]
        audit(f,rc,test['ref'],a['sample'],rc['op_id'],rev,a['start_ns'],a['received_ns'],rect,expected[a['label']])
        need(a['start_ns']<=a['sent_ns']<=a['received_ns']<=a['verified_ns']<=b['start_ns']<=b['sent_ns']<=b['receipt']['accepted_ns'],'dependency timing')
        need(b['receipt']['op_id']==b['label']+'-'+f['binding_sha256'][:20] and b['receipt']['state']=='OBSERVED','dependent operation')
        need((b['sent_ns']-a['start_ns'])/1e6==a['next_command_flushed_ms'],'end')
        chains+=1
f=read(run/'fault-visual.json');clean(f['cleanup'])
need(f['manifest']==pins['candidate'] and f['fault']['exit_code']==73 and f['fault']['outcome']['receipt']['state']=='UNKNOWN' and
     'visual' not in f['fault']['outcome'] and f['fault']['blocked']['error']=='quarantined' and set(f['peers'])==set('AC'),'failure')
for mode in ['control','fault']:
    checked(run/mode,'SHA256SUMS')
    d=read(run/mode/'report.json');clean(d['final'])
    need(d['status']=='PASS_SCRIPTED_QT_ONLY' and d['source_manifest']==pins['candidate'] and d['all_six_tracked_leaders_retired'],'regression')
need(count==21 and chains==15,'missing rows')
print(json.dumps(dict(status='PASS_OFFLINE_QT_ONLY',pins=pins,exact_reference_and_fresh_png=count,dependent_writes=chains,
                      scoped_rejections=9,visual_exit='UNKNOWN_NO_FRAME',legacy_regressions=2),indent=2))
