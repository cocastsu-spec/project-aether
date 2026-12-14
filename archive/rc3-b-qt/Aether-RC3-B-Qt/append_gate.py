"""Independent real-panel append regression. A failing sample exits nonzero."""
import argparse,os,sys,tempfile,time,json
from pathlib import Path
from hashlib import sha256
os.environ["QT_QPA_PLATFORM"]="offscreen"
from PyQt5.QtWidgets import QApplication
from PyQt5.QtTest import QTest
from PyQt5.QtCore import Qt

p=argparse.ArgumentParser()
p.add_argument("root",type=Path)
p.add_argument("out",type=Path)
args=p.parse_args()
os.umask(0o077)
out=args.out.resolve()
out.mkdir(mode=0o700,parents=True,exist_ok=False)
root=args.root.resolve()
sys.path.insert(0,str(root/"rc3-broker"))
from broker import Broker
from console import Panel

def wait(test):
    until=time.monotonic()+8
    while not test():
        if time.monotonic()>until:
            raise TimeoutError("Qt feedback not observed")
        QTest.qWait(25)

def require(value):
    if not value:
        raise AssertionError("Fixture not ready")
data={"source":{str(k):sha256((root/k).read_bytes()).hexdigest()
       for k in ("rc3-broker/broker.py","rc3-broker/console.py","graphics/_qt_worker.py")}}
with tempfile.TemporaryDirectory(dir=out) as tmp:
    os.environ["XDG_RUNTIME_DIR"]=tmp
    app=QApplication(["Aether panel regression"])
    b=Broker(Path(tmp)/"fleet")
    ui,mcp=b.pair()
    view=Panel(ui)
    view.show()
    try:
        box=mcp.call("provision",task="Kiểm tra nối cuối",op_id="test")[0]
        ref={k:box[k] for k in ("box_id","generation")}
        wait(view.note.isEnabled)
        initial="1234567890"*8
        data["initial"]=initial
        data["suffix"]="suffix"
        data["receipts"]=[]
        for fragment in [initial,data["suffix"]]:
            prior=view.last.get("receipt",{}).get("op_id")
            view.note.setFocus()
            QTest.keyClicks(view.note,fragment)
            wait(view.append.isEnabled)
            QTest.mouseClick(view.append,Qt.LeftButton)
            wait(lambda: view.last.get("receipt",{}).get("op_id") not in (None,prior)
                  and view.frame.get("last_receipt")==view.last["receipt"])
            data["receipts"].append(view.last["receipt"])
            wait(view.note.isEnabled)
        observed=mcp.call("observe",**ref)[0]
        require(view.grab().save(str(out/"panel.png")))
        data.update(observed=observed["text"],expected=initial+data["suffix"],
                    suffix_position=observed["text"].index(data["suffix"]),expected_position=len(initial))
        data["status"]="PASS" if data["observed"]==data["expected"] else "FAIL"
    finally:
        view.timer.stop()
        view.close()
        result=b.close()
        data["profiles"]=result["profiles"]
        data["active_reservations"]=result["ledger"]["active_entries"]
    require(data["profiles"]==data["active_reservations"]==0)
(out/"report.json").write_text(json.dumps(data,indent=2)+"\n")
print(json.dumps(data))
if data["status"]!="PASS":
    raise SystemExit(1)
