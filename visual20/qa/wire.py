#!/usr/bin/env python3
"""Regression probe of the bundled note and owned channels, not a latency benchmark."""
import base64,hashlib,io,json,math,os,select,sys,time
from pathlib import Path
from PIL import Image
OLD='40322e0fb3fe19ea1d0592892089dcec3e6e973747244006a2853073350a354b'
NEW='48d3f6fb5334346ecd61ca5598e1323cf84a23eafad35718a582c8b6ac1457c7'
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
        self.idx=0;self.log=[]
        self.send('initialize',dict(protocolVersion='2025-11-25',capabilities={},clientInfo=dict(name='qa',version='1')))
        must(self.read(1)['protocolVersion']=='2025-11-25','protocol')
        self.send('notifications/initialized',{},True)
        self.send('tools/call',dict(name='aether_capabilities',arguments={}))
        caps=self.recv(2)[0]
        g=caps['grant']
        must(g['seat']==seat and g['generation']==1 and caps['isolation']=='offline','scope')
        self.ref=dict(box_id=g['box_id'],generation=g['generation'])
        self.broker=caps["broker_id"]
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
        self.log.append(dict(seat=self.seat,id=self.idx+1,op=op,arguments=kw,sent_ns=now()))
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
        if self.log:
            item=self.log[-1];must(item["id"]==i,"unexpected reply");item.update(received_ns=now(),data=data)
        return data,png
    def cmd(self,op,**kw):
        return self.recv(self.start(op,**kw))[0]
    def close(self):
        self.ends.close()
        must(self.sess.closed.wait(8) and self.sess.final['reason']=='eof' and self.sess.final['state']=='destroyed','channel cleanup')

