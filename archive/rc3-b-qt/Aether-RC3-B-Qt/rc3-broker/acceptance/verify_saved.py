"""RC3 supplemental acceptance: compare real ephemeral note bytes, not button counters."""
import asyncio,base64,hashlib,json,os,re,secrets,stat,sys,tempfile,time
from datetime import timedelta
from pathlib import Path

ME=Path(__file__).resolve()
HERE=ME.parent.parent
OUT=Path(sys.argv[1]).resolve()
SRC="3ec66f6fd50025e30b52aa17bd828f02fe761c25e6a0fb3331e73ea6511813e2"
WORKER="38f7c921e21d9fe86dc9a9d00b1a3c5c3c93e43ba96bbbd8451737f7a0e0d84b"
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def put(name,obj):
    temp=OUT/(name+".tmp")
    temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")
    temp.replace(OUT/name)


def require(test,msg):
    if not test:
        raise AssertionError(msg)


def pin():
    raw=(HERE/"SOURCE.sha256").read_bytes()
    require(sha(raw)==SRC,"wrong broker candidate")
    for line in raw.decode().splitlines():
        expected,path=line.split("  ")
        require(sha((HERE/path).read_bytes())==expected,"source changed: "+path)
    require(sha((HERE.parent/"graphics"/"_qt_worker.py").read_bytes())==WORKER,"different synthetic application")


def panel_fixture():
    sys.path.insert(0,str(HERE))
    from PyQt5.QtCore import Qt,QTimer
    from PyQt5.QtTest import QTest
    from control import serve
    text=(OUT/"challenge.txt").read_text()

    class Driver:
        def __init__(self,panel,broker):
            self.v=panel
            self.phase=0
            self.timer=QTimer()
            self.timer.timeout.connect(self.auto)
            self.timer.start(40)

        def auto(self):
            v=self.v
            if not v.frame:
                return
            if self.phase==0:
                v.note.setText(text)
                QTest.mouseClick(v.append,Qt.LeftButton)
                self.phase=1
            elif self.phase==1 and v.last.get("receipt",{}).get("action")=="append" and v.frame.get("last_receipt")==v.last["receipt"]:
                put("appended.json",v.last["receipt"])
                self.phase=2
            elif self.phase==2 and (OUT/"go-save").exists():
                QTest.mouseClick(v.save,Qt.LeftButton)
                self.phase=3
            elif self.phase==3 and v.last.get("receipt",{}).get("action")=="click" and v.frame.get("last_receipt")==v.last["receipt"]:
                put("panel-saved.json",v.last["receipt"])
                self.phase=4
            elif self.phase==4 and (OUT/"go-suffix").exists():
                v.note.setText("suffix")
                QTest.mouseClick(v.append,Qt.LeftButton)
                self.phase=5
            elif self.phase==5 and v.last.get("receipt",{}).get("action")=="append" and v.frame.get("last_receipt")==v.last["receipt"]:
                put("suffix.json",v.last["receipt"])
                self.timer.stop()

    put("closed.json",serve(show_panel=True,test_driver=Driver))


async def readout(name):
    deadline=time.monotonic()+12
    while not (OUT/name).is_file():
        if time.monotonic()>deadline:
            raise TimeoutError(name)
        await asyncio.sleep(.03)
    return json.loads((OUT/name).read_text())


