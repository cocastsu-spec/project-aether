# Aether · Architecture contract

**Design specification, not a list of implemented features.** This contract is transport-neutral. An adapter may use different field names; verification must show the same behavior. The [decision log](DECISIONS.md) separates measured facts from hypotheses.

## 1. Keep two decisions independent

**Where a workload runs** determines what files, processes, services and devices it can reach. **Where its input and pixels go** determines whether controllers can work concurrently. Neither decision substitutes for the other.

| Execution class | Mechanism and intended workload | Admission condition |
|---|---|---|
| Trusted session | Dedicated GUI server and runtime directories under a shared account. Suitable for controlled fixtures only. | Label the boundary plainly. No private credentials or arbitrary third-party workloads. Do not advertise file, process or network isolation. |
| Shared-kernel restricted box | Separate user, mount, process, IPC, network and hostname namespaces with a policy-defined filesystem, capabilities removed, bounded resource scope when supported. Share only immutable binaries and fonts; private home, runtime, temp, browser profile, sockets and clipboard. | Verify the policy within the launched application, not only in a helper. Restrict unsupported network, install, GPU and host mounts. Same kernel and shared host resources remain common failure domains. |
| Mediated Linux sandbox | One separate user-space kernel sandbox per box, retaining the same desktop worker contract. | Evaluate only if runtime and host policy support it. Validate desktop, browser, shared memory, IPC and capture. Test compatibility and external resource accounting before promotion. |
| Hardware-virtualized box | Per-box Linux guest with a minimal image, private writable disk and an authenticated desktop worker inside. Use a host/guest control channel such as vsock rather than sharing the host desktop. | Require supported virtualization, an isolated VMM, maintained guest, bounded host access, lifecycle tests and real guest measurements. A booted VM does not prove usable graphics or input. |

For Linux compare an authenticated, non-TCP X server per box with a headless compositor per box that exposes a verified input back end and capture protocol. Keep all input targeted to the box. A physical mouse, seat switch, shared host desktop, or a process-wide input mutex fails the design. A compositor with no input path is not a usable seat. For a browser-only profile, a browser context can reduce costs but cannot inherit a desktop capability. Qualify other operating systems independently.

## 2. One control plane, many independent workers

- A local broker owns the registry, permissions, lifecycle journal, capacity reservations and evidence index. Only the broker grants leases. UI, CLI and agent clients use the same authorization and operation layer. Do not expose an unauthenticated listening service or pass the host environment to child apps.
- One actor per live box orders commands for that box. Associate the actor permanently with its own backend handle, private endpoint and frame source. Keep its desktop I/O off shared locks. Slow streams use bounded, latest-frame preview queues; recording has a separate budget and reports dropped frames.
- Keep policy, agent credentials and the evidence index outside the workload. A worker accepts only scoped commands. Its channel must not provide unrestricted broker or host access to launched programs. Validate frame sizes and metadata before storing them. The broker, not a GUI client, assigns box and task identity to evidence.
- A box is an ownership unit, not a process. Treat all applications on one X display as one trust domain. A unique display name, cookie or home path does not protect data from another unrestricted process of the same user.

### Durable identity and operations

| Record | Minimum semantics |
|---|---|
| Box | Stable box ID, monotonically increasing generation, owner, assigned agent and task, persistence policy, requested profile, effective capabilities and trust class, resource request and grant, desired state, observed state, revision, backend instance ID. |
| Lease | One writer per box. Bind authenticated principal, allowed actions, box ID, generation, ownership epoch and expiry. Allow separately scoped observers. Never place credentials in screenshots, event logs or URLs. |
| Mutation | Stable request ID, payload digest, expected generation, epoch and state revision, deadline, target handle and operation. Deduplicate matching retries; reject request ID reuse with different content. Validate ownership at dispatch as well as enqueue. |
| Receipt | Correlation and operation IDs, monotonically ordered per-box sequence, dispatch and observation timestamps, outcome and evidence IDs. Distinguish accepted, applied, observed, failed, cancelled and unknown. A timeout after dispatch of a non-repeatable click or key must not trigger automatic replay. |
| Evidence | Immutable artifact ID, box ID, generation, assignment/task, actor, action or recording span, start/end time, media or log type, dimensions and crop where relevant, byte count, integrity hash, retention and read permissions. Record clock domain and synchronization uncertainty for guest timelines. |

Transfer control by fencing the previous epoch, draining or cancelling pending work, releasing held keys and buttons, and obtaining a worker acknowledgement **before** handing the new writer a lease. If the old writer cannot be fenced, do not grant control. Treat a transfer to a different trust domain as a reset or sanitized clone, not a live handoff of private state. Account separately for read, write, process, screenshot, video, install, network, resource configuration, administrative and external service permissions.

