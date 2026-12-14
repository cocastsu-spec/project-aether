"""Read-only checks of command timeline, two independent event traces, rendered glyphs and file bytes."""
import sys,json,copy
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parent))
from install import check,sha,PIN
S='ABC'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def lines(p):return [json.loads(x) for x in p.read_text(encoding='utf8').splitlines()]
def one(x):
    x=list(x);check(len(x)==1,'missing or repeated application event');return x[0]
def glyph(im,y):return im.crop((42,y+5,972,y+51)).tobytes()
def events(t,detail,rows):
    key=detail['tokens'][t];bid=detail['setup'][t]['snapshot']['box_id']
    expected=['entry','destination','slider','button']
    filt=lambda kind:[x for x in rows if x['kind']==kind]
    ready=one(filt('Ready'))
    check(ready['platform']=='offscreen' and ready['owner']=='tester-'+t and ready['actual']=='','initial clipboard or platform')
    check(all(r['box']==bid for r in rows),'foreign identity')
    check(all(k['ns']<=v['ns'] for k,v in zip(rows,rows[1:])),'clock')
    check(all(k['src']==key[:len(k['src'])] and k['dst'] in ('',key) and k['clipboard'] in ('',key) and k.get('actual') in (None,'',key) for k in rows),'unexpected input or clipboard')
    check([x['widget'] for x in filt('FocusIn')]==expected,'bad focus')
    check([(x['old'],x['new']) for x in filt('FocusChanged')]==list(zip([None]+expected,expected+[None])),'focus transitions')
    check([x['widget'] for x in filt('MouseButtonPress')]==[x['widget'] for x in filt('MouseButtonRelease')]==expected,'unexpected mouse')
    for kind in ['KeyPress','KeyRelease']:
        per=[x for x in filt(kind) if x['widget']!='root']
        entry=[x for x in per if x['widget']=='entry']
        dst=[x for x in per if x['widget']=='destination']
        check(''.join(x['text'] for x in entry[:len(key)])==key,'wrong typed marker')
        check(len(per)==len(key)+6 and len(entry)==len(key)+4 and len(dst)==2 and
              ''.join(x['text'] for x in dst)=='v' and ''.join(x['text'] for x in entry[len(key):])=='ac','copy-paste keys')
    edits=filt('SourceEdited')
    check([e['src'] for e in edits]==[key[:i] for i in range(1,len(key)+1)],'missing keystroke')
    clip=one(filt('ClipboardChanged'));data=one(filt('ClipboardDataChanged'));pasted=one(filt('DestinationEdited'))
    check(clip['actual']==clip['clipboard']==data['actual']==pasted['dst']==key and clip['mode']==0 and clip['ns']<pasted['ns'],'bad clipboard')
    end=one(filt('Saved'));check(end['equal'] and end['actual']==key and end['slider']==detail['targets'][t],'contents not equal')
    ctl=detail['files'][t]
    check(ctl['box_id']==bid and ctl['text']==key and ctl['clicks']==1 and ctl['focus']=='button' and ctl['slider']==detail['targets'][t],'app state mismatch')
    mapping={'MouseButtonPress':'press','MouseButtonRelease':'release','MouseMove':'move','KeyPress':'key'}
    trace=[e for e in rows if e['kind'] in mapping]
    check(len(trace)==len(ctl['events']),'missing worker callback')
    for e,other in zip(trace,ctl['events']):
        check(mapping[e['kind']]==other['kind'] and e['widget']==other['widget'] and all(e[k]==v for k,v in other.items() if k not in ('kind','time_ns')),'different worker callback')
    check([x['n'] for x in rows]==list(range(1,len(rows)+1)),'event sequence')
    start=filt('MouseButtonPress')[2]['ns'];stop=filt('MouseButtonRelease')[2]['ns'];moves=[m for m in filt('MouseMove') if m['buttons']&1]
    check(stop-start>=450000000 and len(moves)==27 and all(start<m['ns']<stop for m in moves),'drag')
    return dict(events=len(rows),worker_callbacks_matched=len(trace),focus_order=expected,marker=key,first_key_ns=edits[0]['ns'],last_key_ns=edits[-1]['ns'],copy_ns=clip['ns'],paste_ns=pasted['ns'],press_ns=start,release_ns=stop,moves=len(moves))
def picture(t,detail,im):
    a,b,c=(glyph(im,y) for y in (136,231,326))
    check(a==b==c,'mismatched visible text')
    return sha(a)
