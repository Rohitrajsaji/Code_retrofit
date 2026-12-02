---
description: Compare local snapshots and plan a governed retrofit
argument-hint: "--source REF --target REF [--source-repo PATH] [--target-repo PATH]"
---

Arguments: $ARGUMENTS

# /ai-factory-retrofit

## Objective

Compare two local committed snapshots and prepare a governed preservation and regression plan.

## Runtime Inputs

Provide source and target local refs or attached checkout paths. The target is the proposed destination. Resolve inputs using the target Factory configuration and scope.

## Use Agents

Use the Factory orchestrator and planner agent where installed. Follow `docs/retrofit/workflow.md` for evidence gathering, role boundaries, the G0 clarification gate, the G1 handoff and the use of existing audit formats. Keep any discovery and planning outputs out of the product diff.

## Definition of Done

The developer receives a pinned Git comparison and any blocking questions first. Once all blockers have human decisions, present the validated draft and regression package for G1 review. This release ends at that handoff.

## Next command

Resume `/ai-factory-retrofit` with updated inputs or decisions when needed.
