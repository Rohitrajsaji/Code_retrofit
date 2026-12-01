# Code Retrofit Command Bundle

This bundle contains the `/code-retrofit` command and its reusable runtime assets:
primary-agent definitions, retrofit subagents, skills, applicable governance
instructions, templates, and the discovery/inventory/traceability tools with their tests.
Original repository paths are preserved inside the ZIP.

## Install

Merge the desired `.github/` and `tools/retrofit/` paths into the destination
repository. Review the included instructions and select the backend or frontend
rules that apply to that project.

Before using `/code-retrofit`, configure the destination repository's
`.github/config.yaml` and `.github/scope.yaml`. They are intentionally not
included because they are project-specific. The target folder must be listed
under `modules:` in `config.yaml`.

## Use

Attach the two folders in any order:

```text
/code-retrofit #legacy-folder #target-folder
```

`tools/retrofit/discover.py` infers start vs resume, run ID, which folder is the
target, the common starting commits (no shared Git history needed), target
`HEAD`, the retrofit branch, clean build/test/format commands, the required JDK,
and the owning agent. Commit counts are reported twice: commits touching the
attached folder (`*_commits_after_base`) and all commits of the containing
repository (`*_repo_commits_after_base`); they differ when a folder is a
subfolder of a larger repository.

Before the baseline and before every verification build, the workflow runs
`tools/retrofit/java_env.py --require <java_required>`. It accepts a JDK only if
its `java` binary exists and runs, so a JDK removed mid-session is caught
before the build instead of failing it.

The user answers only blocking questions, then approves the plan (G1) and the
verified result (G2) in chat. Rerunning the same command resumes the run.

## Validate

Requires Python 3 and Git. The retrofit tools use only the Python standard
library. From the destination repository root, run:

```text
python -m unittest tools.retrofit.tests.test_retrofit_tools
```

Expected: 20 tests, OK.

## Changes in this version (2026-11-20)

From the first live run (`nsi-core-api` → `gcp-whs-nsi-core-api`):

- Commit counts are labelled by scope (folder vs containing repository).
- New `tools/retrofit/java_env.py`; the JDK is re-resolved before every build.
- Maven/Gradle build commands are clean builds (`clean verify`, `clean build`)
  so stale compiled resources cannot affect verification.
- Manifest gains `java_required`; the verify report gains a JDK row.

## Scope

This ZIP contains workflow and tool assets only. It excludes application code,
repository history, project configuration, secrets, and retrofit run data.