def review(d):
    r=read(d/'report.json');cmds=read(d/'commands.json')
    check(r['provenance']['source_sha256']==PIN,'source')
    check(len(set(r['tokens'].values()))==3 and set(r['denied'])=={a+'→'+b for a in S for b in S if a!=b},'wrong marker or scope')
    verify={};samples={};header=set();colors=set();namespaces={};by={};images={}
    for t in S:
        raw=by[t]=lines(d/(t+'-inputs.jsonl'));verify[t]=events(t,r,raw)
        for k,v in raw[0]['namespaces'].items():namespaces.setdefault(k,set()).add(v)
        key=r['tokens'][t];bid=r['setup'][t]['spec']['box_id']
        app_calls=[q for q in cmds if q['seat']==t]
        check([q['op'] for q in app_calls]==['screenshot','click','focused','type_text','press','press','screenshot','click','focused','press','hover','drag','click','focused','screenshot','state'],'controller actions')
        check([x['args'][0] for x in app_calls if x['op']=='press']==['Ctrl+A','Ctrl+C','Ctrl+V'],'shortcut route')
        for op,keys in ((3,['first_key_ns','last_key_ns']),(5,['copy_ns']),(9,['paste_ns']),(11,['press_ns','release_ns'])):
            a=app_calls[op]
            check(all(a['start_ns']<=verify[t][k]<=a['finish_ns'] for k in keys),'app event outside command')
        expected=dict(box=bid,task='Isolation '+t,src=key,dst=key,clipboard=key,slider=r['targets'][t])
        check((d/(t+'-comparison.json')).read_bytes()==(json.dumps(expected,sort_keys=True)+'\n').encode(),'saved bytes')
        identities=set();pics={}
        for stamp in ['start','copied','saved']:
            cap=r['captures'][t+'-'+stamp];file=d/(t+'-'+stamp+'.png')
            check(sha(file.read_bytes())==cap['sha256'] and cap['box_id']==bid,'wrong capture')
            image=Image.open(file).convert('RGB');pics[stamp]=image
            check(image.size==(1024,640),'frame')
            identities.add(sha(image.crop((30,10,980,98)).tobytes()))
        header.add(one(identities));images[t]=pics['saved']
        samples[t]=picture(t,r,pics['saved'])
        check(sha(glyph(pics['copied'],231))==samples[t]!=sha(glyph(pics['start'],231)) and glyph(pics['start'],326)==glyph(pics['copied'],326),'pre-paste')
    check(len(header)==len(set(samples.values()))==3 and all(len(v)==3 for v in namespaces.values()),'crossed surface')
    v=list(verify.values());delta=lambda a,b:min(t[b] for t in v)-max(t[a] for t in v)
    timings={'concurrent_typing_ns':delta('first_key_ns','last_key_ns'),'concurrent_drag_ns':delta('press_ns','release_ns'),'copy_barrier_ns':delta('copy_ns','paste_ns')}
    check(min(timings.values())>0,'concurrency or clipboard ordering')
    check(r['tracked']>=9 and not r['remaining'] and not r['fleet_live'] and r['profile_count']==0,'cleanup')
    negatives={}
    for name in ('dropped_change','crossed_clipboard','wrong_focus','wrong_identity','wrong_visible_paste'):
        x=copy.deepcopy(by['A'])
        try:
            if name=='wrong_visible_paste':
                im=images['A'].copy();region=(42,331,972,377);im.paste(images['B'].crop(region),region[:2]);picture('A',r,im)
            else:
                row=one(a for a in x if a['kind']=='ClipboardChanged')
                if name=='dropped_change':x.remove(row)
                if name=='crossed_clipboard':row['actual']=r['tokens']['B']
                if name=='wrong_focus':one(z for z in x if z['kind']=='FocusChanged' and z.get('new')=='destination')['new']='button'
                if name=='wrong_identity':row['box']=r['setup']['B']['spec']['box_id']
                events('A',r,x)
        except RuntimeError as ex:negatives[name]=str(ex)
        else:raise RuntimeError('negative accepted: '+name)
    return dict(supporting_fixture='PASS',driver=r['driver'],scope='process-local Qt clipboard in offscreen cooperative widgets, not OS-wide',timings=timings,results=verify,
       unique_header_count=len(header),unique_glyphs=samples,wrong_owner_denials=len(r['denied']),replay_negatives=negatives,clean=True)
if __name__=='__main__':print(json.dumps(review(Path(sys.argv[1])),indent=2))
