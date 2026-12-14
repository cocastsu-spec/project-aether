"""Synthetic state-machine fault tests plus one real offline Qt replay."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from recovery import Journal, Refused, Unconfirmed, nonce
from verify import exercise, launch, result

CLEAN={'worker_reaped':True,'profile_absent':True,'fleet_empty':True}


class JournalChecks(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=HERE,prefix='.test-')
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)
        self.j=Journal(self.home)
        self.t=self.j.create('one','sample')
        self.op=nonce()

    def ready(self):
        self.j.transition(self.t,'ARMED','STARTING')
        self.j.transition(self.t,'STARTING','READY',mock=True)

    def test_atomic_guardian_claim(self):
        def claim(_):
            try:
                self.j.transition(self.t,'ARMED','STARTING')
                return True
            except Refused:
                return False
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(1,sum(pool.map(claim,range(4))))

    def test_signed_ticket_rotation_and_binding(self):
        self.ready()
        for change in ({'secret':'aa'*32},{'owner':'two'},{'task':'other'},
                       {'generation':5},{'instance':nonce()},{'logical_id':nonce()}):
            with self.assertRaises(Refused):
                self.j.submit(replace(self.t,**change),self.op,'SAVE')
        self.assertNotIn(self.t.secret,repr(self.t))
        self.assertNotIn(self.t.secret.encode(),self.j.db.read_bytes())
        with self.assertRaises(Refused):
            self.j.create('two','different',previous=self.t)
        self.j.finish(self.t,CLEAN,'test')
        self.assertEqual('CLOSED',self.j.reconcile(self.t)['observed'])
        new=self.j.create('two','different',previous=self.t)
        self.assertEqual(new.generation,2)
        self.assertNotEqual(new.secret,self.t.secret)
        with self.assertRaises(Refused):
            self.j.submit(self.t,self.op,'SAVE')

    def test_request_id_is_per_generation_and_payload_bound(self):
        self.ready()
        def submit(_):
            return self.j.submit(self.t,self.op,'SAVE')
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(['QUEUED']*4,list(pool.map(submit,range(4))))
        with self.assertRaises(Refused):
            self.j.submit(self.t,self.op,'CLOSE')
        self.assertEqual(self.j.claim(self.t),(self.op,'SAVE'))
        self.j.applied(self.t,self.op,{'clicks':1})
        self.assertEqual('OBSERVED',submit(0))
        self.assertIsNone(self.j.claim(self.t))
        self.assertEqual(len([r for r in self.j.history(self.t)
                              if r['name']=='DISPATCHED']),1)

    def test_request_authentication_fails_closed(self):
        self.ready()
        self.j.submit(self.t,self.op,'PROBE')
        with self.j.txn() as c:
            c.execute("UPDATE requests SET kind='CLOSE'")
        with self.assertRaises(Refused):
            self.j.claim(self.t)

    def test_expiry_never_dispatches(self):
        self.ready()
        self.j.submit(self.t,self.op,'SAVE',ttl=.001)
        time.sleep(.02)
        self.assertIsNone(self.j.claim(self.t))
        self.assertEqual(self.j.receipt(self.t,self.op)['outcome'],'EXPIRED')
        with self.assertRaises(Unconfirmed):
            self.j.call(self.t,'SAVE',self.op)

    def test_probes_are_fresh_and_receipt_bound(self):
        self.ready()
        with self.assertRaises(Refused):
            self.j.call(self.t,'PROBE',self.op)
        first,second=self.op,nonce()
        for op in (first,second):
            self.j.submit(self.t,op,'PROBE')
            self.j.claim(self.t)
            self.j.applied(self.t,op,{'mock':True})
        with self.j.txn() as c:
            previous=c.execute('SELECT receipt,proof FROM requests WHERE id=?',
                               (first,)).fetchone()
            c.execute('UPDATE requests SET receipt=?, proof=? WHERE id=?',
                      (*previous,second))
        with self.assertRaises(Refused):
            self.j.receipt(self.t,second)
        with self.j.txn() as c:
            c.execute("UPDATE requests SET receipt='{}' WHERE id=?",(first,))
        with self.assertRaises(Refused):
            self.j.receipt(self.t,first)

    def test_cleanup_pending_preserves_uncertainty_and_blocks_reuse(self):
        self.ready()
        later=nonce()
        self.j.submit(self.t,self.op,'SAVE')
        self.j.submit(self.t,later,'PROBE')
        self.j.claim(self.t)
        self.j.finish(self.t,{**CLEAN,'worker_reaped':False},'test')
        self.assertEqual('UNKNOWN',self.j.receipt(self.t,self.op)['outcome'])
        self.assertEqual('CANCELLED',self.j.receipt(self.t,later)['outcome'])
        self.assertEqual('CLEANUP_PENDING',self.j.history(self.t)[-1]['name'])
        self.assertEqual('CLEANUP_PENDING',self.j.reconcile(self.t)['observed'])
        with self.assertRaises(Refused):
            self.j.create('two','two',previous=self.t)
        with self.j.txn() as c:
            c.execute("UPDATE generations SET phase='CLOSED'")
        with self.assertRaises(Refused):
            self.j.create('two','two',previous=self.t)

    def test_no_pid_recovery_or_dispatch_retry_after_guardian_loss(self):
        # A synthetic guardian dies after committing intent; its diagnostic PID
        # deliberately names this harness rather than a worker. No guest here.
        result(launch('crash-synthetic',self.j,self.t,op=self.op,pretend_pid=os.getpid()),43)
        reopened=Journal(self.home)
        with patch('os.kill') as kill, patch('os.killpg') as killpg:
            self.assertEqual('UNKNOWN',reopened.reconcile(self.t,timeout=.1)['observed'])
            with self.assertRaises(Unconfirmed):
                reopened.call(self.t,'SAVE',self.op,timeout=.1)
            with self.assertRaises(Unconfirmed):
                reopened.claim(self.t)
            with self.assertRaises(Refused):
                reopened.transition(self.t,'ARMED','STARTING')
            with self.assertRaises(Refused):
                reopened.create('replacement','sample',previous=self.t)
            kill.assert_not_called()
            killpg.assert_not_called()
        self.assertEqual(len([r for r in reopened.history(self.t)
                              if r['name']=='DISPATCHED']),1)
        self.assertIsNone(reopened.receipt(self.t,self.op))

    def test_dead_guardian_refuses_fresh_mutation_even_after_another_reopen(self):
        result(launch('crash-synthetic',self.j,self.t,op=self.op,pretend_pid=os.getpid()),43)
        reopened=Journal(self.home)
        with self.assertRaises(Unconfirmed):
            reopened.submit(self.t,nonce(),'SAVE',ttl=.5)
        self.assertEqual('UNKNOWN',reopened.reconcile(self.t,timeout=.1)['observed'])
        for journal in (reopened,Journal(self.home)):
            for kind in ('SAVE','CLOSE'):
                new_op=nonce()
                with self.assertRaises(Unconfirmed):
                    journal.submit(self.t,new_op,kind,ttl=.5)
                self.assertFalse(any(e['op_id']==new_op for e in journal.history(self.t)))
            self.assertEqual('UNKNOWN',journal.reconcile(self.t,timeout=.1)['observed'])
            self.assertEqual(['QUARANTINED'],[e['name'] for e in journal.history(self.t)
                                              if e['name']=='QUARANTINED'])
        self.assertIsNone(reopened.receipt(self.t,self.op))

    def test_quarantine_cancels_queued_but_preserves_late_signed_result(self):
        self.ready()
        later=nonce()
        self.j.submit(self.t,self.op,'SAVE')
        self.j.submit(self.t,later,'SAVE')
        self.assertEqual((self.op,'SAVE'),self.j.claim(self.t))
        self.assertEqual('UNKNOWN',self.j.reconcile(self.t,timeout=.05)['observed'])
        self.assertEqual('CANCELLED',self.j.receipt(self.t,later)['outcome'])
        self.j.applied(self.t,self.op,{'mock':'late'})
        self.assertEqual('OBSERVED',self.j.receipt(self.t,self.op)['outcome'])
        with self.assertRaises(Unconfirmed):
            self.j.submit(self.t,nonce(),'SAVE')
        with self.assertRaises(Unconfirmed):
            self.j.claim(self.t)
        self.j.finish(self.t,CLEAN,'bounded-retirement')
        self.assertEqual('CLOSED',self.j.reconcile(self.t)['observed'])
        self.assertEqual('OBSERVED',self.j.receipt(self.t,self.op)['outcome'])
        self.assertEqual(2,self.j.create('two','two',previous=self.t).generation)

    def test_idle_ready_missing_challenge_is_persistently_quarantined(self):
        self.ready()
        self.assertEqual('UNKNOWN',self.j.reconcile(self.t,timeout=.05)['observed'])
        no_worker=Journal(self.home)
        before=no_worker.history(self.t)
        for kind in ('SAVE','CLOSE'):
            with self.assertRaises(Unconfirmed):
                no_worker.submit(self.t,nonce(),kind)
        self.assertEqual(before,no_worker.history(self.t))
        self.assertEqual('UNKNOWN',no_worker.reconcile(self.t,timeout=.05)['observed'])

    def test_unstarted_is_not_live(self):
        self.assertEqual('UNKNOWN',self.j.reconcile(self.t,timeout=.1)['observed'])

    def test_actual_controller_exit_and_qt_recovery(self):
        report=exercise(self.home)
        self.assertEqual('PASS_CONTROL_RESTART_QT_ONLY',report['status'])


if __name__=='__main__':
    unittest.main(verbosity=2)
