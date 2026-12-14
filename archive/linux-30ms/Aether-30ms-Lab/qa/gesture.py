#!/usr/bin/env python3
"""Regression probe of the bundled note and owned channels, not a latency benchmark."""
import base64,hashlib,io,json,math,os,select,sys,time
from pathlib import Path
from PIL import Image
import psutil
OLD='640aa51cd00a4ff68808189c5de709fb1565968a7f647a4d2d6c71445f0d8f6d'
NEW='42888b669768ba89971918af35ce74b0075611fffc98f681113a1dc1f32d7931'
now=time.monotonic_ns
def must(cond,label):
    if not cond:raise RuntimeError(label)
def sha(blob):return hashlib.sha256(blob).hexdigest()
def source(root):
    manifest=(root/'SOURCE.sha256').read_bytes()
    pin=sha(manifest)
    must(pin in (OLD,NEW),'unapproved source')
    for line in manifest.decode().splitlines():
        h,path=line.split()
        must(sha((root/path).read_bytes())==h,'source drift '+path)
    return pin
def save(file,data):file.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
class Wire:
    def __init__(self,authority,seat):
        self.ends=authority.issue(seat)
        self.sess=authority.sessions[seat]
        self.seat=seat
        self.buf=bytearray()
        self.idx=0
        self.send('initialize',dict(protocolVersion='2025-11-25',capabilities={},clientInfo=dict(name='qa',version='1')))
        must(self.read(1)['protocolVersion']=='2025-11-25','protocol')
        self.send('notifications/initialized',{},True)
        self.send('tools/call',dict(name='aether_capabilities',arguments={}))
        caps=self.recv(2)[0]
        g=caps['grant']
        must(g['seat']==seat and g['generation']==1 and caps['isolation']=='offline','scope')
        self.ref=dict(box_id=g['box_id'],generation=g['generation'])
        self.actor=authority.broker._actors[g['box_id']]
        self.note=authority.broker.root/g['box_id']/'home'/'work-note.txt'
    def send(self,method,params,notification=False):
        req=dict(jsonrpc='2.0',method=method,params=params)
        if not notification:
            self.idx+=1;req['id']=self.idx
        line=(json.dumps(req)+'\n').encode()
        must(os.write(self.ends.stdout,line)==len(line),'short write')
        return self.idx
    def read(self,i):
        deadline=time.monotonic()+6
        while b'\n' not in self.buf:
            left=deadline-time.monotonic()
            must(left>0 and select.select([self.ends.stdin],[],[],left)[0],'response timeout')
            part=os.read(self.ends.stdin,65536)
            must(part and len(self.buf)<2**21,'truncated')
            self.buf.extend(part)
        line,_,self.buf=self.buf.partition(b'\n')
        packet=json.loads(line)
        must(packet['id']==i and 'result' in packet,'reply mismatch')
        return packet['result']
    def start(self,op,**kw):
        return self.send('tools/call',dict(name='aether_'+op,arguments=dict(**self.ref,**kw)))
    def recv(self,i):
        value=self.read(i)
        data=json.loads(value['content'][0]['text'])
        must(not value['isError'] and 'error' not in data,'tool failed '+repr(data.get('error')))
        if 'box_id' in data:must(all(data[k]==v for k,v in self.ref.items()),'wrong box')
        png=None
        if len(value['content'])==2:
            png=base64.b64decode(value['content'][1]['data'],validate=True)
            with Image.open(io.BytesIO(png)) as im:
                must(im.size==(1024,640) and im.format=='PNG' and sha(png)==data['sha256'],'capture')
        return data,png
    def cmd(self,op,**kw):
        return self.recv(self.start(op,**kw))[0]
    def state(self,**kw):
        return self.actor.queue.submit(self.actor.app.state,**kw).result(timeout=6)
    def close(self):
        self.ends.close()
        must(self.sess.closed.wait(8) and self.sess.final['reason']=='eof' and self.sess.final['state']=='destroyed','channel cleanup')

