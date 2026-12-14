"""Read-only QA: independent raw-client + issuer reconciliation. No Qt click or launch."""
from pathlib import Path
import sys,copy,hashlib,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from gate import *
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def rows(p):return [json.loads(line) for line in p.read_text(encoding='utf8').splitlines()]
def unique(seq):
    seq=list(seq);must(len(seq)==1,'not unique');return seq[0]
def check_log(d,pin):
    r=read(d/'report.json')
    must(r['status']=='PASS_QT_ONLY' and r['pin']==pin and r['oracle']==ORACLE,'source pin')
    must(r['tracked']==9 and not r['left'] and r['eof']==[['B',2],['A',1],['C',0]],'retirement')
    met=r['cleanup'];ld=met['ledger']
    must(not met['profiles'] and not met['cleanup_pending'] and not ld['active_entries'] and not any(ld['reserved'].values()),'cleanup')
    ids=r['ids'];events=rows(d/'audit.jsonl');clients=rows(d/'client.jsonl')
    headers={};brokers=set();sessions=set();verified=0
    must(len(events)==len(clients)+3 and len({i['box_id'] for i in ids.values()})==3,'scope count')
    by_seat={}
    for t in S:
        c=[q for q in clients if q['seat']==t];a=[q for q in events if q['seat']==t]
        by_seat[t]=c
        must(len(c)==len(a)-1 and a[0]['action']=='capabilities','client association')
        caps=a[0]['data'];grant=caps['grant'];sid=a[0]['session_id']
        must(grant==dict(**ids[t],seat=t,session_id=sid) and caps['isolation']=='offline' and not any(caps[k] for k in ('network','desktop','browser')),'grant')
        sessions.add(sid);brokers.add(caps['broker_id'])
        for j,(q,b) in enumerate(zip(c,a[1:]),3):
            need(q['id']==j and b['session_id']==sid and b['action']==q['op'] and b['arguments']==dict(**ids[t],**q['arguments']),'misroute')
            need(q['sent_ns']<=b['received_ns']<=b['completed_ns']<=q['received_ns'],'call ordering')
            dat=q['data'].copy();wire=b['data'].copy()
            ev=dat.pop('events',[]);mut=wire.pop('events',[])
            need(dat==wire and all(dat[k]==x for k,x in ids[t].items()),'altered content')
            if q['op']=='capture':
                p=d/q['file']
                need(sha(p.read_bytes())==dat['sha256'],'whole capture')
                header=sha(image(p).crop((43,92,979,200)).tobytes())
                need(header==headers.setdefault(t,header),'identity moved')
                verified+=1
            else:
                rec=dat['receipt']
                need(rec['broker_id']==caps['broker_id'] and rec['op_id']==q['arguments']['op_id'] and rec['state']=='OBSERVED' and rec['action']==q['op'],'receipt')
                need(b['received_ns']<=rec['accepted_ns']<=rec['started_ns']<=rec['finished_ns']<=b['completed_ns'],'issuer order')
                need(mut==[p for p in ev if rec['started_ns']<=p['time_ns']<=rec['finished_ns']],'event discrepancy')
    need(len(brokers)==1 and len(sessions)==3 and len(set(headers.values()))==3 and headers==r.get('identity',r.get('context')),'identity scope')
    return by_seat,r,dict(client_calls=len(clients),issuer_rows=len(events),full_png=verified,session_count=3,box_count=3,descendants=r['tracked'],clean=True)
