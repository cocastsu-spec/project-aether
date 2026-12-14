"""Exercise native Qt panel + MCP 1.29.0 client via actual private subprocess."""
import asyncio
import base64
from datetime import timedelta
import hashlib
import importlib.metadata
import json
from pathlib import Path
import sys
import tempfile
import time
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE=Path(__file__).resolve().parent
out=Path(sys.argv[1]).resolve()
out.mkdir(mode=0o700,parents=True,exist_ok=False)
checks=[]


def check(pred, what):
    if not pred:
        raise AssertionError(what)
    checks.append(what)


def ref(value):
    return {k:value[k] for k in ("box_id","generation")}


async def loadfile(name):
    until=time.monotonic()+12
    while not (out/name).exists():
        if time.monotonic()>until:
            raise TimeoutError(name)
        await asyncio.sleep(.025)
    return json.loads((out/name).read_text())


async def main():
    with tempfile.TemporaryDirectory(dir=out) as folder:
        home=Path(folder)
        tmp=home/"work"
        tmp.mkdir(mode=0o700)
        env={"HOME":folder,"LANG":"C.UTF-8","PATH":"/usr/bin:/bin",
             "TMPDIR":str(tmp),"XDG_RUNTIME_DIR":folder,"QT_QPA_PLATFORM":"offscreen"}
        server=StdioServerParameters(command="/usr/bin/python3",env=env,
                    args=["-I","-B",str(HERE/"fixture_panel.py"),str(out)])
        async with stdio_client(server) as streams:
            async with ClientSession(*streams,read_timeout_seconds=timedelta(seconds=20)) as client:
                init=await client.initialize()
                tools=[t.name for t in (await client.list_tools()).tools]
                check(init.protocolVersion=="2025-11-25" and init.serverInfo.name=="aether-shared-qt", "sdk_initialized")
                check("aether_receipt" in tools and "aether_append" not in tools,"scoped_catalog")
                async def call(action,fail=None,**kwargs):
                    answer=await client.call_tool("aether_"+action,kwargs)
                    data=json.loads(answer.content[0].text)
                    if fail:
                        check(answer.isError and data.get("error")==fail,fail)
                    elif answer.isError:
                        raise RuntimeError(str(data))
                    if not fail and action=="capture":
                        raw=base64.b64decode(answer.content[1].data,validate=True)
                        check(hashlib.sha256(raw).hexdigest()==data["sha256"] and raw.startswith(b"\x89PNG"),
                              "png_bound_to_mcp")
                        (out/(data["sha256"][:10]+".png")).write_bytes(raw)
                    return data
                caps=await call("capabilities")
                check(caps["profile"]=="qt-offline-1024x640" and caps["admission"]=="advisory" and not caps["desktop"] and not caps["durable_recovery"],"narrow_profile")
                a=ref(await call("provision",op_id="edit",task="Shared editor"))
                b=ref(await call("provision",op_id="slide",task="Progress monitor"))
                check(a["box_id"]!=b["box_id"] and a["generation"]==b["generation"]==1,"distinct_real_workers")
                focus=await call("click",op_id="focus",target="entry",**a)
                r=await loadfile("panel-ready.json")
                check(r["frame"]["last_receipt"]==focus["receipt"] and ref(r["frame"])==a,"same_box_and_receipt")
                check(r["reservation"]["active_entries"]==2 and r["reservation"]["reserved"]["mib"]==168,"two_active_ledger_reservations")
                moved=await call("drag",op_id="moving",value=78,duration_ms=1700,**b)
                ui=await loadfile("operator.json")
                saved=await call("observe",**a)
                captured=await call("capture",**a)
                check(saved["text"]=="Bảng điều khiển · 42" and saved["save_clicks"]==1 and saved["slider"]==0,"panel_action_observed_by_sdk")
                check(moved["slider"]==78 and moved["text"]=="" and moved["save_clicks"]==0,"peer_state_separate")
                check(captured["sha256"]==ui["frame"]["sha256"] and captured["box_id"]==a["box_id"],"same_frame_digest_across_ui_and_mcp")
                receipt=ui["save"]["receipt"]
                check(receipt["state"]=="OBSERVED" and receipt["source"]=="panel" and
                      (await call("receipt",op_id=receipt["op_id"]))["receipt"]==receipt==ui["same_receipt"]["receipt"],"same_panel_receipt_across_clients")
                changes=[x["time_ns"] for x in moved["events"] if x["widget"]=="slider" and x["kind"]=="move"]
                edits=[x["time_ns"] for x in saved["events"] if x["widget"]=="entry" and x["kind"] in ("key","input")]
                check(len(changes)>=30 and len(edits)>=10 and min(changes)<min(edits) and max(edits)<max(changes),"edit_inside_other_box_drag")
                check(receipt["sequence"]>ui["append"]["receipt"]["sequence"]>focus["receipt"]["sequence"],"shared_fifo")
                dupe=await call("click","already_recorded",op_id=receipt["op_id"],target="button",**a)
                check(dupe["receipt"]==receipt and (await call("observe",**a))["save_clicks"]==1,"exactly_one_click")
                await call("click","op_id_conflict",op_id=receipt["op_id"],target="entry",**a)
                await call("click","stale_generation",op_id="stale",target="button",box_id=a["box_id"],generation=0)
                await call("click",op_id="mf",target="entry",**a)
                typed=await call("type",op_id="agent-typed",text=" + MCP",**a)
                final=await call("capture",**a)
                back=await loadfile("returned.json")
                check(typed["text"].endswith(" + MCP") and typed["receipt"]==back["agent"]["receipt"]
                      and final["sha256"]==back["frame"]["sha256"]!=captured["sha256"],"reverse_live_update")
                destroyed=await call("destroy",op_id="close-peer",**b)
                check(destroyed["state"]=="destroyed" and (await call("observe",**a))["text"]==typed["text"],"destroy_one_peer_still_usable")
                await call("capture","unknown_box",**b)
        closed=await loadfile("teardown.json")
        check(closed["transport"]=="eof" and closed["profiles"]==0 and not closed["cleanup_pending"] and
              closed["ledger"]["active_entries"]==0 and not any(closed["ledger"]["reserved"].values())
              and not list(tmp.iterdir()),"eof_cleanup_zero_reservations")
        record={"status":"PASS_SHARED_COOPERATIVE_QT_ONLY","sdk":importlib.metadata.version("mcp"),
             "protocol":init.protocolVersion,"tools":tools,"capabilities":caps,"checks":checks,
             "slider_events":changes,"edit_events":edits,"worker_app":moved,
             "editor_observed":saved,"mcp_capture":captured,"panel_receipt":receipt,
             "after_agent_capture":final,"cleanup":closed}
        (out/"report.json").write_text(json.dumps(record,indent=2,ensure_ascii=False)+"\n")
        print(record["status"],len(checks),"checks",len(changes),"moves",len(edits),"edits")


if __name__=="__main__":
    asyncio.run(main())