def run(root,out):
    pin=source(root);sys.path.insert(0,str(root))
    from authority import Authority
    out.mkdir(mode=0o700,exist_ok=False)
    rows=[];w={};allkids={}
    service=Authority(out/'temporary',audit=rows.append)
    report=dict(manifest=pin,kind='separate in-process wire regression; not p95',gestures=[],text=[],eof=[])
    try:
        for t in 'ABC':w[t]=Wire(service,t)
        A,B,C=w.values()
        for p in psutil.Process().children(recursive=True):allkids[p.pid]=p.create_time()
        expected=''
        # Each 128-char operation also sends the End control key. Compare full application
        # history, authority audit and 128-entry wire tail separately.
        for i,size in enumerate([64,127,128]):
            A.cmd('click',target='entry',op_id=f'focus-{i}')
            body=('ABCĐồi'+('pqrstuvwxyz'*13))[:size]
            expected+=body
            op=f'body-{i}'
            d=A.cmd('type',text=body,op_id=op)
            full=A.state()['events']
            rec=d['receipt']
            callbacks=[e for e in full if rec['started_ns']<=e['time_ns']<=rec['finished_ns']]
            audited=next(r['data']['events'] for r in rows if r['arguments'].get('op_id')==op)
            content=lambda events:''.join(e.get('text','') for e in events if e['widget']=='entry' and e['kind'] in ('key','input'))
            must(d['text']==expected and content(callbacks)==content(audited)==body,'missing text')
            must(d['events']==full[-128:] and audited==callbacks[-128:],'incorrect historical tail')
            omitted=[e for e in callbacks if e not in audited]
            must(not omitted or (size==128 and len(omitted)==1 and omitted[0].get('key')==16777233 and not omitted[0].get('text')),'callback loss')
            report['text'].append(dict(chars=len(body),full_callbacks=len(callbacks),audited=len(audited),nonempty=len(content(audited)),omitted=omitted))
        A.cmd('click',target='button',op_id='store')
        must(A.note.read_bytes()==(expected+'\n').encode() and not B.note.exists() and not C.note.exists(),'persistence')
        report['file_sha256']=sha(A.note.read_bytes())
        history=A.state()['events']
        must(len(history)>300,'history not warmed')
        if pin==NEW:
            for lim in (0,1,128,512,4096):
                tail=A.state(history=lim)['events']
                must(tail==(history[-lim:] if lim else []),'bad bounded tail')
        # C deliberately leaves replies unread while A moves and B requests changed pixels.
        waiting=[C.start('capture') for _ in range(8)]
        deadline=time.monotonic()+3
        while C.sess.stream.responses.qsize()<2 and time.monotonic()<deadline:time.sleep(.005)
        report['queued_before']=C.sess.stream.responses.qsize()
        must(report['queued_before']>=2,'no backpressure')
        B.cmd('click',target='entry',op_id='focus-B')
        B.cmd('type',text='independent B',op_id='note-B')
        prev=history
        for i,(duration,target) in enumerate([(120,87),(120,12),(120,87),(120,12),(120,87),(120,12),(2000,92)]):
            op='gesture-'+str(i)
            ident=A.start('drag',value=target,duration_ms=duration,op_id=op)
            if i==0:
                time.sleep(.022)
                rival_start=now()
                B.cmd('click',target='button',op_id='save-B')
                data,png=B.recv(B.start('capture'))
                rival_finish=now()
                (out/'peer-during-hold.png').write_bytes(png)
                must(B.note.read_bytes()==b'independent B\n','peer save')
            d,_=A.recv(ident)
            full=A.state()['events']
            must(full[:len(prev)]==prev and d['events']==full[-128:],'history dropped')
            diff=full[len(prev):]
            prev=full
            r=d['receipt']
            logged=next(r['data']['events'] for r in rows if r['arguments'].get('op_id')==op)
            must(diff==logged and d['slider']==target and r['state']=='OBSERVED','missing gesture callback')
            count=max(2,math.ceil(duration*60/1000) if pin==NEW else round(duration*30/1000))
            must([x['kind'] for x in diff]==['press']+['move']*count+['release'],'unexpected count')
            must(all(e['widget']=='slider' and r['started_ns']<=e['time_ns']<=r['finished_ns'] for e in diff),'gesture scope')
            move=diff[1:-1];positions=[e['x'] for e in move]
            must(all(e['buttons']&1 for e in move) and len(set(positions))==count,'held motion')
            must(positions==sorted(positions) or positions==sorted(positions,reverse=True),'non-monotonic drag')
            hold=(diff[-1]['time_ns']-diff[0]['time_ns'])/1e6
            if pin==NEW or duration==120:must(hold>=duration,'shortened hold')
            if i==0:
                press=diff[0]['time_ns'];release=diff[-1]['time_ns']
                report['peer']=dict(press_ns=press,request_ns=rival_start,png_validated_ns=rival_finish,release_ns=release,
                    capture_completed_while_held=press<rival_start<rival_finish<release,sha256=data['sha256'])
                must(report['peer']['capture_completed_while_held'],'no competing overlap')
                report['queued_after']=C.sess.stream.responses.qsize()
                must(report['queued_after']>=2,'reader no longer stalled')
                allc=[C.recv(j)[0]['sha256'] for j in waiting]
                report['drained']=len(allc)
            report['gestures'].append(dict(op=op,duration_ms=duration,hold_ms=round(hold,4),moves=count,
                 distinct_positions=len(set(positions)),target=target,receipt_callback_count=len(logged),
                 first_move_ms=round((move[0]['time_ns']-diff[0]['time_ns'])/1e6,4)))
        must(A.note.read_bytes()==(expected+'\n').encode() and not C.note.exists(),'independent bytes')
        report['full_events_on_A']=len(prev)
        save(out/'application-events.json',prev)
        for t in 'CAB':
            w[t].close()
            del w[t]
            data=service.broker.status()
            must(data['active_entries']==len(w),'global EOF')
            report['eof'].append([t,len(w)])
            if w:next(iter(w.values())).cmd('observe')
        must(source(root)==pin,'changed source')
        report['status']='PASS_WITH_DOCUMENTED_WINDOW'
    finally:
        for wire in w.values():
            wire.ends.close()
        report['cleanup']=service.close()
        alive=[]
        for pid,started in allkids.items():
            try:
                if psutil.Process(pid).create_time()==started:alive.append(pid)
            except psutil.NoSuchProcess:pass
        report['process_identities']=len(allkids)
        report['leftover']=alive
        save(out/'report.json',report)
        with (out/'calls.jsonl').open('w') as f:
            for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
        must(not alive and not report['cleanup']['profiles'] and not (out/'temporary').exists(),'incomplete cleanup')
    print(json.dumps({k:v for k,v in report.items() if k!='cleanup'},ensure_ascii=False))
if __name__=='__main__':run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
