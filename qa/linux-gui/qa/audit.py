"""Post-run assertions independent of the Aether controller API; reads owned files."""
from pathlib import Path
import sys,os,tempfile,json,statistics
sys.path.insert(0,str(Path(__file__).resolve().parent))
from media import *
from PyQt5.QtCore import QSize,QRect
from PyQt5.QtGui import QPainter
def only(rows):
    (row,)=rows;return row
def lines(path):return [json.loads(x) for x in path.read_bytes().splitlines()]
def emit(path,result):path.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
def reject(fn,why,log):
    try:fn()
    except ValueError as e:log.append(dict(probe=why,reason=str(e)));return
    raise ValueError('negative accepted '+why)
def region_binding(path,canvas):
    """Match actual panel pixels to expected per-Box PNG, after aspect-fit."""
    pm=QImage(str(path)).convertToFormat(QImage.Format_RGB32)
    panel=QImage(str(canvas)).convertToFormat(QImage.Format_RGB32)
    w,h=panel.width(),panel.height()
    s=pm.size().scaled(w-24,h-24,Qt.KeepAspectRatio)
    x,y=(w-s.width())//2,(h-s.height())//2
    r=QRect(x,y,s.width(),s.height())
    expected=QImage(w,h,QImage.Format_RGB32);expected.fill(0)
    p=QPainter(expected)
    p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
    p.drawImage(r,pm);p.end()
    def raw(im):
        ptr=im.bits();ptr.setsize(im.byteCount())
        return np.frombuffer(ptr,dtype=np.uint8).reshape(h,w,4)[y:y+s.height(),x:x+s.width(),:3]
    a=raw(panel);b=raw(expected)
    err=np.abs(a.astype(int)-b);unequal=int(np.any(err>0,axis=2).sum())
    require(err.max()<=2,f'wrong canvas: {unequal} pixels differ; max {err.max()}')
    return dict(screen=canvas.name,png=path.name,n_pixels=int(s.width()*s.height()),different=unequal,max_error=int(err.max()))
def verify_hold(row):
    ev=within(row)
    require([e['kind'] for e in ev]==['press']+['move']*50+['release'],'swipe callback sequence')
    require(all(e['widget']=='slider' for e in ev) and all(e['buttons']==1 for e in ev[:-1]) and ev[-1]['buttons']==0,'swipe widget/buttons')
    require(all(a['time_ns']<b['time_ns'] and a['x']<=b['x'] and a['y']==b['y'] for a,b in zip(ev,ev[1:])),'swipe path')
    start=ev[0]['time_ns'];end=ev[-1]['time_ns']
    require(end-start>=820_000_000,'shortened .82 second gesture')
    x,y,x1,y1=row['input']
    require(abs(x-56)<=2 and abs(y-467)<=2 and x1-x==ev[-1]['x']-ev[0]['x'],'invalid pointer translation')
    require(abs(round(100*(x1-x)/912)-row['slider'])<=1,'wrong slider effect')
    return dict(start_ns=start,end_ns=end,held_ms=(end-start)/1e6,callbacks=len(ev),value=row['slider'])
def within(row):
    r=row['receipt'];return [e for e in row['events'] if r['started_ns']<=e['time_ns']<=r['finished_ns']]
def keys(row,text):
    ev=within(row)
    require([e['key'] for e in ev if e['kind']=='key']==[int(Qt.Key_End)]+list(map(ord,text.upper())),'wrong printable keys')
    require(all(e['widget']=='entry' for e in ev),'foreign input')
    return len(text)
def receipt(d,uid,broker):
    r=d['receipt']
    require(r['box_id']==uid and r['broker_id']==broker and r['source']=='window' and r['action']=='ui_'+d['action'],'wrong action binding')
    require(r['state']=='OBSERVED' and d['generation']==r['generation']==1,'stale generation or unconfirmed action')
    require(r['expected_generation']==int(d['action']!='start'),'expected generation')
    require(r['accepted_ns']<=r['started_ns']<=r['finished_ns']<=d['log_ns'],'operation interval')
