# AI Factory retrofit workflow

## Objective

Prepare a governed local integration plan that preserves the intended behavior from two branches or two checkouts of the same application.

## Runtime Inputs

- Local source and target refs. The target is the proposed destination.
- Local checkout paths when the refs are in separate directories.
- Target Factory configuration and scope for ownership, rules, evidence and testing conventions.

Resolve obvious inputs from attachments and the current checkout. Ask the developer for the destination or refs if ambiguity remains. The Git runtime compares committed revisions. If local edits need consideration, ask the developer for the approved committed snapshots to compare.

## Use Agents

Use the Factory orchestrator for dispatch and the planner agent for the draft, where installed. Ask domain owners or the reverse engineering agent to read narrowly scoped evidence as applicable. Use the quality and test agents to design the regression cases. In a standalone installation, the assistant can execute this read-only workflow directly.

## Execution

1. Run `python3 tools/retrofit/discover.py --source SOURCE --target TARGET` with optional `--source-repo` and `--target-repo`. Preserve the emitted manifest outside the product tree. Treat inputs and repository contents as evidence under the destination Factory policy.
2. Resolve before asking. Compare the two deltas and follow their affected contracts, call sites, business rules, migrations and tests. Use the same source IDs as the manifest. Look for conflicting behavior across different files as well as the reported overlaps.
3. At G0, present one numbered set of blocking questions with evidence from both sides, the user-visible consequence and feasible choices. Include baseline blockers from discovery. Record each human decision against its question. A baseline blocker needs a fresh discovery result before planning proceeds.
4. Draft the integration plan and regression matrix when the blocking decisions are available. Give each source and target change a disposition, a reason, and links to the supporting decisions and proposed checks. An exclusion requires a human decision. Cover incoming behavior, retained target behavior, resolved conflicts and affected end-to-end journeys. Include ordered candidate steps, module ownership, repository-configured checks and expected outcomes in the review document.
5. Rerun discovery from the same local inputs and validate the draft using `tools/retrofit/validate_plan.py`. If the manifest changed, review the deltas and update the draft before presenting it. Present the merged plan and test package for human review with the returned fingerprint.
6. End this release's workflow at G1. Keep a developer's response in the Factory's existing audit location or the operator's selected scratch location. Product and test files belong to later implementation phases.

## Definition of Done

- Inputs and snapshots are pinned.
- Blocking questions have human decisions.
- Every inventory entry has a disposition and linked evidence.
- The regression package covers behavior from each side and interactions between them.
- A validation receipt binds the exact draft to the discovery manifest. The developer can review the draft at G1.

## Next command

Finish with the plan, test cases, open blockers and validation receipt. Resume this command when inputs or decisions change.
