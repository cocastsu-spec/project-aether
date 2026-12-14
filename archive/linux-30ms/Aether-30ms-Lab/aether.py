#!/usr/bin/env python3
"""Aether 30 ms engineering preview. Local offline Qt fixtures only."""
import argparse, importlib.util, json, os, sys, subprocess as sp, tempfile, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from verify_data import PINS, read, sha, check, listing, tables, timing, csv_bytes
SYS = "/usr/bin/python3"
OPT, STUDY, QA = ROOT/"opt", ROOT/"measure", ROOT/"qa"


def command(py, script, *args, base=ROOT, timeout=120):
    p = sp.run([str(py),"-I","-B",str(script),*map(str,args)],cwd=base,text=True,capture_output=True,timeout=timeout)
    if p.returncode:
        raise RuntimeError(f"{Path(script).name} exited {p.returncode}:\n{p.stdout[-600:]}\n{p.stderr[-1600:]}")
    return p.stdout


def store(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


def new_dir(dest):
    dest = dest.expanduser().absolute()
    check(not dest.exists() and not dest.is_symlink(), "Choose a NEW destination")
    check(not dest.resolve().is_relative_to(ROOT), "Destination must be OUTSIDE this package")
    dest.mkdir(mode=0o700,parents=True)
    return dest


def integrity():
    data = listing(ROOT,"SHA256SUMS",True)
    for name,expected in PINS.items():
        tree=OPT/name
        check(sha(tree/"SOURCE.sha256")==expected,"Unexpected version: "+name)
        listing(tree,"SOURCE.sha256",True)
    for folder in [STUDY, QA, QA/"fault", QA/"control", OPT/"runs/candidate-fault", OPT/"runs/candidate-control"]:
        listing(folder,"SHA256SUMS",True)
    return data


def install(folder,files):
    dest=new_dir(folder)
    for key,stamp in list(files.items())+[("SHA256SUMS",sha(ROOT/"SHA256SUMS"))]:
        target=dest/key
        target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        with target.open("xb") as f:
            f.write((ROOT/key).read_bytes())
        check(sha(target)==stamp,"Bad copy: "+key)
    print(command(sys.executable,dest/"aether.py","check",base=dest),end="")
    print("Installed:",dest)


def check_patch():
    with tempfile.TemporaryDirectory() as tmp:
        source=Path(tmp)/"test"
        shutil.copytree(OPT/"baseline",source)
        p=sp.run(["patch","-p1","--batch","--forward","--fuzz=0","-i",str(OPT/"PERF30.patch")],
                 cwd=source,capture_output=True,text=True,timeout=20)
        check(not p.returncode and sha(source/"SOURCE.sha256")==PINS["candidate"],"Patch mismatch")
        listing(source,"SOURCE.sha256",True)


def negative():
    # Damage only isolated copies. Recompute their manifests so replay must check semantics.
    import importlib.util
    spec=importlib.util.spec_from_file_location("audit_fixture",QA/"review.py")
    reviewer=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reviewer)
    controls={"exit_code":"wrong self-exit", "reservations":"cleanup incomplete",
              "duplicate_issue":"duplicate slot", "clock":"clock summary", "save_bytes":"wrong bytes/order"}
    observed={}
    with tempfile.TemporaryDirectory() as tmp:
        for key,reason in controls.items():
            d=Path(tmp)/key
            shutil.copytree(QA/"fault",d)
            report=read(d/"report.json")
            if key=="exit_code":report["fault"]["exit_code"]=0
            if key=="reservations":report["final"]["ledger"]["active_entries"]=1
            if key=="duplicate_issue":report["duplicate_issue_denied"]=False
            if key=="clock":report["clock"]["samples"]+=1
            if key=="save_bytes":
                txt=next(d.glob("afterexit-*.txt"))
                txt.write_bytes(txt.read_bytes()+b"?")
            store(d/"report.json",report)
            (d/"SHA256SUMS").write_text("".join(sha(f)+"  "+f.name+"\n" for f in sorted(d.iterdir()) if f.name!="SHA256SUMS"))
            try: reviewer.audit(d)
            except ValueError as err:
                check(str(err)==reason,"Unexpected negative-control reason: "+str(err))
                observed[key]=str(err)
            else:
                raise ValueError("Undetected regression: "+key)
    return observed


