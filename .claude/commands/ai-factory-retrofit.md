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

Route through `orchestrator-agent` to `planner-agent`. Use the existing quality and test agents to shape the regression package. Apply the scope and audit conventions in `docs/retrofit/workflow.md`.

## Delegate to Subagents

- `.claude/subagents/retrofit-behavior-analyst.md` traces intent and cross-branch behavior.
- Reuse `open-questions-cataloger` for the G0 decision register and `audit-trail-writer` for the Factory audit receipt, where installed.

## Use Skills

Load `.claude/skills/retrofit-planning/SKILL.md` for revision-pinned analysis, clarification and the G1 review handoff.

## Definition of Done

The developer receives a pinned Git comparison and any blocking questions first. Once all blockers have human decisions, present the validated draft and regression package for G1 review. This release ends at that handoff.

## Next command

Resume `/ai-factory-retrofit` with updated inputs or decisions when needed.