def frame_fresh(p,shot):
    require(p['generation']==shot['generation'] and p['box_id']==shot['box_id'] and p['revision']==shot['revision'],'stale/wrong rendered revision')
    require(p['frame_sequence']<shot['receipt']['sequence'] and p['captured_ns']<=p['log_ns']<=shot['receipt']['accepted_ns'],'render order')
def trace_video(info,folder,rows,hold):
    """Bridge monotonic QEvents to UTC media samples through recorded clock pairs."""
    drift=[v['utc_ns']-v['log_ns'] for v in rows]
    sync=statistics.median_low(drift)
    require(max(drift)-min(drift)<5e6,'clock bridge unstable')
    meta=read(folder/(info['clip']+'.json'))
    t0=meta['started_at_ns']-sync
    item=lambda name:next(v for v in rows if v['action']==name)
    begin=item('record')['receipt'];end=item('finish')['receipt']
    require(begin['started_ns']-1e6<=t0<=begin['finished_ns']+1e6,'clip predates recording')
    stop=t0+meta['elapsed_ns']
    require(end['started_ns']-1e6<=stop<=end['finished_ns']+1e6,'clip did not finalize during finish')
    save=item('save')['receipt']
    start=item('append')['receipt']
    held=within(item('swipe'))
    mid=[]
    for f in info['frames']:
        t=t0+f['time_ns']
        if t<start['started_ns']-15e6:require(f['state']=='empty','entry changed before typing')
        if t>save['finished_ns']+15e6:require(f['state']=='saved','saved effect missing')
        if f['state']=='saved':require(t>=save['started_ns']-15e6,'save pixels precede Save')
        if hold['start_ns']+10e6<t<hold['end_ns']-10e6:
            candidates=[e['x'] for e in held if e['time_ns']<=t+10e6]
            nearby=[e['x'] for e in held if abs(e['time_ns']-t)<35e6]
            require(candidates and nearby and min(abs(x-f['thumb']) for x in nearby)<14,'video thumb did not follow app events')
            mid.append(dict(frame=f['n'],thumb=f['thumb'],time_ns=t,nearby_x=nearby))
        elif t<hold['start_ns']-10e6:require(f['thumb']<13,'motion before drag')
        elif t>hold['end_ns']+10e6:require(abs(f['thumb']-held[-1]['x'])<8,'wrong final effect')
    require(len(mid)>=4,'not enough samples during drag')
    return dict(start_ns=t0,finish_ns=stop,bridge_spread_ns=max(drift)-min(drift),matching_drag_frames=mid)
