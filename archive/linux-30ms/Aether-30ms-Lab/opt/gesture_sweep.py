"""Check real Qt press/release, held motion count, monotonic coordinates and work.
Measures direct Qt actor calls, *not* MCP wall latency. Uses no network/host display.
"""
from pathlib import Path
import json,math,sys,time,hashlib,resource
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
here=Path(__file__).resolve().parent
root=here/sys.argv[1]
sys.path.insert(0,str(root/'rc3-broker'))
from broker import Broker
DURATIONS=[100,120,250,500,1000,1760,2000,120,120,120,120,120,120,120]
def require(ok,m):
    if not ok:raise RuntimeError(m)
def child_cpu():
    c=resource.getrusage(resource.RUSAGE_CHILDREN)
    return c.ru_utime+c.ru_stime
before_self=time.process_time()
before_children=child_cpu()
beg=time.monotonic()
trace=[]
start_t=time.monotonic_ns()
with TemporaryDirectory(dir=here/'runs') as td:
    b=Broker(Path(td)/'fleet')
    try:
        clients={}
        for s in 'ABC':
            c=b.pair()[1]
            d,_=c.call('provision',op_id='start',task=f'gesture-{s}')
            clients[s]=(c,{'box_id':d['box_id'],'generation':d['generation']})
        actor_phase=time.process_time()
        def drag(s,i,ms,v):
            c,ref=clients[s]
            data,_=c.call('drag',**ref,duration_ms=ms,value=v,op_id=f'g{i}')
            r=data['receipt']; require(r['state']=='OBSERVED','receipt')
            events=[e for e in data['events'] if r['started_ns']<=e['time_ns']<=r['finished_ns']]
            require(events[0]['kind']=='press' and events[-1]['kind']=='release','endpoints')
            require(all(e['widget']=='slider' for e in events),'target')
            moves=events[1:-1]
            expect=math.ceil((ms/1000)*60) if root.name=='candidate' else round((ms/1000)*30)
            require(len(moves)==expect and all(x['kind']=='move' and x['buttons']&1 for x in moves),'move count')
            t=[e['time_ns'] for e in events]
            require(t==sorted(t),'event order')
            hold=(t[-1]-t[0])/1e6
            require(hold>=ms if root.name=='candidate' else True,'gesture shortened')
            xs=[e['x'] for e in events]
            ys=[e['y'] for e in events]
            require(xs==sorted(xs,reverse=(v==0)) and xs[-1]==xs[-2] and abs(xs[-1]-xs[0])>900,'wrong pointer coordinates')
            require(len(set(xs[1:-1]))==expect and len(set(ys))==1 and data['slider']==v,'wrong slider movement')
            return dict(seat=s,ms=ms,target=v,positions=xs,press_ns=t[0],release_ns=t[-1],first_changed_ns=t[1],
                        count=len(moves),hold_ms=round(hold,4),worker_event_json_bytes=len(json.dumps(events,separators=(',',':')).encode()))
        with ThreadPoolExecutor(max_workers=3) as pool:
            for i,ms in enumerate(DURATIONS):
                rows=[pool.submit(drag,s,i,ms,100 if i%2==0 else 0) for s in 'ABC']
                done=[f.result() for f in rows]
                common=(min(r['release_ns'] for r in done)-max(r['first_changed_ns'] for r in done))/1e6
                require(common>0,'serialized')
                trace.append({'round':i,'ms':ms,'common_ms':common,'records':done})
        actor_cpu=time.process_time()-actor_phase
        pids=[a.app.pid for a in b._actors.values()]
        full_histories={k:len(a.app.state()['events']) for k,a in b._actors.items()}
    finally:
        cleanup=b.close()
    require(cleanup['profiles']==cleanup['ledger']['active_entries']==0 and not cleanup['cleanup_pending'],'leaks')
results=[r for a in trace for r in a['records']]
info=dict(scope='three in-process actor clients, native Qt/offline; CPU estimates not served transport',source=hashlib.sha256((root/'SOURCE.sha256').read_bytes()).hexdigest(),
          gestures=len(results),moves=sum(r['count'] for r in results),event_bytes=sum(r['worker_event_json_bytes'] for r in results),
          children_cpu_s=round(child_cpu()-before_children,5),controller_cpu_s=round(time.process_time()-before_self,5),
          controller_gesture_cpu_s=round(actor_cpu,5),elapsed_s=round(time.monotonic()-beg,3),history_lengths=list(full_histories.values()),
          all_monotone=True,all_endpoints=True,every_triplet_overlapping=True,cleanup=cleanup)
print(json.dumps({k:v for k,v in info.items() if k!='cleanup'}),flush=True)
(here/'runs'/sys.argv[2]).write_text(json.dumps({'summary':info,'trace':trace},indent=2))
