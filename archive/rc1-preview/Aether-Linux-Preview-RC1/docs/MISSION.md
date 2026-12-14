# Aether · Mission and release gates

Give each agent a computer it can own, operate, observe, transfer and retire while other agents work on the same host. The primary observable is simultaneous independent work: one agent clicks, another types and a third drags, with no shared input queue or cross-box effects. Optimize marginal cost **subject to** that correctness requirement.

This is the engineering charter for an installable product, not a claim that a prototype meets it. The [architecture](ARCHITECTURE.md) defines the target contracts. [Decisions](DECISIONS.md) records the opening evidence, and the [initial checkpoint](STATUS.md) explains how to continue. Use the latest independent verification for release status.

## Delivery gates

| Gate | Advancement requires |
|---|---|
| A. Discovery | Inventory the execution environment, usable permissions, storage and quotas; distinguish absence, inaccessible and untested. |
| B–C. Alternatives | Compare distinct execution boundaries and graphical seats. Prototype promising available options. Keep negative results and identify the missing prerequisite for each blocked option. |
| D. Down-selection | First eliminate options that violate the requested trust profile, lose concurrent input or corrupt evidence. Compare survivors under the same load. Name the chosen backend, evidence and reason to reconsider. |
| E–F. Runtime and computer use | Exercise authenticated ownership, lifecycle, real application input, window and display capture, per-box recording, crash containment and teardown through public operations. |
| G–H. Product | Deliver a launchable management application with real fleet state, provisioning, a usable computer view, ownership controls, evidence and resource visibility. UI, CLI and agent adapters must enforce the same policy. Describe unavailable interfaces explicitly. |
| I. Independent verification | Replay the journeys below on one build, including failures and restarts. Supply logs and visual evidence with no real secrets. Reviewers do not approve their own changes. |
| J–K. Distribution | Install on a fresh supported cloud environment, run diagnostics, demonstrate several independently controlling agents, verify cleanup, and supply the source, build, installation instructions, dependencies and licenses, test results, benchmark data, screenshots, recordings and limitations. |

## Release evidence

The numbers below correspond to the twelve user acceptance criteria. A result needs a build identity, workload, command or UI path, timestamp, expected and observed outcomes, evidence location and independent reviewer. Mark **NOT RUN**, **BLOCKED**, **FAIL** or **PASS** per scope. A capability declaration, file in the tree, started process, or successful request is not, by itself, evidence of the resulting behavior.

| Goal | Required observation |
|---|---|
| 1–3. Independent active computers | Three separate controllers and real graphical surfaces. Synchronize start; observe a held drag with button down on C while A receives clicks and B receives typed text. Keep repeated target-side event timelines, distinct visible results, pointer/focus/clipboard checks and evidence that a slow C cannot stall A or B. Repeat with independent agents, not just threads in a test driver. |
| 4. Real software | Launch an actual GUI application and browser, navigate and change state through user input. Label local fixture, offline site, and authorized network navigation separately. A browser-only result does not prove general desktop support. |
| 5. Correct evidence | Use distinctive test content in each box. Decode each video, inspect early and late frames, verify screenshot content and task identity, and check capture-off overhead. A recorded path alone proves nothing. |
| 6. Containment | Stop or fail one disposable fixture worker; two others stay responsive and retain their state. Validate supported boundaries with owned synthetic files, profiles, clipboard, display access and agent permissions. Do not infer OS isolation from API rejections. |
| 7. Cost | Repeat matched empty, app and browser runs. Report resource deltas, startup, action and capture distributions, recording cost, failure and cleanup rates and the highest sustained tested load. Mark unobservable GPU metrics unavailable. |
| 8. Lifecycle | Recycle boxes, restart the manager, transfer a lease, deny stale operations, cancel during launch and verify release of worker trees, storage, endpoints and capacity. Distinguish workspace restoration from resuming a running machine. |
| 9. Product | Independently use the installed interface for the real journey, including keyboard navigation, connection loss, unavailable capabilities and errors. Inspect screenshots and verify the visible result agrees with runtime state. |
| 10. Agent access | Run documented clients with scoped credentials through public interfaces. Compare the UI, agent and command-line behavior against the same ownership tests. |
| 11–12. Repeatability and limits | Independently install and rerun the frozen build. Link raw evidence and explain unsupported platforms, boundaries, workload limits, measurement gaps and outstanding requirements. |

## Work discipline

Each work package needs an owner, exclusive write location, budget, acceptance check, artifacts, failure condition, and handoff. Engineers use the requested Astra 6.3 Ultra configuration; if unavailable, record the blocker rather than substitute. The orchestrator schedules and evaluates evidence, and the specialist team implements. Keep the work on authorized cloud resources with synthetic fixtures and no personal credentials, external commitments, publication, or changes to the user’s computer. Escalate destructive or sensitive actions before taking them.

Coordinate on observed progress. At checkpoints record blockers, resource pressure, conflicts, next experiments and the reason for retrying a failed path. Keep internal health checks separate from user reports. The user requested progress every ten minutes during active work. Report confirmed outcomes, available evidence, limitations and next action. Never convert a partial experiment into a product-wide success.

