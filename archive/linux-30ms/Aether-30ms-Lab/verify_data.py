"""Audit the independent run CSV against raw timestamped event logs, not a stopwatch around the benchmark."""
from __future__ import annotations
from collections import Counter
import csv, hashlib, io, json, math, statistics, struct
from pathlib import Path

PINS = {
    "baseline": "640aa51cd00a4ff68808189c5de709fb1565968a7f647a4d2d6c71445f0d8f6d",
    "candidate": "42888b669768ba89971918af35ce74b0075611fffc98f681113a1dc1f32d7931"
}
TIMING = "257bbfdb373418b3cba186f090bd35a0d17a22108f3e41274106d8daff8c97c7"
SCENARIOS = ("baseline120", "candidate120", "candidate120_sync", "baseline120_sync")
ROLES = ("click", "type", "drag")
PID = ("event", "receipt", "png_after_action", "png_decoded")


def check(ok, why):
    if not ok:
        raise ValueError(why)


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def read(f):
    return json.loads(f.read_text(encoding="utf8"))


def listing(root, name, full=False):
    entries = {}
    manifest = root / name
    check(manifest.is_file() and not manifest.is_symlink(), "Missing " + name)
    for line in manifest.read_text().splitlines():
        digest, key = line.split("  ", 1)
        key = key.removeprefix("./")
        f = root / key
        check(key not in entries and f.resolve() == f and f.is_relative_to(root)
              and all(k not in ("", ".", "..") for k in key.split("/"))
              and f.is_file() and sha(f) == digest, "Missing or changed: " + key)
        entries[key] = digest
    if full:
        for f in root.rglob("*"):
            check(not f.is_symlink(), "Unexpected link: " + f.name)
            if not f.is_dir() and f != manifest:
                check(f.relative_to(root).as_posix() in entries, "Unlisted file: " + f.name)
    return entries


def stats(xs):
    data = sorted(xs)
    rank = lambda q: round(data[math.ceil(len(data)*q)-1], 4)
    return dict(n=len(xs), p50=rank(.50), p95=rank(.95), p99=rank(.99), max=rank(1),
                sd=round(statistics.pstdev(data), 4), over30=sum(x>30 for x in data))


def capture(f, info):
    from PIL import Image
    check(f.is_file() and sha(f) == info["sha256"], "Frame digest " + f.name)
    with Image.open(f) as im:
        check(im.format == "PNG" and im.size == (1024,640), "Not a guest PNG")
        tag = hashlib.sha256(im.crop((21,80,975,206)).tobytes()).hexdigest()
        check(tag == info["identity"], "Image identity mismatch: "+f.name)