def reference_check(ref,ctx,old,cold,checks):
    catalog={}
    records=[]
    for t in S:
        for k,(label,op,kw,token) in enumerate(program(t)):
            if token is None:continue
            event=unique(z for z in cold[t] if z['arguments'].get('op_id')==label+'-'+t)
            prev=program(t)[k-1][0]
            o=event['data']['visual'];xx,yy,w,h=o['rect']
            crop=oracle.CROP[op]
            base=image(ref/f'{t}-{label}.png')
            actual=image(ctx/f'{t}-{label}.png')
            before=image(ctx/f'{t}-{prev}.png')
            need(decode(o).tobytes()==actual.crop((xx,yy,xx+w,yy+h)).tobytes(),'full crop mismatch')
            need(base.crop(crop).tobytes()==actual.crop(crop).tobytes(),'wrong render vs whole PNG reference')
            fp=sha(base.crop(crop).tobytes())
            need(catalog.setdefault(token,fp)==fp,'reference inconsistent')
            a=before.crop(crop).convert('RGB');b=actual.crop(crop).convert('RGB')
            delta=ImageChops.difference(a,b)
            count=sum(1 for rgb in zip(*[band.tobytes() for band in delta.split()]) if any(rgb))
            need((count==0)==(label=='repeat'),'delta vs intent')
            records.append(dict(seat=t,tag=label,token=token,changed_rgb_pixels=count,
                bbox=list(delta.getbbox()) if count else None,rgba_eq_whole=True,reference_pixels_equal=True))
    need(records==checks and len(catalog)==len(set(catalog.values()))==10 and catalog==oracle.load(ref)==oracle.load(ctx),'reference mismatch')
    return catalog,dict(rgba_matches=len(records),rendered_change=sum(r['changed_rgb_pixels']>0 for r in records),unchanged=sum(not r['changed_rgb_pixels'] for r in records),min_changed_pixels=min(r['changed_rgb_pixels'] for r in records if r['changed_rgb_pixels']),catalog_tokens=len(catalog),catalog_sha=sha((ref/'catalog.json').read_bytes()))
def replay_live(d,clients,r,cat):
    faults=[];success=0;holds=[];allrows={}
    is_bad=r['challenge_batch']=='altered'
    for t in S:
        seat=clients[t];broker=seat[0]['data']['last_receipt']['broker_id'];after=0
        need(len(seat)==(9 if is_bad else 11),'unexpected number of commands')
        for k,q in enumerate(seat[1:]):
            label,op,kw,token=program(t)[k];dat=q['data'];rec=dat['receipt']
            need(q['op']==op and q['arguments']['op_id']==label+'-'+t and rec['sequence']>after,'missing step')
            prior=after;after=rec['sequence']
            if not token:continue
            decision=unique(x for x in r['decisions'] if (x['seat'],x['op_id'])==(t,rec['op_id']))
            expected=expectation(t,k,q,r['ids'][t],broker,prior)
            need(expected==decision['expected'] and decision['request_id']==q['id'],'expected record')
            v=decision.get('input_visual',dat['visual']);sent=[]
            if label=='move':
                ev=[m for m in dat['events'] if rec['started_ns']<=m['time_ns']<=rec['finished_ns']]
                holds.append((ev[0]['time_ns'],ev[-1]['time_ns']))
            if label.startswith('save'):
                need((d/f'{t}-{label}.txt').read_bytes()==(prefix[t]+(suffix[t] if k==5 else '')+'\n').encode(),'files')
            try:oracle.act_if_verified(v,rec,expected,cat,lambda key,payload:sent.append((key,payload)))
            except ValueError as ex:
                need(not sent and decision['verified_calls']==0 and str(ex)==decision['rejected']==decision['challenge'] and seat[-1]==q,'negative leaked')
                faults.append(dict(seat=t,op_id=rec['op_id'],reason=str(ex),subsequent_calls=0))
            else:
                need(decision['verified_calls']==1 and not decision['challenge'] and sent==[(token,program(t)[k+1][2])],'bad decision')
                nextrow=seat[k+2];need(nextrow['id']==decision['next_id']==q['id']+1 and nextrow['op']=='click' and nextrow['arguments']['target']==decision['target']==sent[0][1]['target'],'wrong successor')
                need(q['received_ns']<decision['after_verify_ns']<=decision['next_tx_ns']==nextrow['sent_ns'],'early issue')
                need(nextrow['data']['receipt']['state']=='OBSERVED','unconfirmed successor')
                success+=1
            allrows[(t,label)]=(q,expected,k,prior)
    overlap=min(b for _,b in holds)-max(a for a,_ in holds)
    need(overlap==r['held_overlap_ns'] and overlap>0 and len(holds)==3 and len(faults)==3 and len(r['decisions'])==success+3,'coverage')
    return allrows,dict(confirmed_dependent_clicks=success,terminal_refusals=faults,three_way_held_overlap_ns=overlap,verified_files=6)
