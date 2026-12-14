"""Three separate private stdio MCP session clients using the installed public Stream."""
from concurrent.futures import ThreadPoolExecutor
import base64,os,json,time,threading
class Pipe:
    def __init__(self,client,tag,out):
        from control import Stream
        self.seq=0;self.work=ThreadPoolExecutor(max_workers=1)
        self.trace=(out/(tag+'-wire.jsonl')).open('xb')
        r,self.sender=os.pipe()
        reader,w=os.pipe()
        self.receiver=os.fdopen(reader,'rb')
        self.transport=Stream(client,r,w)
        self.thread=threading.Thread(target=self.transport.run,daemon=True)
        self.thread.start()
        self.exchange('initialize',dict(protocolVersion='2025-11-25',capabilities={},clientInfo={'name':'observer','version':'1'}))
        self.exchange('notifications/initialized',{},True)
        self.exchange('tools/list',{})
    def exchange(self,method,params,notification=False):
        req=dict(jsonrpc='2.0',method=method,params=params)
        if not notification:self.seq+=1;req.update(id=self.seq)
        raw=(json.dumps(req)+'\n').encode()
        if os.write(self.sender,raw)!=len(raw):raise RuntimeError('request write')
        self.trace.write(raw)
        if notification:return
        raw=self.receiver.readline(2**21)
        self.trace.write(raw)
        pkt=json.loads(raw)
        if 'result' not in pkt or pkt['id']!=self.seq:raise RuntimeError('reply')
        return pkt['result']
    def call(self,name,args):
        d=self.exchange('tools/call',dict(name='aether_'+name,arguments=args))
        data=json.loads(d['content'][0]['text'])
        png=base64.b64decode(d['content'][1]['data'],validate=True) if len(d['content'])==2 else None
        return data,png
    def submit(self,name,**args):return self.work.submit(self.call,name,args)
    def close(self):
        self.work.shutdown(wait=True);os.close(self.sender)
        self.thread.join(10)
        self.receiver.close();self.trace.close()
        if self.thread.is_alive() or self.transport.exit_reason!='eof':raise RuntimeError('channel cleanup')
        os.close(self.transport.read_fd);os.close(self.transport.write_fd)
