"""Read-only release checks for independent clock comparisons and cross-box isolation."""
import csv,io,sys,hashlib,copy
from pathlib import Path
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parent))
from protocol import read,sha,check,S,NAMES,json
PIN='46d97e82f56d11f2fd6da2626d7860a050863e209921c2e2fb16850049f9cb1e'
def single(xs):
    x=list(xs);check(len(x)==1,'missing or duplicate evidence');return x[0]
def reference(t,data):
    t0=datetime.strptime(data['utc'],'%Y-%m-%d %H:%M').replace(tzinfo=timezone.utc)
    result=[]
    for m in (0,data['minutes']):
        u=t0+timedelta(minutes=m)
        local=u.astimezone(ZoneInfo(NAMES[t]))
        iso=local.isoformat(' ',timespec='minutes');fmt=iso[:16]+' '+iso[16:]
        result.append([u.strftime('%Y-%m-%d %H:%M'),NAMES[t],fmt])
    return result
def glyphs(im):
    blocks=[im.crop((x+5,144,x+297,186)).tobytes() for x in (36,360,684)]
    check(len(set(blocks))==1,'mismatched input, clipboard and paste glyphs')
    return sha(blocks[0])
def events(t,bid,plan,worker,rows,tape):
    own=plan['utc']
    by=lambda k:[q for q in rows if q['kind']==k]
    initial=single(by('Ready'));check(initial['platform']=='offscreen' and initial['owner']=='operator-'+t and initial['zone']==NAMES[t] and not initial['actual'],'initial clipboard or platform')
    check(all(r['box']==bid and own.startswith(r['src']) and r['dst'] in ('',own) and r['clipboard'] in ('',own) and r.get('actual') in (None,'',own) for r in rows),'crossed scope or text')
    check(all(a['ns']<=b['ns'] for a,b in zip(rows,rows[1:])),'nonmonotonic event')
    sequence=['entry','destination','slider','button','export','entry']
    check([a['widget'] for a in by('FocusIn')]==sequence,'wrong focus order')
    check([(a['old'],a['new']) for a in by('FocusChanged')]==list(zip([None]+sequence,sequence+[None])),'focus ownership')
    check([a['widget'] for a in by('MouseButtonPress')]==[a['widget'] for a in by('MouseButtonRelease')]==sequence[:-1],'button order')
    for kind in ['KeyPress','KeyRelease']:
        relevant=[a for a in by(kind) if a['widget']!='root']
        check([z['text'] for z in relevant]==list(own)+(['','a','','c','','v'] if kind=='KeyPress' else ['a','','c','','v','']) and all(x['widget']=='entry' for x in relevant[:-2]) and all(x['widget']=='destination' for x in relevant[-2:]),'wrong keys or focus target')
    edited=by('SourceEdited')
    check([a['src'] for a in edited]==[own[:i] for i in range(1,len(own)+1)],'input history')
    copy=single(by('ClipboardChanged'));notice=single(by('ClipboardDataChanged'));pasted=single(by('DestinationEdited'))
    check(own==copy['actual']==notice['actual']==pasted['dst'] and copy['ns']<pasted['ns'],'wrong clipboard')
    press=by('MouseButtonPress')[2]['ns'];release=by('MouseButtonRelease')[2]['ns']
    moves=by('MouseMove')
    check(len(moves)==27 and all(r['buttons']&1 and r['widget']=='slider' and press<r['ns']<release for r in moves) and release-press>=450_000_000,'shortened drag')
    check(worker['box_id']==bid and worker['text']==own and worker['clicks']==1 and worker['slider']==plan['minutes'],'surface')
    mapping=dict(MouseButtonPress='press',MouseButtonRelease='release',MouseMove='move',KeyPress='key')
    comparable=[e for e in rows if e['kind'] in mapping]
    check(len(comparable)==len(worker['events']),'lost callback')
    for item,actual in zip(comparable,worker['events']):
        check(mapping[item['kind']]==actual['kind'] and all(item[k]==v for k,v in actual.items() if k not in ('kind','time_ns')),'callback data')
    compare=single(by('Compared'));export=single(by('Exported'))
    check(compare['actual']==own and compare['slider']==plan['minutes'] and compare['rows']==export['rows']==reference(t,plan),'result not independently confirmed')
    check([r['n'] for r in rows]==list(range(1,len(rows)+1)),'missing events')
    points=[(3,edited[0]['ns']),(3,edited[-1]['ns']),(5,copy['ns']),(9,pasted['ns']),(10,press),(10,release),(11,compare['ns']),(13,export['ns'])]
    check(all(tape[i]['start_ns']<=ts<=tape[i]['end_ns'] for i,ts in points),'action association')
    return dict(first_edit=edited[0]['ns'],last_edit=edited[-1]['ns'],clipboard=copy['ns'],paste=pasted['ns'],press=press,release=release,
        compared=compare['ns'],exported=export['ns'],application_records=len(rows),worker_matched=len(comparable),focus=sequence)