def negative_suite(ref,live,cat):
    out=[]
    def trial(name,t='A',label='second',mutate=None,rebind=True,expected_reason=None):
        row,e,k,prior=copy.deepcopy(live[(t,label)])
        r=row['data']['receipt'];v=row['data']['visual'];sent=[];catalog=cat.copy()
        if mutate:mutate(v,r,e,catalog)
        if rebind:bind(v)
        try:oracle.act_if_verified(v,r,e,catalog,lambda token,kwargs:sent.append([token,kwargs]))
        except ValueError as ex:
            need(not sent and (not expected_reason or str(ex)==expected_reason),'wrong reason: '+name+': '+str(ex))
            out.append(dict(case=name,reason=str(ex),would_send=len(sent)))
        else:raise RuntimeError('FALSE PASS: '+name)
    def update(**changes):return lambda v,r,e,c:v.update(changes)
    def swap(t,label):return lambda v,r,e,c:replace(v,crop_from(ref,t,label,v))
    for field,value in [('box_id',live[('B','second')][1]['box_id']),('generation',2),('broker_id','0'*32),('op_id','different-op'),('action','click'),('sequence',0)]:
        trial('visual_scope_'+field,mutate=update(**{field:value}))
    trial('wrong_generation_boolean',mutate=update(generation=True))
    trial('wrong_revision_rehashed',mutate=update(saved_revision=0))
    trial('old_visual_same_slot',mutate=lambda v,r,e,c:v.update(live[('A','first')][0]['data']['visual']))
    trial('old_sequence_both',mutate=lambda v,r,e,c:(v.update(sequence=e['after_sequence']),r.update(sequence=e['after_sequence'])))
    trial('receipt_unknown',mutate=lambda v,r,e,c:r.update(state='UNKNOWN'))
    trial('wrong_receipt_box',mutate=lambda v,r,e,c:r.update(box_id='7'*32))
    trial('bad_binding',mutate=update(binding_sha256='0'*64),rebind=False)
    trial('blank_payload',mutate=update(data=''))
    trial('mismatched_crop_origin',mutate=update(rect=[37,266,952,96]))
    trial('wrong_dimensions',mutate=update(size=[1023,640]))
    trial('full_same_slot_previous_text_rehashed',mutate=swap('A','first'),expected_reason='wrong rendered effect')
    trial('valid_later_text_same_slot_rehashed',label='first',mutate=swap('A','second'),expected_reason='wrong rendered effect')
    trial('only_letter_Q_changed_to_O',mutate=swap('B','second'),expected_reason='wrong rendered effect')
    trial('only_digit_1_changed_to_I',mutate=swap('C','second'),expected_reason='wrong rendered effect')
    trial('old_save_revision_1_for_2',label='save2',mutate=swap('A','save1'),expected_reason='wrong rendered effect')
    trial('newer_save_revision_2_for_1',label='save1',mutate=swap('A','save2'),expected_reason='wrong rendered effect')
    trial('unsaved_instead_of_saved',label='save2',mutate=swap('A','second'),expected_reason='wrong rendered effect')
    trial('neighbor_slider_32_instead_of_31',label='move',mutate=swap('B','move'),expected_reason='wrong rendered effect')
    trial('stale_slider_before_drag',label='move',mutate=swap('A','entry2'),expected_reason='wrong rendered effect')
    def wrong_piece(box):
        def change(v,r,e,c):
            im=decode(v);ground=crop_from(ref,'B','move',v);im.paste(ground.crop(box),box[:2])
            replace(v,im)
        return change
    trial('correct_label_wrong_track',label='move',mutate=wrong_piece((0,64,952,132)),expected_reason='wrong rendered effect')
    trial('correct_track_wrong_label',label='move',mutate=wrong_piece((0,0,952,64)),expected_reason='wrong rendered effect')
    def marker(v,r,e,c):
        im=crop_from(ref,'A','first',v);im.putpixel((2,2),(9,40,250,255));replace(v,im)
    trial('new_pixel_outside_unchanged_entry',mutate=marker,expected_reason='wrong rendered effect')
    trial('wrong_template_for_token',mutate=lambda v,r,e,c:c.update({e['token']:cat['type:Lá-7O-1']}),expected_reason='wrong rendered effect')
    trial('same_baseline_token',mutate=lambda v,r,e,c:e.update(previous_token=e['token']),expected_reason='unchanged requested effect')
    trial('correct_pixels_before_release',label='move',mutate=lambda v,r,e,c:v.update(rendered_ns=e['event_ns']-1),expected_reason='not post-effect')
    trial('correct_pixels_after_sample_window',label='move',mutate=lambda v,r,e,c:v.update(rendered_ns=e['sample'][1]+1))
    trial('correct_same_pixels_wrong_live_slot',label='first',mutate=lambda v,r,e,c:v.update(live[('C','first')][0]['data']['visual']),expected_reason='visual scope')
    # Receipt-event checks occur before the template verifier.
    for name in ('no_release','release_too_early','wrong_operation_target'):
        q,e,k,prior=copy.deepcopy(live[('A','move')])
        if name=='no_release':q['data']['events'].pop()
        if name=='release_too_early':
            events=q['data']['events'][-10:]
            for i,event in enumerate(events):event['time_ns']=events[0]['time_ns']+i*1_000_000
        if name=='wrong_operation_target':q['arguments']['value']=32
        try:expectation('A',k,q,{k:e[k] for k in ['box_id','generation']},e['broker_id'],prior)
        except ValueError as ex:out.append(dict(case=name,stage='independent_client_precheck',reason=str(ex),would_send=0))
        else:raise RuntimeError('missing app guard '+name)
    def raw(t,stage):return decode(live[(t,stage)][0]['data']['visual']).tobytes()
    same_text=raw('A','first')==raw('C','first')
    same_rev=raw('A','save1')==raw('B','save1')
    need(same_text and same_rev and prefix['A']!=prefix['B'],'scope limitation not reproduced')
    return dict(rejected=len(out),simulated_successors=sum(i['would_send'] for i in out),cases=out,
        limits=dict(same_text_different_box_same_rgba=same_text,different_text_same_save_revision_same_rgba=same_rev,
        implication='Trusted transport and expectation history are required. A Save status crop does not show file bytes.'))
def main(base):
    must(sha(Path(oracle.__file__).read_bytes())==ORACLE,'oracle drift')
    details={};client={};report={}
    for name in ('reference','context','live','altered'):
        client[name],report[name],details[name]=check_log(base/name,OLD if name=='reference' else NEW)
    cat,paired=reference_check(base/'reference',base/'context',client['reference'],client['context'],report['context']['checks'])
    live,check_live=replay_live(base/'live',client['live'],report['live'],cat)
    other,check_altered=replay_live(base/'altered',client['altered'],report['altered'],cat)
    print(json.dumps(dict(status='PASS_FINITE_COOPERATIVE_QT_ONLY',sources=dict(B2=OLD,visual20=NEW,verifier=ORACLE),
        scope=details,cold_comparison=paired,live=check_live,altered=check_altered,
        held_out=negative_suite(base/'reference',live,cat)),indent=2,ensure_ascii=False))
if __name__=='__main__':main(Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve())
