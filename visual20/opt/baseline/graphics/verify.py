"""Exercise concurrent real Qt application input, capture, media and cleanup.

Run from project root: python3 -m graphics.verify OUTPUT_DIR
"""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time

from runtime import Fleet
from . import Computer, GraphicsError


def require(ok, why):
    if not ok:
        raise AssertionError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save_json(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


def check_video(movie):
    info=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
        "-show_entries","stream=codec_name,width,height,duration,nb_frames","-of","json",str(movie)]))["streams"][0]
    hashes=subprocess.check_output(["ffmpeg","-loglevel","error","-threads","1","-i",str(movie),
        "-filter_threads","1","-vf","scale=200:-2","-threads","1","-f","framemd5","-"],text=True)
    values=[s.rsplit(",",1)[-1].strip() for s in hashes.splitlines() if s and not s.startswith("#")]
    info["unique_decoded_frames"]=len(set(values))
    require(len(values)==int(info["nb_frames"]) and len(set(values))>=4,"missing or static footage")
    return info


def center(rect):
    x,y,w,h=rect
    return x+w//2,y+h//2


def perform(cu,index,barrier,out):
    label=("a","b")[index]
    rects=cu.describe()["rects"]
    text=("Map the review flow","Verify the input trail")[index]
    for when in ("before",):
        snap=cu.screenshot(out/f"{label}-{when}.png")
        snap["path"]=Path(snap["path"]).name
        save_json(out/f"{label}-{when}.json",snap)
    cu.start_recording(fps=10)
    barrier.wait(timeout=5)
    for first in (0,1):
        if first==index:
            x,y,w,h=rects["slider"]
            cu.drag(x+10,y+h//2,x+round(w*(.72 if index==0 else .48)),y+h//2,duration=1.65)
        else:
            time.sleep(.2)
            cu.click(*center(rects["entry"]))
            cu.type_text(text,interval=.035)
            cu.click(*center(rects["button"]))
        barrier.wait(timeout=5)
    time.sleep(.25)
    end=cu.screenshot(out/f"{label}-after.png")
    end["path"]=Path(end["path"]).name
    save_json(out/f"{label}-after.json",end)
    video=cu.stop_recording()
    movie=out/f"{label}.mp4"
    shutil.copyfile(video["path"],movie)
    video["path"]=movie.name
    video["sha256"]=digest(movie.read_bytes())
    save_json(out/f"{label}-video.json",video)
    state=cu.state()
    require(state["text"]==text and state["clicks"]==1,"wrong note or click count")
    require((Path(cu.box.env["HOME"])/"work-note.txt").read_text()==text+"\n","wrong saved note")
    require(60<state["slider"]<80 if index==0 else 40<state["slider"]<60,"drag did not land")
    require(end["sha256"]!=snap["sha256"],"unchanged capture")
    save_json(out/f"{label}-state.json",state)
    return state


def observed_overlap(source,peer):
    drag=[e for e in source["events"] if e["widget"]=="slider"]
    start=next(e["time_ns"] for e in drag if e["kind"]=="press")
    end=next(e["time_ns"] for e in drag if e["kind"]=="release")
    independent=[e for e in peer["events"] if start<e["time_ns"]<end]
    keys=[e for e in independent if e["kind"]=="key" and e["widget"]=="entry"]
    moves=[e for e in drag if e["kind"]=="move" and e["buttons"]==1]
    saves=[e for e in independent if e["kind"]=="release" and e["widget"]=="button"]
    require(len(keys)==len(peer["text"]) and len(saves)==1 and len(moves)>3,"expected peer input during drag")
    require("".join(e["text"] for e in keys)==peer["text"],"unexpected peer keystrokes")
    require(any(keys[0]["time_ns"]<e["time_ns"]<keys[-1]["time_ns"] for e in moves),
            "moves were not observed while peer was typing")
    return dict(drag_box=source["box_id"],peer_box=peer["box_id"],
                drag_ms=round((end-start)/1e6,2),moves=len(moves),peer_keys=len(keys),peer_saves=len(saves))


def run(out, isolation="offline"):
    out=Path(out)
    out.mkdir(parents=True,exist_ok=False)
    results=dict(scope="cooperative qt-offscreen only",desktop=False,os_isolation=False,
                 status="INCOMPLETE",isolation=isolation,started_at_ns=time.time_ns())
    boxes=[]
    controllers=[]
    try:
        with tempfile.TemporaryDirectory(prefix="aether-controls-") as temp:
            fleet=Fleet(root=temp,isolation=isolation)
            try:
                for i,task in enumerate(("Review workflow","Input verification")):
                    box=fleet.create(owner=("Analyst","Verifier")[i],task=task,
                                     width=880,height=550,backend="qt-offscreen")
                    boxes.append(box)
                    box.start()
                    controllers.append(Computer(box))
                require(controllers[0].pid!=controllers[1].pid,"worker collision")
                results["surfaces"]=[dict(cu.describe(),controller_pid=cu.pid) for cu in controllers]
                barrier=threading.Barrier(2)
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures=[pool.submit(perform,c,i,barrier,out) for i,c in enumerate(controllers)]
                    a,b=[f.result() for f in futures]
                results["overlap"]=[observed_overlap(a,b),observed_overlap(b,a)]
                results["media"]=[check_video(out/f"{tag}.mp4") for tag in ("a","b")]
                controllers[0].close()
                boxes[0].stop()
                i=controllers[1]
                i.click(*center(i.describe()["rects"]["entry"]))
                i.type_text("!")
                require(i.state()["text"]==b["text"]+"!","peer lost after normal stop")
                results["peer_after_clean_stop"]=True
            finally:
                for c in controllers:
                    c.close()
                for box in boxes:
                    box.stop()
                    box.destroy()
                require(not any(Path(temp).glob("*/state.json")),"box directories retained")
                results["cleaned"]=all(c._child.poll() is not None for c in controllers)
                require(results["cleaned"],"worker still running")
            results["status"]="PASS_COOPERATIVE_QT_ONLY"
    except Exception as e:
        results["error"]=str(e)
        raise
    finally:
        results["ended_at_ns"]=time.time_ns()
        save_json(out/"result.json",results)
    print(json.dumps({k:results[k] for k in ("status","overlap","media","cleaned")},indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path,help="A new, non-existing evidence directory.")
    parser.add_argument("--isolation",choices=["offline","trusted-process"],default="offline")
    args=parser.parse_args()
    run(args.output,args.isolation)
