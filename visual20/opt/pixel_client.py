"""Client-side pixel gate for the local synthetic Qt note. Pure stdlib.

One instance per trusted, ordered MCP pipe. Never authorize retries from this
gate. A rejection means reacquire visual context and reconcile the receipt.
Hashes detect corruption, not a dishonest endpoint with authority to relabel.
"""
import base64, hashlib, json, time, zlib
from dataclasses import dataclass

REGIONS={("click","entry"):(36,266,952,96),("click","button"):(36,510,952,72),
         ("type",None):(36,266,952,96),("drag",None):(36,376,952,132)}
def sha(b): return hashlib.sha256(b).hexdigest()
class Unverified(ValueError): pass
def need(v,why):
    if not v: raise Unverified(why)
def integer(n): return type(n) is int and n>=0
@dataclass(frozen=True)
class Pixels:
    rect: tuple
    rgba: bytes
    sequence: int
    rendered_ns: int

class PixelGate:
    """Trusted local pipe, cached current grant and known visual expectation."""
    def __init__(self, *, broker_id, box_id, generation):
        need(isinstance(broker_id,str) and broker_id and isinstance(box_id,str)
             and box_id and integer(generation),"grant")
        self.identity=dict(broker_id=broker_id,box_id=box_id,generation=generation)
        self.sequence=-1; self.rendered_ns=-1

    def verify(self, reply, *, op_id, action, target=None, revision,
               sent_ns, expected_sha256):
        """expected_sha256 must come from a trusted *independent* visual reference.
        It is the digest of packed RGBA bytes for this ROI, not a PNG digest
        and not the digest declared by the incoming frame.
        """
        try:
            return self._verify(reply,op_id,action,target,revision,sent_ns,expected_sha256)
        except Unverified: raise
        except (KeyError,IndexError,TypeError,ValueError,AttributeError,zlib.error,OverflowError) as e:
            raise Unverified("malformed frame") from e

    def _verify(self,d,op_id,action,target,revision,sent_ns,expected):
        need("error" not in d and integer(revision) and integer(sent_ns),"request")
        r=d["receipt"]; f=d["visual"]; rect=REGIONS[action,target]
        need(r["state"]=="OBSERVED" and r["source"]=="mcp" and "error" not in r,"receipt")
        need(r["expected_generation"]==self.identity["generation"] and integer(r["expected_generation"]),"generation")
        for x in (r,f):
            need(integer(x["generation"]) and all(x[k]==v for k,v in self.identity.items()),"identity")
            need(x["op_id"]==op_id and x["action"]==action and integer(x["sequence"]),"operation")
        need(integer(d["generation"]) and d["generation"]==self.identity["generation"]
             and d["box_id"]==self.identity["box_id"],"envelope")
        need(r["sequence"]==f["sequence"]>self.sequence and f["rendered_ns"]>self.rendered_ns,"stale")
        need(integer(f["saved_revision"]) and integer(d["saved_revision"]) and
             f["saved_revision"]==d["saved_revision"]==revision,"revision")
        t0,t1,t2=d["sample"]
        marks=[sent_ns,r["accepted_ns"],r["started_ns"],t0,f["rendered_ns"],t1,t2,
               r["finished_ns"],time.monotonic_ns()]
        need(all(map(integer,marks)) and sorted(marks)==marks,"clock")
        need(tuple(f["rect"])==rect and f["size"]==[1024,640] and
             all(map(integer,f["rect"]+f["size"])) and f["format"]=="RGBA8888"
             and f["codec"]=="zlib-1","layout")
        meta={k:v for k,v in f.items() if k not in ("data","binding_sha256")}
        need(sha(json.dumps(meta,sort_keys=True,separators=(",",":")).encode("ascii"))
             ==f["binding_sha256"],"metadata")
        n=rect[2]*rect[3]*4
        need(isinstance(f["data"],str) and len(f["data"])<=2*n,"region budget")
        raw=base64.b64decode(f["data"],validate=True)
        decoder=zlib.decompressobj()
        rgba=decoder.decompress(raw,n+1)
        need(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail
             and len(rgba)==n,"payload")
        got=sha(rgba)
        need(got==f["sha256"],"pixels")
        need(got==expected,"wrong visual effect")
        self.sequence=r["sequence"]; self.rendered_ns=f["rendered_ns"]
        return Pixels(rect,rgba,self.sequence,self.rendered_ns)
