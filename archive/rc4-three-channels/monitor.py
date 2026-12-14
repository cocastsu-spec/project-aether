"""Passively sample only descendants of an unmodified scripted test."""
import argparse,hashlib,json,os,sys,time,subprocess
from pathlib import Path
import psutil
PIN='640aa51cd00a4ff68808189c5de709fb1565968a7f647a4d2d6c71445f0d8f6d'
def must(v,msg):
    if not v:raise RuntimeError(msg)
def ticks(pid):return int(Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19])
def link(pid,p):return os.readlink(f'/proc/{pid}/{p}')
def pipe_ends(pid):
    s=set()
    for fd in Path(f'/proc/{pid}/fd').iterdir():
        try:
            target=os.readlink(fd)
            if target.startswith('pipe:'):s.add(target)
        except OSError:continue
    return s
def proof(root,out):
    must(hashlib.sha256((root/'SOURCE.sha256').read_bytes()).hexdigest()==PIN,'source pin')
    subprocess.run(['sha256sum','-c','SOURCE.sha256','--quiet'],cwd=root,check=True)
    p=subprocess.Popen(['/usr/bin/python3','-I','-B','triad.py',str(out),'--exercise-fault'],cwd=root)
    parent=psutil.Process(p.pid)
    samples=0;seen={};matches=0;channels=set()
    while p.poll() is None:
        samples+=1
        try:
            ends=pipe_ends(p.pid)
            kids=parent.children(recursive=True)
        except (psutil.NoSuchProcess,OSError):break
        clients=[];apps=[]
        for q in kids:
            try:
                args=q.cmdline();pid=q.pid
                started=ticks(pid)
                tag='client' if args and args[-1].endswith('/seat.py') else ('app' if args and 'python' in args[0] and any(x.endswith('/payload0.py') for x in args) else 'wrapper')
                new=dict(pid=pid,parent=q.ppid(),start=started,tag=tag,pid_ns=link(pid,'ns/pid'),first_ns=time.monotonic_ns())
                if tag=='client':
                    pair=[link(pid,'fd/0'),link(pid,'fd/1')]
                    new['both_parent_pipes']=all(s in ends and s.startswith('pipe:') for s in pair)
                    if new['both_parent_pipes'] and new['parent']==p.pid:
                        clients.append(pid)
                        channels.update(pair)
                if tag=='app':apps.append(pid)
                key=(pid,started,tag)
                item=seen.setdefault(key,new)
                item['last_ns']=time.monotonic_ns()
                item['observations']=item.get('observations',0)+1
            except (psutil.NoSuchProcess,psutil.AccessDenied,OSError):pass
        if len(set(clients))==len(set(apps))==3:matches+=1
        time.sleep(.025)
    must(p.wait()==0,'gate did not finish')
    r=json.loads((out/'report.json').read_text())
    live=[]
    for pid,epoch,tag in seen:
        try:
            if ticks(pid)==epoch:live.append(pid)
        except OSError:pass
    detail=dict(launcher_pid=p.pid,instances=list(seen.values()),samples=samples,three_clients_plus_apps=matches,
                distinct_client_pipe_ends=len(channels),leftover_identifiers=live)
    file=out.with_suffix('.monitor.json')
    file.write_text(json.dumps(detail,indent=2)+'\n')
    must(not live and r['host_pid']==p.pid,'process cleanup')
    must(matches>0 and len(channels)==6,'client/app attribution')
    for owner,row in r['seats'].items():
        ident=row['identity'];w=ident['worker']
        must((ident['client_pid'],ident['client_start'],'client') in seen,'client missing')
        must((ident['leader_pid'],ident['leader_start'],'wrapper') in seen,'leader missing')
        found=[q for q in seen.values() if q['tag']=='app' and q['pid_ns']==w['pid_namespace'] and q['start']==w['worker_start_ticks']]
        must(len(found)==1,'app missing')
        seen[(ident['client_pid'],ident['client_start'],'client')]['seat']=owner
        found[0]['seat']=owner
        if owner!=r['fault']['seat']:
            must(found[0]['last_ns']>r['fault']['confirmed_ns'],'peer stopped early')
        else:must(found[0]['last_ns']<r['fault']['confirmed_ns'],'exit not reflected')
    detail['status']='PASS_SAMPLED_OWN_DESCENDANTS'
    file.write_text(json.dumps(detail,indent=2)+'\n')
    print(file,detail['samples'],matches,len(channels))
if __name__=='__main__':
    proof(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
