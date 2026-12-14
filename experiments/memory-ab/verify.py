"""Recompute gates and ensure no boxes share live handles or results."""
from pathlib import Path
from PIL import Image
import math,sys,json,hashlib,statistics
base=Path(__file__).resolve().parent
assert not sys.flags.optimize
sha=lambda b:hashlib.sha256(b).hexdigest()
def read(tag):
    d=json.loads((base/(tag+'.json')).read_text())
    assert d['tag']==tag and len(d['rows'])==21
    assert d['clean'] and len(d['seen'])==9 and not d['leftover']
    assert d['cleanup']['profiles']==0 and d['cleanup']['ledger']['active_entries']==0
    assert d['pin']==('48d3f6fb5334346ecd61ca5598e1323cf84a23eafad35718a582c8b6ac1457c7' if tag[0]!='B' else '9708cd88a23c98d3ae898cf6c406fe6cfeeeea37b222207351c4930e2577267f')
    assert d['whole_cap']=='NOT_VERIFIED'
    assert len(set(r['box_id'] for r in d['rows']))==3
    for i,r in enumerate(d['rows']):
        assert (r['n'],r['j'])==(1+i//7,i%7)
        expected=('A3m8q1'+str(r['n']))[:r['j']+1]+'\n'
        assert r['bytes_sha']==sha(expected.encode()) and r['exact']
        if tag!='ref':
            assert ref['rows'][i]['roi']==r['roi']
            assert r['start_ns']<=r['rendered_ns']<=r['verified_ns']<=r['save_accepted_ns']<=r['save_finished_ns']
            assert r['dependent_ms']==(r['save_accepted_ns']-r['start_ns'])/1e6
    with Image.open(base/(tag+'-last.png')) as im:
        assert im.size==(1024,640)
        assert im.format=='PNG'
        last=[sha(im.crop(rect).convert('RGBA').tobytes()) for rect in [(36,266,988,362),(36,510,988,582)]]
        if tag=='ref':d['final_rois']=last
        else:assert last==ref['final_rois']
    for m in d['marks']:
        assert m['pid_count']==3*m['n']+1 and len(m['workers'])==3*m['n']
        for k in ['Pss','Rss','VmHWM']:
            assert m[k]==m['control'][k]+sum(w[k] for w in m['workers'])
    return d
ref=read('ref')
for g in ('A','B'):
    runs=[read(g+str(i)) for i in (1,2)]
    for n in (1,2,3,'all'):
        marks=[m for d in runs for m in d['marks'] if m['n']==n or n=='all']
        ms=sorted(r['dependent_ms'] for d in runs for r in d['rows'] if r['n']==n or n=='all')
        print(json.dumps(dict(variant=g,live=n,observations=len(ms),p50_ms=statistics.median(ms),p95_ms=ms[math.ceil(.95*len(ms))-1],max_ms=max(ms),over_20=sum(v>20 for v in ms),sample_max_PSS=max(r['Pss'] for r in marks),sample_max_RSS=max(r['Rss'] for r in marks),max_sum_individual_HWM=max(r['VmHWM'] for r in marks))))