async def assess():
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    pin()
    OUT.mkdir(mode=0o700,parents=True,exist_ok=False)
    token=secrets.token_hex(4)
    text="1234567890"*8
    suffix="suffix"
    addition=" + MCP · Tiếng Việt "+token
    (OUT/"challenge.txt").write_text(text)
    v1,v2=(text+"\n").encode(),(text+suffix+addition+"\n").encode()
    points=[]
    with tempfile.TemporaryDirectory(dir=OUT) as home:
        tmp=Path(home)/"scope"
        tmp.mkdir(mode=0o700)
        server=StdioServerParameters(command="/usr/bin/python3",
                args=["-I","-B",str(ME),str(OUT),"--widget-gate"],
                env={"HOME":home,"TMPDIR":str(tmp),"XDG_RUNTIME_DIR":home,"QT_QPA_PLATFORM":"offscreen",
                     "LANG":"C.UTF-8","PATH":"/usr/bin:/bin"})
        async with stdio_client(server) as streams:
            async with ClientSession(*streams,read_timeout_seconds=timedelta(seconds=20)) as client:
                init=await client.initialize()
                require(init.serverInfo.name=="aether-shared-qt","wrong server")

                async def call(name,**params):
                    response=await client.call_tool("aether_"+name,params)
                    data=json.loads(response.content[0].text)
                    require(not response.isError,str(data))
                    if name=="capture":
                        img=base64.b64decode(response.content[1].data,validate=True)
                        require(sha(img)==data["sha256"],"screenshot integrity")
                        (OUT/(str(len(points)+1)+".png")).write_bytes(img)
                    return data

                box=await call("provision",task="Save bytes · "+token,op_id="p")
                ref={"box_id":box["box_id"],"generation":box["generation"]}
                require(re.fullmatch("[a-f0-9]{32}",ref["box_id"]),"invalid fixture id")
                # Trusted verifier observes *only* its own new synthetic file, via a fixed
                # read-only path, not a tool that gives a remote client filesystem access.
                roots=list(tmp.glob("aether-broker-*/fleet"))
                require(len(roots)==1,"expected one private fleet")
                profile=roots[0]/ref["box_id"]
                file=profile/"home"/"work-note.txt"
                require(file.parent.resolve()==file.parent and file.parent.is_relative_to(tmp),"not our fixture")
                peer=await call("provision",task="Unchanged peer",op_id="peer")
                pref={k:peer[k] for k in ("box_id","generation")}
                require(re.fullmatch("[a-f0-9]{32}",pref["box_id"]) and pref["box_id"]!=ref["box_id"],"peer identity")
                peerfile=roots[0]/pref["box_id"]/"home"/"work-note.txt"
                require(peerfile.parent.resolve()==peerfile.parent,"peer profile changed")
                pnote="peer-"+secrets.token_hex(5)
                await call("click",**pref,op_id="peerfocus",target="entry")
                await call("type",**pref,op_id="peertype",text=pnote)
                await call("click",**pref,op_id="peersave",target="button")

                def sample(file=file):
                    try:
                        fd=os.open(file,os.O_RDONLY|os.O_NOFOLLOW)
                    except FileNotFoundError:
                        return None,None
                    with os.fdopen(fd,"rb") as f:
                        st=os.fstat(f.fileno())
                        require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_size<1024,"unexpected test file")
                        buf=f.read()
                        return buf,{"size":len(buf),"sha256":sha(buf),"mtime_ns":st.st_mtime_ns,
                                    "ctime_ns":st.st_ctime_ns,"inode":st.st_ino}

                peer_bytes,peer_meta=sample(peerfile)
                require(peer_bytes==(pnote+"\n").encode(),"incorrect peer note")
                async def inspect(label,visible,expected,receipt,dirty,revision):
                    require(sample(peerfile)==(peer_bytes,peer_meta),label+": peer file changed")
                    first,meta=sample()
                    state=await call("observe",**ref)
                    capture=await call("capture",**ref)
                    require(first==expected and state["text"]==visible,label+": file vs live mismatch")
                    require(state["dirty"] is dirty and state["saved_revision"]==revision,label+": dirty or revision")
                    require(state["status_text"].startswith("Unsaved changes" if dirty else "Saved"),label+": misleading status")
                    require(capture["last_receipt"]==receipt and receipt["state"]=="OBSERVED",label+": wrong receipt")
                    require((await call("receipt",op_id=receipt["op_id"]))["receipt"]==receipt,label+": lookup")
                    require((first,meta)==sample(),label+": bytes or metadata changed during read")
                    if first is not None:
                        (OUT/(str(len(points)+1)+".saved")).write_bytes(first)
                    points.append({"step":label,"visible":visible,"readback":meta,
                                   "dirty":dirty,"revision":revision,"status":state["status_text"],
                                   "png_sha256":capture["sha256"],"receipt":receipt})

                await inspect("panel_edit_before_first_save",text,None,await readout("appended.json"),True,0)
                (OUT/"go-save").touch()
                await inspect("after_panel_save",text,v1,await readout("panel-saved.json"),False,1)
                (OUT/"go-suffix").touch()
                await inspect("panel_80_plus_suffix",text+suffix,v1,await readout("suffix.json"),True,1)
                require(points[-1]["visible"].index("suffix")==80,"suffix order")
                require(points[1]["readback"]==points[2]["readback"],"silent write during panel edit")
                await call("click",**ref,op_id="focus",target="entry")
                edit=await call("type",**ref,op_id="append-mcp",text=addition)
                await asyncio.sleep(.30)
                await inspect("mcp_edit_not_saved",text+suffix+addition,v1,edit["receipt"],True,1)
                require(points[1]["readback"]==points[3]["readback"],"silent write after MCP edit")
                saved=await call("click",**ref,op_id="save-mcp",target="button")
                await inspect("explicit_mcp_save",text+suffix+addition,v2,saved["receipt"],False,2)
                require(points[3]["readback"]["sha256"]!=points[4]["readback"]["sha256"],"second save did not change bytes")
                await call("destroy",**ref,op_id="destroy")
                require(not profile.exists(),"profile retained after destroy")
                require(sample(peerfile)==(peer_bytes,peer_meta),"peer file changed on destroy")
                require((await call("observe",**pref))["text"]==pnote,"surviving peer unavailable")
        teardown=await readout("closed.json")
        require(teardown["profiles"]==0 and not teardown["ledger"]["active_entries"] and
                not list(tmp.iterdir()),"teardown incomplete")
    (OUT/"go-save").unlink()
    (OUT/"go-suffix").unlink()
    pin()
    put("report.json",dict(status="PASS_EPHEMERAL_NOTE_BYTES_ONLY",broker_manifest=SRC,
          worker=WORKER,box=ref,points=points,cleanup=True,peer=pref,peer_unchanged=peer_meta,
          suffix_index=points[2]["visible"].index(suffix),
          limitation="Synthetic Qt note, current live process/profile only. No fsync, restart or desktop guarantee. "
                     "The byte comparison is independent of widget status and screenshot."))
    names=sorted(p.name for p in OUT.iterdir() if p.is_file())
    (OUT/"SHA256SUMS").write_text("".join(sha((OUT/n).read_bytes())+"  "+n+"\n" for n in names))
    print("PASS_EPHEMERAL_NOTE_BYTES_ONLY",[(s["step"],(s["readback"] or {}).get("size")) for s in points])


if __name__=="__main__":
    if sys.argv[2:]==["--widget-gate"]:
        panel_fixture()
    else:
        asyncio.run(assess())
