"""Release regression, synthetic broker only: no guest, process adoption or live effects."""
from pathlib import Path
import hashlib, json, sys, tempfile
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'rc2-recovery'))
from recovery import Journal, Refused, Unconfirmed, nonce

def require(ok, why):
    if not ok:
        raise AssertionError(why)

def rejected(fn):
    try: fn()
    except (Unconfirmed,Refused): return True
    raise AssertionError('Uncertain state admitted new work')

def run(directory):
    j=Journal(directory)
    ticket=j.create('tracker','synthetic-only')
    j.transition(ticket,'ARMED','STARTING')
    j.transition(ticket,'STARTING','READY',synthetic=True)
    uncertain=nonce()
    queued=nonce()
    j.submit(ticket,uncertain,'SAVE')
    j.submit(ticket,queued,'SAVE')
    require(j.claim(ticket)==(uncertain,'SAVE'),'Missing dispatch')
    require(j.reconcile(ticket,timeout=.12)['observed']=='UNKNOWN','Expected UNKNOWN')
    reopened=Journal(directory)
    require(reopened.receipt(ticket,uncertain) is None, 'Ambiguous operation received an invented result')
    require(reopened.receipt(ticket,queued)['outcome']=='CANCELLED','Pending mutation not cancelled')
    rejected(lambda:reopened.submit(ticket,nonce(),'SAVE'))
    rejected(lambda:reopened.submit(ticket,nonce(),'CLOSE'))
    rejected(lambda:reopened.claim(ticket))
    rejected(lambda:reopened.create('new','new',previous=ticket))
    initial_names=[r['name'] for r in reopened.history(ticket)]
    require('QUARANTINED' in initial_names and initial_names.count('DISPATCHED')==1, 'No persistent fence')
    # Simulate the original owner's late, trusted receipt. It must not clear quarantine.
    reopened.applied(ticket,uncertain,{'synthetic':'receipt'})
    reopened=Journal(directory)
    require(reopened.receipt(ticket,uncertain)['outcome']=='OBSERVED','Did not retain late receipt')
    rejected(lambda:reopened.submit(ticket,nonce(),'SAVE'))
    rejected(lambda:reopened.claim(ticket))
    names=[r['name'] for r in reopened.history(ticket)]
    require(names==initial_names+['OBSERVED'],'New queued action or duplicate dispatch')
    return {'status':'PASS_OWNED_SYNTHETIC_JOURNAL_ONLY','observed':'UNKNOWN','events':names,
            'new_mutation':'BLOCKED_AFTER_REOPEN_AND_AFTER_LATE_RECEIPT',
            'scope':'In-process synthetic dispositions only; not a host-crash recovery test.',
            'recovery_sha256':hashlib.sha256((ROOT/'rc2-recovery/recovery.py').read_bytes()).hexdigest()}
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(run(Path(tmp))))
