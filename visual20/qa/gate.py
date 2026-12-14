"""Held-out scripted dependent actions and terminal suppressions; never measures latency."""
from pathlib import Path
import sys,json,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from cold_probe import *
from reference import *
VERIFY={'first','save1','second','save2','move','repeat'}
def need(v,msg):
    if not v:raise ValueError(msg)
def bind(v):
    meta={k:v[k] for k in v if k not in ('data','binding_sha256')}
    v['binding_sha256']=sha(json.dumps(meta,sort_keys=True,separators=(',',':')).encode('ascii'))
    return v
def replace(v,im):
    raw=im.convert('RGBA').tobytes()
    v.update(sha256=sha(raw),data=base64.b64encode(zlib.compress(raw,1)).decode('ascii'))
    return bind(v)
def crop_from(d,t,stage,vis):
    x,y,w,h=vis['rect'];return image(d/(t+'-'+stage+'.png')).crop((x,y,x+w,y+h))
def expectation(t,k,row,grant,broker,after):
    label,op,kw,token=program(t)[k]
    d=row['data'];r=d['receipt']
    need(row['seat']==t and row['op']==op and row['arguments']==dict(**kw,visual=True,op_id=label+'-'+t),'unsolicited command')
    need(r['state']=='OBSERVED' and r['finished_ns']<=row['received_ns'],'receipt order')
    need(all(d[name]==v for name,v in grant.items()) and d['quarantined'] is False,'scope')
    ev=[e for e in d['events'] if r['started_ns']<=e['time_ns']<=r['finished_ns']]
    need(ev and all(a['time_ns']<=b['time_ns'] for a,b in zip(ev,ev[1:])),'application timing')
    if op=='type':
        need(''.join(e.get('text','') for e in ev if e['widget']=='entry' and e['kind'] in ('key','input'))==kw['text'],'missing typed string')
    if op=='click':
        need([(x['widget'],x['kind']) for x in ev]==[('button','press'),('button','release')],'not a real Save')
    if op=='drag':
        need(len(ev)==10 and ev[0]['kind']=='press' and ev[-1]['kind']=='release' and
             all(e['widget']=='slider' for e in ev) and all(e['kind']=='move' and e['buttons']&1 for e in ev[1:-1]),'unfinished drag')
        need(ev[-1]['time_ns']-ev[0]['time_ns']>=kw['duration_ms']*1_000_000,'shortened drag')
        need(ev[-2]['x']==ev[-1]['x']==10+round(912*kw['value']/100),'drag endpoint')
    old={'type':'type:', 'click':'click:0', 'drag':'drag:0'}[op]
    for _,prev,_,tok in program(t)[:k]:
        if tok and prev==op:old=tok
    rev=0 if k<2 else 1 if k<5 else 2
    need(d['saved_revision']==rev and d['text']==prefix[t]+(suffix[t] if k>=4 else '') and d['slider']==(target[t] if k>=7 else 0),'postcondition')
    return dict(**grant,broker_id=broker,op_id=label+'-'+t,action=op,token=token,
         after_sequence=after,tx_ns=row['sent_ns'],sample=d['sample'],event_ns=ev[-1]['time_ns'],
         saved_revision=rev,previous_token=old)
def run(out,w,report):
    cat=oracle.load(ref)
    initial={};pending={};verified=[];report['decisions']=verified
    after={t:0 for t in S}
    for t in S:
        im=cold(w[t],out,'start');initial[t]=sha(im.crop((43,92,979,200)).tobytes())
    must(len(set(initial.values()))==3,'identity')
    report['context']=initial
    def send(t,i):
        label,op,kw,token=program(t)[i]
        return w[t].start(op,op_id=label+'-'+t,**kw,**({'visual':True} if token else {}))
    for k in range(8 if batch=='altered' else 10):
        if not pending:
            for t in S:pending[t]=send(t,k)
        must(len(pending)==3,'out-of-band command')
        responses={t:w[t].recv(pending[t])[0] for t in S}
        pending={}
        for t in S:
            label,op,kw,token=program(t)[k]
            row=w[t].log[-1];d=responses[t];rec=d['receipt']
            must(rec['state']=='OBSERVED' and rec['sequence']>after[t],'operation order')
            if token is None:
                must(d['focus']=='entry' and any(e['widget']=='entry' and e['kind']=='release' and e['time_ns']>=rec['started_ns'] for e in d['events']),'entry failed')
            else:
                e=expectation(t,k,row,w[t].ref,w[t].broker,after[t])
                v=copy.deepcopy(d['visual'])
                why=None
                if k in (2,5):
                    data=(prefix[t]+(suffix[t] if k==5 else '')+'\n').encode()
                    must(w[t].note.read_bytes()==data,'wrong Save bytes')
                    (out/(t+'-'+label+'.txt')).write_bytes(data)
                if label=='repeat':why='unchanged requested effect'
                if batch=='altered' and label=='move':
                    if t=='A':replace(v,crop_from(ref,t,'entry2',v));why='wrong rendered effect'
                    if t=='B':
                        c=decode(v);peer=crop_from(ref,'A','move',v)
                        c.paste(peer.crop((0,64,c.width,c.height)),(0,64));replace(v,c);why='wrong rendered effect'
                    if t=='C':v['rendered_ns']=e['event_ns']-1;bind(v);why='not post-effect'
                decision=dict(seat=t,op_id=e['op_id'],expected=e,challenge=why,verified_calls=0,request_id=row['id'])
                verified.append(decision)
                if why is not None:decision['input_visual']=v
                def sender(result,payload):
                    decision.update(verified_calls=decision['verified_calls']+1,after_verify_ns=now(),token=result,target=payload['target'])
                    must(why is None,'negative attempted to send') # hard safety stop
                    must(token==result and payload==program(t)[k+1][2] and k+1<10,'unexpected successor')
                    pending[t]=send(t,k+1)
                    decision.update(next_id=pending[t],next_tx_ns=w[t].log[-1]['sent_ns'])
                try:oracle.act_if_verified(v,rec,e,cat,sender)
                except ValueError as ex:
                    decision['rejected']=str(ex)
                    must(why and str(ex)==why and decision['verified_calls']==0 and row is w[t].log[-1],'failure did not close')
                else:must(why is None and decision['verified_calls']==1 and row['received_ns']<decision['after_verify_ns']<=decision['next_tx_ns'],'wrong issue order')
            after[t]=rec['sequence']
    must(not pending,'unhandled action')
    press=[];release=[]
    for t in S:
        row=next(row for row in w[t].log if row['arguments'].get('op_id')=='move-'+t)
        d=row['data'];r=d['receipt'];ev=[e for e in d['events'] if e['time_ns']>=r['started_ns']]
        press.append(ev[0]['time_ns']);release.append(ev[-1]['time_ns'])
        must(w[t].note.read_bytes()==(prefix[t]+suffix[t]+'\n').encode(),'wrong final file')
    report['held_overlap_ns']=min(release)-max(press)
    must(report['held_overlap_ns']>0 and sum(v['verified_calls']==0 for v in verified)==3,'coverage')
    report['challenge_batch']=batch
if __name__=='__main__':
    ref=Path(sys.argv[2]).resolve();batch=sys.argv[4];must(batch in ('altered','noop'),'unknown batch')
    launch(Path(sys.argv[1]).resolve(),Path(sys.argv[3]).resolve(),NEW,run)