def timing(folder, variant, n, offset, all_frames=False):
    summary = read(folder/"summary.json")
    check(summary["status"]=="MEASURED_QT_ONLY" and summary["source"]==PINS[variant] and
          summary["test"]==TIMING and summary["duration_ms"]==120 and summary["offset_ms"]==offset
          and summary["target_n"]==n and summary["warmup"]==6, "Unexpected protocol: "+folder.name)
    check(summary["client_exit_codes"]==[0]*3 and summary["cleanup"]["profiles"]==0 and
          not summary["cleanup"]["cleanup_pending"] and not summary["cleanup"]["ledger"]["active_entries"],
          "Unconfirmed exit")
    initial = summary["initial"]
    check(set(initial)==set("ABC") and len({a["broker"] for a in initial.values()})==1 and
          len({a["grant"]["box_id"] for a in initial.values()})==3 and
          len({a["init"]["identity"] for a in initial.values()})==3, "Wrong client identities")
    frame_files = {}
    def remember(info, seat, label):
        fname = seat+"-"+str(label)+".png"
        check(info["file"]==fname and info["identity"]==initial[seat]["init"]["identity"] and
              fname not in frame_files, "Wrong capture association")
        frame_files[fname]=info
    for seat,first in initial.items():
        remember(first["init"],seat,"init")
    rows = [json.loads(s) for s in (folder/"events.jsonl").read_text().splitlines()]
    epochs = [json.loads(s) for s in (folder/"epochs.jsonl").read_text().splitlines()]
    check(len(rows)==3*(n+6)==summary["observed_actions"]==summary["planned_actions"]
          and len(epochs)==n+6==summary["finished_epochs"], "Incomplete timing run")
    out=[]
    for i, epoch in enumerate(epochs):
        starts, events, held, ends = {}, {}, [], {}
        motions = {}
        for j,rec in enumerate(rows[3*i:3*i+3]):
            seat, op = "ABC"[j], ROLES[(i+j)%3]
            a, event, reply, frame = rec["a"],rec["events"],rec["receipt"],rec["capture"]
            check(a["i"]==i and a["op"]==op and rec["s"]==seat and
                  rec["phase"]==("sample" if i>=6 else "warmup"), "Protocol rotation mismatch")
            check(reply["state"]=="OBSERVED" and reply["op_id"]==a["op_id"]=="op-"+seat+"-"+str(i)
                  and reply["box_id"]==initial[seat]["grant"]["box_id"] and
                  reply["broker_id"]==initial[seat]["broker"], "Missing receipt")
            tx, rx = rec["tx"], rec["rx"]
            count = 0
            if op=="click":
                check(event[0]["kind"]=="press" and event[0]["widget"]=="button", "Wrong click")
                target=event[0]
            if op=="type":
                chars=[v for v in event if v["widget"]=="entry" and v["kind"] in ("key","input") and v.get("text")]
                check(len(chars)==1 and chars[0]["text"]==a["payload"]["text"], "Wrong key")
                target=chars[0]
            if op=="drag":
                moves=[v for v in event if v["kind"]=="move" and v["widget"]=="slider" and v["buttons"]&1]
                count=len(moves)
                check(count==(4 if variant=="baseline" else 8) and event[0]["kind"]=="press"
                      and event[-1]["kind"]=="release" and rec["state"]["slider"]==a["payload"]["value"], "Drag semantics")
                target=next(v for v in moves if v["x"]!=event[0]["x"])
                held=[event[0]["time_ns"],event[-1]["time_ns"]]
                check(held[1]-held[0]>=120000000, "Hold shorter than 120 ms")
            mark = target["time_ns"]
            check(tx<=reply["accepted_ns"]<=reply["started_ns"]<=event[0]["time_ns"]<=mark<=
                  event[-1]["time_ns"]<=reply["finished_ns"]<=rx<=frame["tx"]<=frame["rx"]<=frame["validated"],
                  "Timing order")
            calc = dict(event=(mark-tx)/1e6, receipt=(rx-tx)/1e6, png_after_action=(frame["rx"]-tx)/1e6,
                        png_decoded=(frame["validated"]-tx)/1e6)
            check(all(rec["metrics"][k]==v for k,v in calc.items()), "Incorrect elapsed ms")
            remember(frame,seat,i)
            starts[op], events[op], ends[op] = tx, mark, rx
            if i>=6:
                out.append(dict(scenario=folder.name, trial=i-5, seat=seat, action=op, dispatch_ns=tx,
                                target_ns=mark, held_moves=count, **calc, png_sha256=frame["sha256"]))
        check(epoch["i"]==i and epoch["actual_hold"]==(held[1]-held[0])/1e6
              and epoch["both_peers_during_hold"]==all(held[0]<events[k]<held[1] for k in ("click","type"))
              and epoch["true_concurrency"]==all(starts[k]<ends["drag"] and ends[k]>starts["drag"] for k in ("click","type"))
              and epoch["event_skew"]==(max(events.values())-min(events.values()))/1e6, "Invalid epoch")
    table=[]
    for op in ROLES:
        for k in PID:
            result=stats([r[k] for r in out if r["action"]==op])
            check(result == summary[op][k], "Published percentiles do not match: "+folder.name+"/"+op+"/"+k)
            table.append(dict(scenario=folder.name, action=op, metric_ms=k, **result))
    for k in ("both_peers_during_hold","true_concurrency"):
        check(sum(e[k] for e in epochs[6:])==summary["epochs"][k], "Invalid overlap count")
    for k in ("event_skew","actual_hold"):
        check(stats([e[k] for e in epochs[6:]])==summary["epochs"][k], "Invalid spread")
    names=set(frame_files) if all_frames else {seat+"-"+str(i)+".png" for seat in "ABC" for i in ("init",6,60,113)}
    for key in sorted(names):
        capture(folder/"frames"/key,frame_files[key])
    return out, table


def csv_bytes(rows):
    buff=io.StringIO(newline="")
    writer=csv.DictWriter(buff,list(rows[0].keys()),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buff.getvalue().encode("utf8")


def tables(root, all_frames=False):
    observations, table = [], []
    check(sha(root/"latency.py")==TIMING, "Different timing harness")
    for run in SCENARIOS:
        version="candidate" if run.startswith("candidate") else "baseline"
        rec, rows = timing(root/run,version,108,0 if run.endswith("_sync") else 10,all_frames)
        observations.extend(rec)
        table.extend(rows)
    return {"observations.csv":csv_bytes(observations),"percentiles.csv":csv_bytes(table)}
