# AI Factory retrofit command bundle

`/ai-factory-retrofit` compares two **committed local Git snapshots** and prepares a preservation plan for review. Discovery and planning lead into operator-approved preparation, isolated regression checks and local delivery. See [the delivery guide](delivery.md) for the supported host and the release qualification test.

## Install in AI Factory

Copy `tools/retrofit/` and `docs/retrofit/` to the destination root. Copy the command for each assistant you use. Keep the paths intact, including the matching IDE's `subagents/retrofit-behavior-analyst.md` and `skills/retrofit-planning/SKILL.md` below. The bundle reuses the destination's existing orchestrator, planner, quality and test agents.

| Assistant | Entry point |
|---|---|
| Claude Code | `.claude/commands/ai-factory-retrofit.md` |
| Cursor | `.cursor/commands/ai-factory-retrofit.md` |
| GitHub Copilot | `.github/prompts/ai-factory-retrofit.prompt.md` |
| Codex | Ask for “AI Factory retrofit discovery” and reference `docs/retrofit/workflow.md` |

For Claude Code, Cursor and Copilot, copy the specialist and skill from the matching `.claude`, `.cursor` or `.github` directory. For Codex, use the shared workflow and refer to the specialist and skill in the bundled `.claude` directory.

When incorporating the bundle into a standalone Starter Kit, copy the same paths into the kit root and register `/ai-factory-retrofit` in its command catalog. If the destination orchestrator dispatches from an explicit registry, map this command to its discovery and planner handoff. Copy `tools/retrofit/` as a unit, including the Linux delivery runtime. The full AI Factory catalogs, policies and agents are owned by the destination.

## Run discovery

Requirements are Python 3.9+ and Git with `rev-parse --path-format` support. Git 2.31+ is the baseline. Inputs are the paths of existing local checkouts and refs resolvable in those checkouts.

```sh
python3 tools/retrofit/discover.py --source feature/shipment --target feature/inventory
python3 tools/retrofit/discover.py --source-repo ../shipment --source HEAD --target-repo ../inventory --target HEAD
```

Run from the kit root when comparing branches there. Use the explicit checkout paths when the kit and application are in separate directories. Save the JSON in a scratch directory for validation. Discovery works off commit objects, so working-tree and staged edits are outside the comparison. It creates a temporary Git object database with read access to the two existing local object stores.

For a shared merge base, the manifest shows ancestry, repository-wide unique commit counts, a change inventory per side, and path overlaps, including file/directory and rename endpoint collisions. Raw object IDs and modes support inspection of text, binary, executable and other tracked changes. Git rename detection is heuristic and uses a candidate limit. A missing rename signal is compatible with a delete/add pair. Behavior conflicts can span different paths and require the evidence pass in the workflow.

Unrelated or multiple-base histories produce a two-way inventory and a baseline question. A shallow checkout with different tips produces an incomplete-history blocker. This release requires a unique, evidenced base to validate a plan. Where histories are unrelated, use a locally established common base in complete checkouts before proceeding.

## Prepare the plan

Follow the workflow and use `docs/retrofit/plan.example.json` as a starting shape. Rerun discovery against the live refs before validating a draft so a branch movement invalidates the plan fingerprint.

```sh
python3 tools/retrofit/validate_plan.py --manifest /path/to/discovery.json --plan /path/to/plan.json
python3 -m unittest discover -s tools/retrofit -v
```

The validation receipt reports the actual manifest and plan hashes and whether all inventory entries map to dispositions and checks. Human judgment is still required to verify intent, sources and coverage. The receipt has no approval authority.