### Backend surface

1. **Probe and plan:** report available, unavailable and untested capabilities with reasons. Validate required isolation and resources. Do not silently lower the requested boundary.
2. **Provision and boot:** reserve resources atomically, construct a private scope, launch the worker, authenticate it, confirm a usable seat and capture a fresh frame. Expose the actual backend and any hard or advisory limits.
3. **Use and observe:** enumerate owned app/window handles, target focus and input, read a frame or scoped window, record, stream logs/health and inspect supported accessibility information. Window handles expire with their instance. Reject ambiguous targets. Do not substitute a full desktop image for a requested private window.
4. **Maintain:** inspect instance identity, fence, pause, resume, snapshot, clone, restore or reset according to explicit capability flags. Missing capabilities return an actionable unavailable result.
5. **Retire:** stop the workload, finalize evidence, drain streams, verify the scope is empty and network/display endpoints are closed, apply the retention policy, and release resources. A failed cleanup remains visible and reserved.

## 3. Lifecycle invariants

Keep desired and observed state separate. Persist intent before side effects. A restart reconciles against the actual backend using a unique instance handle and process birth identity, not just a PID. Lost contact is unknown state, not evidence of termination.

| Transition | Required observation |
|---|---|
| Create → allocated → starting → ready | Valid policy and capacity reservation, distinct identity, live authenticated worker, confirmed graphics and fresh screenshot. Cancel during launch prevents any late process from publishing ready. |
| Attach / observe | Check scope and generation. Observers do not seize control or affect focus. A paused or stale image is visibly labelled with its time. |
| Pause → paused → resume | Quiescence confirmed by the backend, then liveness and readiness reconfirmed. Disabling UI controls alone is not pause. |
| Snapshot / clone / restore | Define snapshot type: stopped workspace, app checkpoint, or guest memory plus disk. Only claim what is restored. Version manifests, verify integrity and restore into staging. A clone has a new ID, credentials, IPC and leases. Restore increments generation and reconnects channels. Do not copy secrets or existing browser sign-ins to an unrelated owner. |
| Reset / recovery | Fence prior generation, account for partial actions, retire old resources, then start a fresh generation. Preserve the failure record. Unknown survivors or conflicting identity keep the box quarantined. |
| Stop / destroy | Stop is retryable and retains only designated persistent state. Destroy invalidates leases and removes the declared box data, with evidence retention handled separately. Require verified cleanup before reuse; otherwise show cleanup pending and retry bounded reconciliation. |

## 4. Admission and cost

For each profile, measure the incremental demand of a starting box and a steady active box separately. Include previews and encoders only when requested. Subtract control-plane headroom and outstanding start reservations from measured available resources. Admit only when all required dimensions fit: memory, CPU, process slots, storage, display and encoder resources, and GPU when required. Unknown hard capacity cannot satisfy a guaranteed quota. Start conservatively and adjust from observations, not a fixed fleet-size limit.

Use the tighter of visible host and applicable parent-controller capacity when known. Linux cgroup v2 accounting, pressure and limits are useful **only if available and delegated**. A memory high watermark throttles rather than enforces a hard ceiling. Without delegated controllers, label estimates advisory, monitor available memory, process tree measurements and action latency, and prevent new admissions on low headroom or sustained deterioration. Never claim hard CPU/RAM isolation from a process-group counter.

Benchmark independent cold and warm starts, then empty desktop, GUI app, browser and recording-on/off at gradually increasing loads. Record host/build, screen dimensions, rate, codec, run length, sample count, median and tail latency, raw failures and cleanup. Measure from request to observed effect, not enqueue. Compare aggregate incremental memory with proportional process memory where available; summing RSS can double count shared libraries. Stop a ramp at a preset safety threshold, dropped input, cross-box effect or unclean teardown. Report the highest sustained tested level and stopping reason, not theoretical maximum.

## 5. Product path

A fresh install should open the fleet, explain effective capability limits, create a policy-compatible box, assign an owner and expose a usable interactive workspace. Show the current task and lease, live or stale preview, available actions, terminal/file scope, recording state, errors and resource budget. The operator must be able to review evidence and retire the box without raw internal identifiers. Gate unsupported controls with a reason. Ship diagnostics, pinned dependencies and notices, policy defaults, recovery and uninstall guidance. Distinguish a local web surface from a packaged desktop application and verify the entry point actually delivered.