def verify(run):
    report=read(run/'report.json');result={};headers=set();tapes={};pixels=set();details={};pic={};evidence={}
    check(report['source']['source_sha256']==PIN and report['fixture_sha']==sha(Path(__file__).with_name('clock_check.py').read_bytes()),'input pins')
    check(report['tracked']>=9 and not report['left'] and not report['live'] and not report['profiles'],'cleanup')
    check({tuple(z) for z in report['wrong_owner_denied']}=={(x,y) for x in S for y in S if x!=y},'wrong-owner controls')
    for t in S:
        d=run/t;bid=report['boxes'][t]['box_id'];app=read(d/'surface.json')
        plan=read(d/'trial.json');decision=read(d/'decision.json');expected=reference(t,plan)
        check(decision['seat']==plan['seat']==t and decision['action']=='export' and decision['seen']==[w[-1] for w in expected],'decision not aligned')
        csv_data=(d/'comparison.csv').read_bytes()
        check(list(csv.reader(io.StringIO(csv_data.decode('utf8'))))==[['utc','zone','local_with_offset']]+expected,'CSV disagreement')
        rr=read(d/'result.json')
        check(rr['ok'] and rr['exported'] and rr['sha256']==sha(csv_data) and rr==report['results'][t],'issuer result')
        a=read(d/'actions.json');check([q['operation'] for q in a]==['screen_png','click','focused','type_text','press','press','screen_png','click','focused','press','drag','click','screen_png','click','screen_png','state'],'unexpected action')
        check(all(v['start_ns']<=v['end_ns']<=w['start_ns'] for v,w in zip(a,a[1:])),'command overlap in same box')
        check(a[0]['end_ns']<plan['issued_ns']<a[1]['start_ns'] and a[12]['end_ns']<decision['issued_ns']<a[13]['start_ns'],'premature action')
        check(plan['context_sha']==a[0]['sha'] and decision['context_sha']==a[12]['sha'],'wrong visual context')
        captures={};head=set()
        for v in a:
            if v['operation']!='screen_png':continue
            stage=v['stage'];raw=(d/(stage+'.png')).read_bytes();check(sha(raw)==v['sha'],'PNG drift')
            im=Image.open(io.BytesIO(raw)).convert('RGB');check(im.size==(1024,640),'frame size')
            head.add(sha(im.crop((36,15,982,93)).tobytes()));captures[stage]=im
        headers.add(single(head));pic[t]=captures['comparison'];mark=glyphs(pic[t]);pixels.add(mark)
        check(sha(captures['copied'].crop((365,144,657,186)).tobytes())==mark and sha(captures['start'].crop((365,144,657,186)).tobytes())!=mark,'clipboard render')
        check(pic[t].crop((35,365,985,498)).tobytes()==captures['final'].crop((35,365,985,498)).tobytes()!=captures['start'].crop((35,365,985,498)).tobytes(),'output changed after decision')
        rows=[json.loads(x) for x in (d/'inputs.jsonl').read_text().splitlines()];evidence[t]=(bid,plan,app,rows,a)
        details[t]=events(t,*evidence[t])
        result[t]=dict(expected=expected,finding=decision['finding'],trial_sha=sha((d/'trial.json').read_bytes()),decision_sha=sha((d/'decision.json').read_bytes()),csv_sha=sha(csv_data))
    check(len(headers)==len(pixels)==3,'wrong box display')
    interval=lambda key1,key2:min(r[key2] for r in details.values())-max(r[key1] for r in details.values())
    concurrency=dict(shared_typing_ns=interval('first_edit','last_edit'),shared_drag_ns=interval('press','release'),last_copy_before_first_paste_ns=interval('clipboard','paste'))
    check(min(concurrency.values())>0,'input isolation not established')
    negatives={}
    for case in ['wrong_box','clipboard','focus','dropped','wrong_glyphs','wrong_result']:
        bid,plan,app,q,a=copy.deepcopy(evidence['A'])
        try:
            if case=='wrong_glyphs':
                im=pic['A'].copy();p=(689,144,981,186);im.paste(pic['B'].crop(p),p[:2]);glyphs(im)
            else:
                target=single(x for x in q if x['kind']=='ClipboardChanged')
                if case=='wrong_box':target['box']=evidence['B'][0]
                elif case=='clipboard':target['actual']=evidence['B'][1]['utc']
                elif case=='focus':single(x for x in q if x['kind']=='FocusChanged' and x['new']=='destination')['new']='slider'
                elif case=='dropped':q.remove(target)
                elif case=='wrong_result':single(x for x in q if x['kind']=='Compared')['rows'][1][2]='wrong'
                events('A',bid,plan,app,q,a)
        except ValueError as e:negatives[case]=str(e)
        else:raise RuntimeError('false acceptance: '+case)
    return dict(scripted=report['scripted'],scope='Qt app through trusted local controller, not a desktop or identity assertion',concurrency=concurrency,seats=result,details=details,
        whole_frames=12,wrong_owner_denied=6,replay_controls=negatives,retired=report['tracked'])
if __name__=='__main__':print(json.dumps(verify(Path(sys.argv[1])),indent=2,ensure_ascii=False))
