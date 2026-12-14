"""UI automation fixture for the cross-client gate; not part of control.py."""
import hashlib,json,os,sys
from pathlib import Path
from PyQt5.QtCore import Qt,QTimer
from PyQt5.QtTest import QTest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from control import serve

OUT=Path(sys.argv[1])
TEXT="Bảng điều khiển · 42"
NOW="panel-ready.json"


def save(name, obj):
    tmp=OUT/(name+".tmp")
    tmp.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n")
    tmp.rename(OUT/name)


class Drive:
    def __init__(self,panel,broker):
        self.panel=panel
        self.broker=broker
        self.timer=QTimer()
        self.timer.timeout.connect(self.step)
        self.timer.start(20)
        self.phase=0

    def step(self):
        v=self.panel
        if v.boxes.count()!=2 or not v.frame:
            return
        if self.phase==0:
            if v.frame["task"]!="Shared editor":
                return
            if v.frame.get("last_receipt",{}).get("op_id")!="focus":
                return
            save(NOW,{"frame":v.frame,"reservation":self.broker.status()})
            self.phase=1
        elif self.phase==1:
            receipt=v.client.call("receipt",op_id="moving")[0].get("receipt",{})
            if receipt.get("state")!="DISPATCHED":
                return
            self.phase=2
            QTimer.singleShot(160,self.enter)
        elif self.phase==3 and v.last.get("receipt",{}).get("action")=="append":
            self.append=v.last
            self.phase=4
            QTest.mouseClick(v.save,Qt.LeftButton)
        elif self.phase==4 and v.last.get("receipt",{}).get("action")=="click" and v.frame.get("last_receipt")==v.last["receipt"]:
            if not v.grab().save(str(OUT/"shared-panel.png")):
                raise RuntimeError("panel capture")
            frame=v.frame
            save("operator.json",{"frame":frame,"append":self.append,"save":v.last,
                 "same_receipt":v.client.call("receipt",op_id=v.last["receipt"]["op_id"])[0]})
            self.phase=5
        elif self.phase==5 and v.frame.get("last_receipt",{}).get("op_id")=="agent-typed":
            v.grab().save(str(OUT/"after-agent.png"))
            save("returned.json",{"frame":v.frame,"agent":v.client.call("receipt",op_id="agent-typed")[0]})
            self.timer.stop()

    def enter(self):
        v=self.panel
        v.note.setText(TEXT)
        QTest.mouseClick(v.append,Qt.LeftButton)
        self.phase=3


if __name__=="__main__":
    os.environ["QT_QPA_PLATFORM"]="offscreen"
    result=serve(show_panel=True,test_driver=Drive)
    save("teardown.json",result)
