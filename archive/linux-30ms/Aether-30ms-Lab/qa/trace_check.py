"""Read-only event/receipt trace recalculation; no broker import, no process work."""
import hashlib,json,sys
from pathlib import Path

OLD='640aa51cd00a4ff68808189c5de709fb1565968a7f647a4d2d6c71445f0d8f6d'
NEW='42888b669768ba89971918af35ce74b0075611fffc98f681113a1dc1f32d7931'
def require(ok,reason):
    if not ok:raise ValueError(reason)
def sha(blob):return hashlib.sha256(blob).hexdigest()
def rows(d):return [json.loads(line) for line in (d/'calls.jsonl').read_text(encoding='utf-8').splitlines()]
def read(d):return json.loads((d/'report.json').read_text(encoding='utf-8'))
def summarize(d):
    report=read(d)
    raw=rows(d)
    optimizer=report.get('manifest',report.get('source_manifest'))
    require(optimizer in (OLD,NEW),'unrecognized build')
    triad='source_manifest' in report
    samples=[]
    actual=[] if triad else json.loads((d/'application-events.json').read_text(encoding='utf-8'))
    typed='';missing=0;skipped=[]
    for row in raw:
        rec=row['data'].get('receipt',{})
        if rec.get('state')!='OBSERVED' or row['action'] not in ('type','click','drag') or row['data'].get('error'):continue
        if not triad and row['seat']!='A':continue
        events=row['data']['events'];args=row['arguments']
        require(rec['op_id']==args['op_id'] and rec['box_id']==args['box_id'],'wrong identity')
        require(all(rec['started_ns']<=e['time_ns']<=rec['finished_ns'] for e in events),'callback outside receipt')
        if not triad:
            full=[e for e in actual if rec['started_ns']<=e['time_ns']<=rec['finished_ns']]
            require(full[-128:]==events,'receipt omitted unexpected callback')
            skipped.extend(full[:-128])
        if row['action']=='type':
            edits=''.join(e['text'] for e in events if e['kind'] in ('key','input') and e.get('text'))
            require(edits==args['text'] and row['data']['text'].endswith(edits),'missing character')
            typed+=edits
        if row['action']=='click':
            require([e['kind'] for e in events]==['press','release'] and all(e['widget']==args['target'] for e in events),'click')
        if row['action']=='drag':
            ms=args['duration_ms']
            count={OLD:{120:4,1760:53,2000:60},NEW:{120:8,1760:106,2000:120}}[optimizer][ms]
            require([e['kind'] for e in events]==['press']+['move']*count+['release'],'move count')
            require(all(e['buttons']&1 for e in events[1:-1]) and all(e['widget']=='slider' for e in events),'not held')
            require(all(a['time_ns']<=b['time_ns'] for a,b in zip(events,events[1:])),'event time')
            hold=(events[-1]['time_ns']-events[0]['time_ns'])/1e6
            require(hold>=ms and row['data']['slider']==args['value'],'hold shortened or missed target')
            x=[e['x'] for e in events[1:-1]]
            require(len(set(x))==count and (x==sorted(x) or x==sorted(x,reverse=True)),'position interpolation')
            samples.append((ms,round(hold,4),count))
    require(len(samples)==(3 if triad else 7),'gesture coverage')
    if not triad:
        require([s[0] for s in samples]==[120]*6+[2000],'duration matrix')
        require(len(skipped)==1 and skipped[0]['kind']=='key' and skipped[0]['key']==16777233 and skipped[0]['text']=='','unexpected loss')
        require(sha((typed+'\n').encode())==report['file_sha256'] and len(typed)==319,'saved text changed')
        require(len(actual)==report['full_events_on_A'] and all(a['time_ns']<=b['time_ns'] for a,b in zip(actual,actual[1:])),'history mismatch')
        peer=report['peer']
        cap=sha((d/'peer-during-hold.png').read_bytes())
        require(cap==peer['sha256'] and peer['press_ns']<peer['request_ns']<peer['png_validated_ns']<peer['release_ns'],'not during real hold')
        require(any(x['seat']=='B' and x['action']=='capture' and x['data']['sha256']==cap and
                    peer['request_ns']<=x['received_ns']<=x['completed_ns']<=peer['png_validated_ns'] for x in raw),'no competing B capture')
        require(report['drained']==8 and min(report['queued_before'],report['queued_after'])>=2 and
                sum(x['action']=='capture' and x['seat']=='C' for x in raw)==8,'no slow reader')
        require(not report['leftover'] and not report['cleanup']['profiles'] and not report['cleanup']['cleanup_pending'] and
                report['cleanup']['ledger']['active_entries']==0 and report['eof']==[['C',2],['A',1],['B',0]],'cleanup incomplete')
    return dict(hold_ms_and_moves=samples,checked_typed_characters=len(typed),
                omitted_empty_end_control=len(skipped) if not triad else None,
                full_history_entries=len(actual) if not triad else None)
if __name__=='__main__':
    print(json.dumps({Path(p).name:summarize(Path(p)) for p in sys.argv[1:]},indent=2))
