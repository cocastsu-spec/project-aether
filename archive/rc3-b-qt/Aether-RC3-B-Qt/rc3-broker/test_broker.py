"""Independent local dispatch invariants; real offline Qt workers, no external services."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from broker import Broker, Cost
from control import Stream


class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.b=Broker(Path(self.tmp.name)/"live")
        self.panel,self.agent=self.b.pair()
        self.addCleanup(self.stop)

    def stop(self):
        r=self.b.close()
        self.assertEqual(r["profiles"],0)
        self.assertEqual(r["ledger"]["active_entries"],0)
        self.assertTrue(not any(r["ledger"]["reserved"].values()))

    def launch(self, tag="start"):
        d,_=self.agent.call("provision",task="Synthetic test",op_id=tag)
        self.assertNotIn("error",d)
        return {k:d[k] for k in ("box_id","generation")}

    def test_isolation_and_permissions(self):
        ref=self.launch()
        other,m=self.b.pair()
        for c in (other,m):
            self.assertEqual(c.call("list")[0]["boxes"],[])
            self.assertEqual(c.call("receipt",op_id="start")[0]["error"],"unknown_receipt")
            self.assertEqual(c.call("capture",**ref)[0]["error"],"unknown_box")
            self.assertEqual(c.call("click",op_id="foo",target="button",**ref)[0]["error"],"unknown_box")
        for method in ("provision","destroy"):
            self.assertEqual(self.panel.call(method,**ref,op_id="no")[0]["error"],"permission_denied")
        self.assertEqual(self.agent.call("capture",**ref,path="/not-needed")[0]["error"],"invalid_arguments")
        self.assertEqual(self.agent.call("click",**ref,op_id="blank",target="desktop")[0]["error"],"invalid_arguments")
        self.assertEqual(self.agent.call("drag",**ref,op_id="bad",duration_ms=10,value=99)[0]["error"],"invalid_arguments")
        self.assertEqual(self.agent.call("observe",**ref)[0]["save_clicks"],0)

    def test_replayed_and_stale(self):
        ref=self.launch()
        again=self.agent.call("provision",task="Synthetic test",op_id="start")[0]
        self.assertEqual(again["error"],"already_recorded")
        self.assertEqual(again["receipt"]["box_id"],ref["box_id"])
        self.assertEqual(len(self.agent.call("list")[0]["boxes"]),1)
        self.assertEqual(self.agent.call("destroy",box_id=ref["box_id"],generation=0,
                                         op_id="dead")[0]["error"],"stale_generation")
        self.assertEqual(self.panel.call("capture",**ref)[0]["generation"],1)
        self.agent.call("destroy",**ref,op_id="erase")
        after=self.panel.call("receipt",op_id="erase")[0]["receipt"]
        self.assertEqual(after["state"],"OBSERVED")
        self.assertEqual(self.agent.call("destroy",**ref,op_id="erase")[0]["receipt"],after)
        self.assertEqual(self.agent.call("capture",**ref)[0]["error"],"unknown_box")
        self.assertFalse(self.b.status()["active_entries"])

    def test_unknown_write_quarantines_one_actor_only(self):
        ref=self.launch()
        peer=self.launch("peer")
        actor=self.b._actors[ref["box_id"]]
        real=actor.app.click
        calls=[]
        def lost_ack(*args,**kwargs):
            real(*args,**kwargs)
            calls.append(1)
            raise TimeoutError("synthetic lost acknowledgement")
        with patch.object(actor.app,"click",lost_ack):
            d=self.agent.call("click",**ref,target="button",op_id="save")[0]
            self.assertEqual(d["receipt"]["state"],"UNKNOWN")
            self.assertTrue(d["quarantined"])
            self.assertEqual(self.panel.call("click",**ref,target="button",
                             op_id="save")[0]["error"],"already_recorded")
            self.assertEqual(self.agent.call("click",**ref,target="button",
                             op_id="another")[0]["error"],"quarantined")
            self.assertEqual(self.panel.call("capture",**ref)[0]["error"],"quarantined")
            self.assertEqual(len(calls),1)
        other=self.agent.call("click",**peer,target="button",op_id="other")[0]
        self.assertEqual(other["save_clicks"],1)
        self.assertEqual(self.agent.call("destroy",**ref,op_id="erase")[0]["state"],"destroyed")

    def test_overlap_with_paused_reader(self):
        # A private pipe with no reader progress must not hold the worker or peer.
        ref=self.launch()
        r,w=os.pipe()
        x,y=os.pipe()
        for fd in (r,w,x,y):
            self.addCleanup(os.close,fd)
        stream=Stream(self.agent,r,y,stall_timeout=1.0)
        thread=threading.Thread(target=stream.run,daemon=True)
        thread.start()
        self.addCleanup(thread.join,3)
        self.addCleanup(stream.cancel.set)
        def rpc(method,params,i=None):
            item=dict(jsonrpc="2.0",method=method,params=params)
            if i is not None:
                item["id"]=i
            os.write(w,(json.dumps(item)+"\n").encode())
        rpc("initialize",{"capabilities":{},"clientInfo":{"name":"test","version":"1"},
                          "protocolVersion":"2025-11-25"},0)
        rpc("notifications/initialized",{})
        for i in range(1,8):
            rpc("tools/call",{"name":"aether_capture","arguments":ref},i)
        time.sleep(.25)
        strike=self.panel.call("click",**ref,target="button",op_id="save")[0]
        self.assertEqual(strike["save_clicks"],1)
        self.assertTrue(thread.is_alive())
        self.assertTrue(stream.end.wait(4))
        self.assertEqual(stream.exit_reason,"stalled_writer")

    def test_conflicting_pending_id_and_fifo(self):
        ref=self.launch()
        first=self.agent.submit("drag",**ref,value=83,duration_ms=650,op_id="move")
        click=self.panel.submit("click",**ref,target="button",op_id="save")
        again=self.agent.call("click",**ref,target="button",op_id="save")[0]
        self.assertEqual(again["error"],"already_recorded")
        self.assertEqual(again["receipt"]["state"],"ENQUEUED")
        mismatch=self.agent.call("click",**ref,target="entry",op_id="save")[0]
        self.assertEqual(mismatch["error"],"op_id_conflict")
        drag=first.result(timeout=10)[0]
        saved=click.result(timeout=10)[0]
        self.assertEqual(saved["save_clicks"],1)
        self.assertEqual(saved["slider"],83)
        self.assertGreaterEqual(saved["receipt"]["started_ns"],drag["receipt"]["finished_ns"])
        self.assertEqual(saved["receipt"]["sequence"],drag["receipt"]["sequence"]+1)

    def test_long_append_cursor_selection_and_vietnamese(self):
        ref=self.launch()
        key=ref["box_id"]
        app=self.b._actors[key].app
        first="1234567890"*8
        self.panel.call("append",text=first,op_id="a",**ref)
        # Normal cursor/selection semantics remain available to the lower-level
        # Qt API; the higher-level tool explicitly promises append semantics.
        app.press("Home")
        app.press("Ctrl+A")
        data=self.agent.call("type",op_id="b",text="suffix",**ref)[0]
        self.assertEqual(data["text"],first+"suffix")
        self.assertTrue(data["dirty"])
        app.press("Ctrl+A")
        app.type_text("Tiếng Việt")
        self.assertEqual(app.state()["text"],"Tiếng Việt")
        app.press("Home")
        app.type_text("A")
        self.assertEqual(app.state()["text"],"ATiếng Việt")
        app.press("Home")
        tail=" · kiểm tra chữ"
        final=self.panel.call("append",text=tail,op_id="c",**ref)[0]
        self.assertEqual(final["text"],"ATiếng Việt"+tail)
        self.assertTrue(final["status_text"].startswith("Unsaved changes"))

    def test_failed_write_does_not_acknowledge_or_increment(self):
        ref=self.launch()
        actor=self.b._actors[ref["box_id"]]
        self.panel.call("append",text="Offline note",op_id="write",**ref)
        home=actor.box.path/"home"
        # A brand-new synthetic directory cannot be replaced by a regular file.
        target=home/"work-note.txt"
        target.mkdir()
        result=self.panel.call("click",target="button",op_id="failed-save",**ref)[0]
        self.assertTrue(result["quarantined"])
        self.assertEqual(result["receipt"]["state"],"UNKNOWN")
        state=actor.app.state()
        self.assertTrue(state["dirty"])
        self.assertEqual(state["saved_revision"],0)
        self.assertTrue(state["status_text"].startswith("Save failed"))
        self.assertTrue(target.is_dir())
        self.assertEqual(list(home.glob(".draft-*")),[])

    def test_budget_denial_before_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            b=Broker(Path(tmp)/"denied",limit=Cost())
            try:
                p,a=b.pair()
                with patch("graphics.Computer.__init__",side_effect=AssertionError("no launch")) as start:
                    result=a.call("provision",op_id="denied",task="Synthetic denial")[0]
                self.assertEqual(result["error"],"admission_denied")
                self.assertEqual(result["receipt"]["state"],"REJECTED")
                self.assertEqual(result["state"],"destroyed")
                self.assertFalse(start.called)
                self.assertFalse(p.call("list")[0]["boxes"])
                self.assertFalse(b.status()["active_entries"])
            finally:
                b.close()


if __name__=="__main__":
    unittest.main(verbosity=2)