def audit():
    run=command(sys.executable,STUDY/"verify.py")
    rejected=[line for line in run.splitlines() if line.startswith("Rejected negative control:")]
    check(len(rejected)==7,"Incomplete timing controls")
    for name,raw in tables(STUDY).items():
        check(raw==(ROOT/name).read_bytes(), "CSV mismatch: "+name)
    check(json.loads(command(sys.executable,QA/"review.py","fault","control",base=QA))==read(QA/"recheck.json"),"Triad review")
    check(json.loads(command(sys.executable,QA/"trace_check.py","old-gesture","new-gesture","fault","control",base=QA))
          ==read(QA/"trace_check.json"),"Gesture review")
    check(json.loads(command(sys.executable,OPT/"summarize.py"))==read(OPT/"summary.json"),"Developer traces")
    extra=negative()
    return dict(status="PASS_RECORDED_QT_EVIDENCE",sample_rows=1296,archived_timing_images=48,
                timing_negative_controls=rejected,qa_negative_controls=extra,
                independent_calls=sum(s["calls"] for s in read(QA/"recheck.json").values()))


def outputs(dest):
    paths=sorted(p for p in dest.rglob("*") if p.is_file())
    (dest/"SHA256SUMS").write_text("".join(sha(f)+"  "+f.relative_to(dest).as_posix()+"\n" for f in paths))
    listing(dest,"SHA256SUMS",True)


def live(dest, samples, full):
    check(sys.platform.startswith("linux") and Path(SYS).is_file(),"Requires Linux and /usr/bin/python3")
    check(importlib.util.find_spec("psutil") and importlib.util.find_spec("PIL"),"Use Python with psutil + Pillow; see README.md")
    evidence=audit()
    check_patch()
    out=new_dir(dest)
    store(out/"archived-checks.json",evidence)
    for mode in ("fault","control"):
        print("Testing:",mode,flush=True)
        flags=["--exercise-fault"] if mode=="fault" else []
        command(SYS,OPT/"candidate/triad.py",out/mode,*flags)
        listing(out/mode,"SHA256SUMS",True)
    qa=json.loads(command(sys.executable,QA/"review.py","fault","control",base=out))
    store(out/"recheck.json",qa)
    for tag,name in (("baseline","old-gesture"),("candidate","new-gesture")):
        print("Gesture:",tag,flush=True)
        command(sys.executable,QA/"gesture.py",OPT/tag,out/name)
    trace=json.loads(command(sys.executable,QA/"trace_check.py","old-gesture","new-gesture","fault","control",base=out))
    store(out/"trace_check.json",trace)
    rows=[];table=[]; results={}
    schedule=[("baseline",10),("candidate",10)]
    if full:schedule.extend([("candidate",0),("baseline",0)])
    for variant,offset in schedule:
        name=variant+"120"+("_sync" if offset==0 else "")
        print("Measuring:",name,str(samples),"+ 6 warmups",flush=True)
        folder=out/name
        command(SYS,STUDY/"latency.py",OPT/variant,folder,samples,120,offset,timeout=180)
        records,stats=timing(folder,variant,samples,offset,True)
        rows.extend(records);table.extend(stats)
        results[name]={r["action"]:r["p95"] for r in stats if r["metric_ms"]=="event"}
    (out/"observations.csv").write_bytes(csv_bytes(rows))
    (out/"percentiles.csv").write_bytes(csv_bytes(table))
    report=dict(status="REPLAY_COMPLETED_NOT_A_LATENCY_GUARANTEE",timed_per_action=samples,
                event_ms_p95=results,patch_rebuild="identical to candidate",timing_denominator=len(rows),
                trace_checks=sorted(trace),scope="scripted Qt only; no hardware desktop or model")
    store(out/"report.json",report)
    outputs(out)
    integrity()
    return report


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    for name in ("check","audit","patch-test"):sub.add_parser(name)
    for name in ("install","replay"):
        p=sub.add_parser(name)
        p.add_argument("destination",type=Path)
        if name=="replay":p.add_argument("--full",action="store_true")
    a=parser.parse_args()
    files=integrity()
    if a.cmd=="check":
        print("Hashes OK:",len(files),"files. Integrity only, not a signature.")
    elif a.cmd=="install":install(a.destination,files)
    elif a.cmd=="patch-test":
        check_patch();print("Clean patch application matches every candidate file.")
    else:
        result=audit() if a.cmd=="audit" else live(a.destination,108 if a.full else 6,a.full)
        print(json.dumps(result,indent=2))

if __name__=="__main__":
    try: main()
    except (OSError, ValueError, RuntimeError, sp.SubprocessError) as e:
        raise SystemExit(str(e))
