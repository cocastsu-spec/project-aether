"""Fixture-specific visual oracle. No permission to inject other input."""
from pathlib import Path
from PIL import Image
import base64,hashlib,json,zlib,io
RECT={'click':[36,510,952,72], 'type':[36,266,952,96], 'drag':[36,376,952,132]}
# Boxes in full-frame coordinates, right/bottom exclusive. Label, glyphs and slider.
CROP={'click':(46,525,978,581),'type':(46,279,737,349),'drag':(46,387,978,499)}
def ok(cond,kind):
    if not cond:raise ValueError(kind)
def sha(buf):return hashlib.sha256(buf).hexdigest()
def load(directory):
    d=json.loads((Path(directory)/'catalog.json').read_text())
    ok(len(set(d.values()))==len(d),'ambiguous catalog')
    return d
def digest(im,action,origin=(0,0)):
    x,y=origin
    l,t,r,b=CROP[action]
    ok(x<=l<r<=im.width+x and y<=t<b<=im.height+y,'viewport')
    return sha(im.crop((l-x,t-y,r-x,b-y)).convert('RGBA').tobytes())
def receipt_check(r,e):
    ok(all(r.get(k)==e[k] for k in ('box_id','generation','broker_id','op_id','action')),'receipt scope')
    ok(r['source']=='mcp' and r['state']=='OBSERVED' and type(r['generation'])==int and r.get('expected_generation')==e['generation'],'receipt state')
    ok(type(r['sequence'])==int and r['sequence']>e['after_sequence'],'stale sequence')
    ok(e['tx_ns']<=r['accepted_ns']<=r['started_ns']<=r['finished_ns'],'receipt order')
def pixels(im,origin,e,catalog):
    action=e['action'];token=e['token']
    ok(token.startswith(action+':') and token in catalog,'no visual reference')
    ok(token!=e['previous_token'],'unchanged requested effect')
    ok(digest(im,action,origin)==catalog[token],'wrong rendered effect')
    return token
def verify(visual,receipt,expected,catalog):
    e,r,v=expected,receipt,visual
    receipt_check(r,e)
    ok(isinstance(v,dict),'missing visual')
    ok(all(v.get(k)==r[k] for k in ('box_id','generation','broker_id','op_id','action','sequence')),'visual scope')
    ok(type(v['generation'])==type(v['sequence'])==int and type(v['rendered_ns'])==int and r['started_ns']<=v['rendered_ns']<=r['finished_ns'],'render clock')
    ok(v['size']==[1024,640] and v['format']=='RGBA8888' and v['codec']=='zlib-1' and v['rect']==RECT[e['action']],'visual format')
    meta={k:x for k,x in v.items() if k not in ('binding_sha256','data')}
    ok(sha(json.dumps(meta,sort_keys=True,separators=(',',':')).encode('ascii'))==v.get('binding_sha256'),'binding')
    a,b,c=e['sample']
    ok(r['started_ns']<=e['event_ns']<=a<=v['rendered_ns']<=b<=c<=r['finished_ns'],'not post-effect')
    ok(type(v['saved_revision'])==int and v['saved_revision']==e['saved_revision'],'revision')
    x,y,w,h=v['rect'];expected_len=w*h*4
    ok(isinstance(v['data'],str) and len(v['data'])<=2*expected_len,'payload cap')
    compressed=base64.b64decode(v['data'],validate=True)
    stream=zlib.decompressobj()
    try:raw=stream.decompress(compressed,expected_len+1)
    except zlib.error as ex:raise ValueError('bad pixels') from ex
    ok(len(raw)==expected_len and stream.eof and not stream.unused_data and not stream.unconsumed_tail and sha(raw)==v['sha256'],'integrity')
    frame=Image.frombytes('RGBA',(w,h),raw)
    return pixels(frame,(x,y),e,catalog)
def decide(token):
    return {'target':'button' if token.startswith('type:') else 'entry'}
def act_if_verified(visual, receipt, expected, catalog, send):
    token=verify(visual,receipt,expected,catalog)
    return send(token,decide(token))
