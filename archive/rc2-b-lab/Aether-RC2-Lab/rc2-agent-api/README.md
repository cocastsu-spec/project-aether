# Aether Agent API · local preview

This is a **tools-only MCP stdio server** for one bundled synthetic Qt note application per box. It is **not** an OS desktop, browser, network endpoint, shell, general filesystem, credential broker, remote service or hostile-code sandbox. All profiles are temporary. Do not put secrets or real personal information in this demo; the channel can see the task labels, note text and pixels. Use one private subprocess per trusted agent.

## Run

Keep `rc2-agent-api/` alongside the installed `runtime/` and `graphics/` packages. Follow the runtime README for Debian Linux, private namespaces, Bubblewrap and system Python 3.11+ with PyQt5. This adapter always requests the offline profile. If it cannot launch, it does not switch to a trusted host process. Server and ordinary verifier have no new Python package dependencies.

From the release root:

```sh
/usr/bin/python3 -I -B rc2-agent-api/verify.py ./new-agent-proof
```

Choose a **new** output directory. Exit 0 writes `report.json`, `slider.png` and `editor.png`. The test starts two independent stdio processes with the *same* label and checks that they do not share boxes. It drives two separate note applications in one of those processes, checking that app-observed text events occurred within an ongoing drag on the other one. It also tests focus, invalid arguments, stale actions after restart, inline capture integrity, surviving peers, permission filtering and EOF cleanup. It does not measure total host capacity.

Optional interoperability test with the official MCP Python SDK (validated with package `mcp==1.29.0` in a separate Python environment; not bundled):

```sh
python3 -I -B rc2-agent-api/sdk_verify.py
```

Example for a client that reads `mcpServers` configuration. Replace the script path with the **absolute** path in your trusted installation. The client must launch the server, keep its stdio streams private and close stdin on shutdown. Do not pipe untrusted input directly into a shared server.

```json
{
  "mcpServers": {
    "aether": {
      "command": "/usr/bin/python3",
      "args": ["-I", "-B", "/absolute/path/to/rc2-agent-api/server.py", "--owner", "agent-a"]
    }
  }
}
```

Add `--no-input` to omit click/type/drag or `--no-capture` to omit PNG output. These are launch-time options, not parameters accepted from tool callers. Both options leave lifecycle and widget state observation available. No HTTP listener, raw launch arguments or user-selected mounts are exposed.

## Agent workflow

The MCP version is **2025-11-25**. Exchange `initialize` and `notifications/initialized` before `tools/list` or `tools/call`. UTF-8 JSON-RPC, one object per line; use unique IDs and correlate replies by ID, not arrival order. Content block 0 is JSON-encoded text; a successful capture also has an MCP PNG image block. A typical client sequence:

1. `aether_capabilities({})` lists granted operations; `aether_list({})` lists boxes on this channel only, using the last completed controller state.
2. `aether_create({"profile":"note-qt-offline","task":"Check a draft"})` yields a box ID and generation 0. This creates a temporary app profile, not a running desktop.
3. `aether_start({"box_id":"…","generation":0})` waits for launch and a frame. **Replace generation with the returned value** each time the box is started. All following actions require both fields. A stale generation cannot stop or destroy the current box.
4. `aether_click` with `target:"entry"`, then `aether_type` with `text:"Hello"`; to save inside this temporary profile click `target:"button"`. Text must be printable, nonblank, ≤128 characters per call and ≤512 characters in total. `aether_drag` requires integer `value` 0–100 and `duration_ms` 100–2000. Input consists of named widgets only, never global coordinates.
5. `aether_observe` returns cooperative widget state and up to 128 recent app-event timestamps on the local monotonic clock. `aether_capture` returns a PNG plus SHA-256, identity and UTC capture timestamp in nanoseconds. Save evidence client-side before closing the channel.
6. `aether_stop` stops the app; `aether_start` starts a fresh widget tree, not a snapshot restore. `aether_destroy` removes the temporary profile. A channel shutdown discards **all its boxes**, not other channels' data. Use `verify.py` and `sdk_verify.py` for complete live client examples.

## Boundaries and failures

A server internally creates a fresh private root and a separate RC1 Fleet. Its `--owner` label is for routing, **not authentication**. Only possession of its dedicated pipes provides channel access. Spawning another server with the same label provides a different independent fleet. Do not let multiple untrusted agents share stdio, the host OS account or a launch configuration. The controller remains trusted, quota checks are advisory and this preview has no tenant-level authorization or hardened hostile-input boundary.

Per-box FIFO executors serialize actions within a box and keep the worker launch thread alive. Input for other boxes does not wait for a shared mouse lock. Protocol output shares the connection, so drain replies promptly; input frames are limited to 64 KiB and the session applies backpressure at 64 outstanding lane operations. This transport budget is not a box capacity estimate. Synthetic widget control may reveal app data even without screenshot permission. Do not retry uncertain writes automatically: an unexpected worker failure returns an error, attempts a stop, and requires a fresh list/inspection before any manual restart. Unknown methods or invalid arguments use a JSON-RPC error; rejected operations return `isError:true` with a short reason. No cancellation, durable reconnect, replay protection for duplicate requests, pause, recording, shared fleet, recovery-controller integration or remote transport is claimed. Loss of the controlling process may leave temporary storage requiring operator cleanup.

Reference: [MCP initialization and negotiation](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle), [stdio transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), [tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools).

**Transport caveat:** normal EOF drains pending work; continue reading stdout while closing stdin. A client that leaves stdout open but does not read can stall reply delivery and graceful teardown. Use a trusted client with stream/time limits. This adapter always provisions the 800×500 app profile and does not use any separate 1024×640 resource ledger.