def evaluate(trial,mode):
    intent=read(trial/'intent.json');ids=intent['boxes']
    root=only((trial/'private'/'XDG_STATE_HOME'/'aether').glob('run-*'))
    logs=lines(root/'events.jsonl');all_actions=[d['action'] for d in logs]
    gui=lines(trial/'operator.jsonl')
    actions=lambda rows,n:[d for d in rows if d['action']==n]
    ready=only(actions(logs,'ready'));broker=ready['broker_id']
    closed=only(actions(logs,'closed'))
    require(not (root/'.fleet').exists() and closed['reservations']==closed['profiles']==0 and closed['cleanup_pending']==[],'cleanup pending')
    require(logs[-1]==closed and gui[-1]['action']=='result','incomplete application')
    pilot=read(trial.parent/'pilot.json')
    require(pilot['remaining']==[] and pilot['returncode']==0,'remaining process or pilot error')
    result=dict(mode=mode,broker=broker,desktop='BLOCKED',desktop_reason=ready['provider'],profile='Qt offscreen; automated, no direct model or user',
                closed=closed,observed_descendants=pilot['seen_descendants'],remaining=pilot['remaining'],
                peak_sampled_tree_rss_mib=round(pilot['max_sampled_tree_rss_bytes']/2**20,3),inputs=len(lines(trial/'qt-inputs.jsonl')),
                app_actions=len([d for d in logs if 'receipt' in d]),window_snapshots=len(actions(gui,'window')),boxes={},negatives=[])
    if mode=='desktop':
        require(all_actions==['ready','desktop','closed'] and not ids and pilot['seen_descendants']==0,'implicit fallback')
        check=logs[1]['provider']
        require(check['operation']=='start' and check['symbol']=='EPERM' and check['status']=='BLOCKED' and check['backend'] is None,'expected IPC refusal')
        require(not any(check[k] for k in ['ready','desktop','session','fallback','launch_attempted','frame_available']) and not any(check['capabilities'].values()),'false capability')
        for name in ('normal','unapproved-headless'):
            require(read(trial.parent/(name+'.json'))['returncode']==2 and 'BLOCKED' in (trial.parent/(name+'.stderr')).read_text(),'entry did not refuse')
        result.update(scope='PASS_REFUSAL_ONLY');return result
    require(len(ids)==len(set(ids))==(1 if mode=='single' else 3),'wrong profile count')
    require(set(ids)==set(v['box_id'] for v in logs if 'box_id' in v),'unexpected profile')
    require(len(set(intent['tasks'].values()))==len(ids)==len(set(intent['notes'].values())),'non-distinct test material')
    require(len({r['receipt']['op_id'] for r in logs if 'receipt' in r})==result['app_actions'],'duplicate receipts')
    tree=lines(trial.parent/'pilot-tree.jsonl');holds=[];videos=[]
    for j,uid in enumerate(ids):
        rows=[d for d in logs if d.get('box_id')==uid];task=intent['tasks'][uid];text=intent['notes'][uid]
        item=lambda n:next(r for r in rows if r['action']==n)
        expected='create start shot record pointer append save shot swipe shot finish'+(' append save' if j else '')+' exit stop destroy'
        require([d['action'] for d in rows if d['action']!='present']==expected.split(),'unexpected retry/order')
        require(item('create')['generation']==0 and item('create')['task']==task,'wrong profile')
        for d in rows:
            if 'receipt' in d:receipt(d,uid,broker)
        hold=verify_hold(item('swipe'));holds.append(hold)
        require(abs(item('swipe')['input'][2]-([565,728,922][j] if len(ids)==3 else 760))<=2,'other-box drag target')
        for kind,target in [('pointer','entry'),('save','button')]:
            clicks=within(item(kind))
            require([(e['widget'],e['kind']) for e in clicks]==[(target,'press'),(target,'release')],'button not confirmed')
        require(item('append')['dirty'] and not item('save')['dirty'] and item('save')['saved_revision']==1,'dirty flag')
        raw=(trial/(uid+'.txt')).read_bytes()
        require(raw==(text+'\n').encode() and sha(raw)==item('save')['saved_sha256'],'wrong note bytes')
        count=keys(item('append'),text)
        if j:
            survivor=only(d for d in actions(gui,'survivor') if d['id']==uid)
            append=actions(rows,'append')[-1];save=actions(rows,'save')[-1]
            require(append['receipt']['accepted_ns']>only(d for d in actions(logs,'destroy') if d['box_id']==ids[0])['log_ns'],'peer mutation not fresh')
            count+=keys(append,survivor['suffix'])
            peer=(trial/(uid+'-peer.txt')).read_bytes()
            require(peer==(text+survivor['suffix']+'\n').encode() and sha(peer)==survivor['sha']==save['saved_sha256'] and save['saved_revision']==2,'wrong post-exit bytes')
        require(item('start')['workload_state']=='alive' and item('start')['reservation_held'],'unreserved launch')
        exit=item('exit')
        require(exit['state']=='exited' and exit['box_state']=='running' and exit['workload_state']=='exited' and exit['workload_exit_code']==0 and exit['quarantined'] and exit['reservation_held'],'untruthful exit')
        require(item('stop')['state']=='stopped' and item('stop')['metrics']['process_count']==0 and item('stop')['reservation_held'],'stop projection')
        require(item('destroy')['state']=='destroyed' and not item('destroy')['reservation_held'],'destroy projection')
        folder=root/'evidence'/uid
        panels=[]
        for shot in actions(rows,'shot'):
            rel=shot['artifact']['file']
            scr=only(d for d in actions(gui,'canvas') if d['file']==rel and d['box']==uid)
            canvas=trial/scr['proof']
            panels.append(region_binding(folder/rel,canvas))
            present=[v for v in actions(rows,'present') if v['log_ns']<shot['log_ns']][-1]
            frame_fresh(present,shot)
            require(present['sha256']==shot['artifact']['sha256'],'canvas receipt vs shot hash')
        photo=actions(rows,'shot')
        for d in [*photo,item('finish')]:
            meta=d['artifact']
            require(meta['broker_id']==broker and meta['box_id']==uid and meta['sequence']==d['receipt']['sequence'] and meta['generation']==1 and sha((folder/meta['file']).read_bytes())==meta['sha256'],'wrong artifact binding')
        evidence=verify(folder,task,uid,text,expected_slider=hold['value'])
        proof=trace_video(evidence,folder,rows,hold);videos.append(proof)
        emit(trial/('audit-'+uid+'.json'),dict(media=evidence,clock=proof,panels=panels))
        metrics=[d.get('metrics') for d in rows if d.get('metrics') and d['metrics']['complete'] and d['metrics']['rss_bytes']>0]
        require(metrics,'no worker measurements')
        result['boxes'][uid]=dict(task=task,text=text,keys=count,hold=hold,actual_id=uid,profile_destroyed=True,media_frames=len(evidence['frames']),
            valid_intermediates=evidence['intermediate_positions'],skipped=evidence['skipped_frames'],cpu_seconds=max(m['cpu_seconds'] for m in metrics),
            max_reported_rss_mib=round(max(m['rss_bytes'] for m in metrics)/2**20,3),clock_matches=len(proof['matching_drag_frames']),panels=panels)
        negatives=result['negatives']
        # No changes to source, profiles or evidence. Perturb verifier expectations only.
        reject(lambda:frame_fresh(dict(present,generation=0),shot),'wrong generation',negatives)
        reject(lambda:frame_fresh(dict(present,revision=photo[0]['revision']),shot),'stale revision',negatives)
        reject(lambda:region_binding(folder/photo[0]['artifact']['file'],canvas),'stale pixels',negatives)
        img=np.asarray(Image.open(folder/rel).convert('RGB'))
        reject(lambda:glyphs(img,'entry',text+'z',[]),'wrong rendered note',negatives)
        reject(lambda:glyphs(img,'id','bad'+uid[3:] if not uid.startswith('bad') else 'new'+uid[3:],[]),'wrong rendered Box',negatives)
        reject(lambda:glyphs(img,'progress','Progress   ·   0%',[]),'wrong rendered progress',negatives)
        reject(lambda:glyphs(img,'status','No notes saved yet',[]),'wrong rendered Save',negatives)
        if len(ids)>1:
            other=ids[(j+1)%len(ids)]
            other_shot=[r for r in actions(logs,'shot') if r['box_id']==other][-1]
            reject(lambda:region_binding(root/'evidence'/other/other_shot['artifact']['file'],canvas),'swapped real panel',negatives)
            reject(lambda:frame_fresh(dict(present,box_id=other),shot),'other ID',negatives)
    interval=(max(d['start_ns'] for d in holds),min(d['end_ns'] for d in holds))
    inside=[r for r in tree if interval[0]<r['t']<interval[1]]
    require(inside and any(sum(p[2]=='python3' for p in r['children'])>=len(ids) and sum(p[2]=='ffmpeg' for p in r['children'])>=len(ids) for r in inside),'missing observed workers/encoders')
    require(all(v['start_ns']<interval[0]<interval[1]<v['finish_ns'] for v in videos),'not simultaneously recorded')
    result.update(scope='PASS_QT_SCRIPTED_ONLY',hold_intersection_ms=(interval[1]-interval[0])/1e6,interval_ns=interval)
    return result
if __name__=='__main__':
    trial=Path(sys.argv[1]);mode=sys.argv[2]
    require(not os.getenv('DISPLAY') and not os.getenv('WAYLAND_DISPLAY'),'unexpected display')
    with tempfile.TemporaryDirectory(dir=trial) as scratch:
        os.environ.update(QT_QPA_PLATFORM='offscreen',XDG_RUNTIME_DIR=scratch,HOME=scratch,XDG_CACHE_HOME=scratch)
        app=QApplication(['Audit'])
        summary=evaluate(trial,mode)
        emit(trial/'audit.json',summary)
        print(summary['scope'],summary.get('hold_intersection_ms'),len(summary['negatives']))
