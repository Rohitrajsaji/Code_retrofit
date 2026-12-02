---
name: retrofit-planning
description: Compare pinned local snapshots and prepare a governed retrofit plan for human review.
user-invocable: false
---

# Retrofit planning

## Trigger

Load when preparing a local branch or checkout comparison through `/ai-factory-retrofit`.

## Procedure

1. Use the local discovery runtime to pin both revisions and enumerate the source and target deltas.
2. Give the planner's retrofit behavior analyst the manifest and relevant revision-pinned excerpts. Use locators in the form `commit:path#symbol` or a pinned line range. For differences outside a Git overlap, trace shared routes, state transitions, events and downstream effects.
3. Route unresolved findings through the existing open-questions cataloger. Merge duplicate questions about the same business decision and preserve evidence from both sides. Present all blocking questions together at G0.
4. Carry each answer into the preservation ledger. Map each manifest change ID to a disposition and proposed check. For combined behavior, include a test across the changed boundaries and specific checks for both sides' retained behavior.
5. Rerun discovery against the same refs and use the plan validator to issue a G1 review receipt. A review receipt describes the draft's structure. Capture approvals through the Factory's human gate.

The full command sequence and output contract live in `docs/retrofit/workflow.md`.
