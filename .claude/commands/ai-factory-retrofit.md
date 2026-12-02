---
description: Compare local snapshots and plan a governed retrofit
argument-hint: "--source REF --target REF [--source-repo PATH] [--target-repo PATH]"
---

Arguments: $ARGUMENTS

# /ai-factory-retrofit

## Objective

Compare local snapshots, resolve behavior gaps, approve a plan, implement it in an isolated candidate and deliver the reviewed local changes.

## Runtime Inputs

Provide source and target local refs or attached checkout paths. The target is the proposed destination. Resolve inputs using the target Factory configuration and scope.

## Use Agents

Route through `orchestrator-agent` to `planner-agent`. Use the existing quality and test agents to shape the regression package. Apply the scope and audit conventions in `docs/retrofit/workflow.md`.

## Delegate to Subagents

- `.claude/subagents/retrofit-behavior-analyst.md` traces intent and cross-branch behavior.
- Reuse `open-questions-cataloger` for the G0 decision register and `audit-trail-writer` for the Factory audit receipt, where installed.

## Use Skills

Load `.claude/skills/retrofit-planning/SKILL.md` for revision-pinned analysis, clarification and the G1 review handoff.

## Definition of Done

Execute G0 and G1 using the planning skill. Continue using `docs/retrofit/delivery.md` for the human-approved candidate, isolated verification, independent review and G2. Module owners edit only approved candidate paths. The orchestrator delegates test execution and code/security review under the target Factory scope.

## Next command

Return the delivery receipt and uncommitted diff. For an interrupted run, inspect the saved stage and resume as described in the delivery guide.
