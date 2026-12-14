"""Optional real MCP Python SDK interoperability check. Runtime does not import mcp."""
import asyncio
import base64
from datetime import timedelta
import hashlib
import importlib.metadata
import json
from pathlib import Path
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).resolve().parent


async def main():
    with tempfile.TemporaryDirectory(dir=HERE) as scratch:
        server = StdioServerParameters(command="/usr/bin/python3",
                args=["-I", "-B", str(HERE/"server.py"), "--owner", "sdk-test"],
                env={"TMPDIR":scratch, "PATH":"/usr/bin:/bin", "LANG":"C.UTF-8"})
        async with stdio_client(server) as streams:
            async with ClientSession(*streams, read_timeout_seconds=timedelta(seconds=15)) as session:
                init = await session.initialize()
                names = [t.name for t in (await session.list_tools()).tools]
                if init.protocolVersion != "2025-11-25" or "aether_click" not in names:
                    raise RuntimeError("Incorrect protocol or catalog")
                async def call(name, **kw):
                    result = await session.call_tool("aether_"+name, kw)
                    if result.isError:
                        raise RuntimeError(result.content[0].text)
                    return json.loads(result.content[0].text)
                created = await call("create", task="SDK check", profile="note-qt-offline")
                box = {"box_id":created["box_id"], "generation":created["generation"]}
                box["generation"] = (await call("start", **box))["generation"]
                await call("click", target="entry", **box)
                typed = await call("type", text="Private SDK check", **box)
                got = await session.call_tool("aether_capture", box)
                meta = json.loads(got.content[0].text)
                image = got.content[1]
                raw = base64.b64decode(image.data, validate=True)
                if got.isError or image.mimeType != "image/png" or typed["text"] != "Private SDK check":
                    raise RuntimeError("Wrong response")
                if meta["sha256"] != hashlib.sha256(raw).hexdigest() or meta["box_id"] != box["box_id"]:
                    raise RuntimeError("Capture mismatch")
                stopped = await call("stop", **box)
                destroyed = await call("destroy", **box)
                if stopped["state"] != "stopped" or destroyed["state"] != "destroyed":
                    raise RuntimeError("Unexpected lifecycle")
        if list(Path(scratch).iterdir()):
            raise RuntimeError("Temporary profiles remain")
        print(json.dumps({"status":"PASS_MCP_PYTHON_SDK_SMOKE_ONLY",
                          "mcp":importlib.metadata.version("mcp"), "protocol":init.protocolVersion,
                          "catalog":names, "png_sha256":meta["sha256"], "cleanup":True}))


if __name__ == "__main__":
    asyncio.run(main())
