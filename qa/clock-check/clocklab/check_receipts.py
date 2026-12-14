"""Match the independent submissions as relayed directly by three participating operators."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from protocol import read,sha,check,S
from replay import verify
def confirm(d,receipts):
    result=verify(d)
    check(not result['scripted'],'scripted smoke cannot be accepted as a live operation')
    direct=read(receipts)
    check(sorted(direct)==list(S),'three independent operator submissions required')
    for t,receipt in direct.items():
        x=result['seats'][t]
        check(receipt['trial_sha']==x['trial_sha'] and receipt['decision_sha']==x['decision_sha'],'different direct receipt '+t)
        check(receipt['seen']==[row[2] for row in x['expected']],'different reported readback')
    result['independent_submission_hashes_matched']=6
    result['note']='Message-relayed hashes match. The shared worker filesystem is not an authenticated model-identity boundary.'
    return result
if __name__=='__main__':print(json.dumps(confirm(Path(sys.argv[1]),Path(sys.argv[2])),indent=2,ensure_ascii=False))
