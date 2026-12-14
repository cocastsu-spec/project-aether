"""Tiny local command spool for *cooperating* test operators, not authenticated."""
import re,os,time,hashlib,json
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from pathlib import Path
S='ABC'
NAMES=dict(A='America/New_York',B='Australia/Lord_Howe',C='Pacific/Apia')
def check(ok,msg):
    if not ok:raise ValueError(msg)
def sha(v):return hashlib.sha256(v).hexdigest()
def publish(file,raw):
    check(not file.exists(),'already submitted: '+file.name)
    tmp=file.with_suffix(file.suffix+'.partial')
    with tmp.open('xb') as stream:stream.write(raw)
    os.rename(tmp,file)
def write(file,data):publish(file,(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode())
def read(file):return json.loads(file.read_text(encoding='utf8'))
def valid(t,stamp,minutes):
    check(t in S and type(minutes)==int and 1<=minutes<=100,'invalid arguments')
    prefix={'A':'2025-11-02 05:','B':'2025-04-05 14:','C':'2011-12-30 09:'}[t]
    check(re.fullmatch(prefix+'[0-5][0-9]',stamp) is not None,'use assigned hour')
    minute=int(stamp[-2:])
    check((t=='A' and minutes==60) or (t=='B' and minute>=30 and minutes==30) or (t=='C' and minutes>=60-minute),'interval must cross assigned boundary')
def independent(t,stamp,minutes):
    valid(t,stamp,minutes)
    start=datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
    zone=ZoneInfo(NAMES[t])
    result=[]
    for u in [start,start+timedelta(minutes=minutes)]:
        local=u.astimezone(zone)
        off=local.strftime('%z')
        result.append([u.strftime('%Y-%m-%d %H:%M'),NAMES[t],local.strftime('%Y-%m-%d %H:%M ')+off[:3]+':'+off[3:]])
    return result
def plan(folder,t,stamp,minutes):
    valid(t,stamp,minutes)
    return dict(seat=t,issued_ns=time.monotonic_ns(),context_sha=sha((folder/'start.png').read_bytes()),utc=stamp,minutes=minutes,
        actions=['click entry','type UTC','Ctrl+A','Ctrl+C','click destination','Ctrl+V','drag duration','click Compare'])
def choice(folder,t,verdict,a,b,note):
    check(verdict in ('export','reject') and 8<=len(note)<=600 and note.isprintable(),'verdict or note')
    check(all(1<=len(x)<=60 and x.isprintable() for x in (a,b)),'supply two observed local strings')
    return dict(seat=t,issued_ns=time.monotonic_ns(),context_sha=sha((folder/'comparison.png').read_bytes()),
                action=verdict,seen=[a,b],finding=note)
