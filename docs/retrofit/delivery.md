# Local delivery after planning

## Host and trust boundary

Discovery supports the earlier portable CLI. Delivery requires Linux, Python 3.9+, Git, Bubblewrap, enabled unprivileged namespaces and a trusted operator account. Use a private local run directory outside both checkouts. The operator owns run state, human approval and application of the candidate. Agents editing untrusted code need a separately constrained workspace exposing only the candidate. A shared OS identity with unrestricted shell access can modify the state files and impersonate an operator. Keep the target checkout exclusively under operator control during application.

The supported snapshot contains ordinary tracked files and executable files. The runtime rejects symlinks, submodules and file/directory replacements requiring removal of an existing directory. Verification reads the host's provisioned /usr toolchain. Project dependencies must be available in the isolated test environment. The baseline and candidate are separate disposable test copies. Resource limits for memory, disk and process count belong to the host or its cgroup.

## Operator and agent sequence

1. Include exact file names in the plan's `allowed_paths` and an executable `argv` array in every test. Identify all incoming, retained and interaction behaviors in the test matrix. Target-local work outside the committed snapshot is excluded from candidate testing. Choose a dedicated target checkout if that work affects test behavior.
2. Run `python3 tools/retrofit/delivery.py prepare --run /private/run01 --manifest /private/discovery.json --plan /private/plan.json`. Inspect the plan, test commands and validator fingerprint. The human operator enters G1 and the displayed fingerprint in a terminal. Preparation verifies both inputs again and exports the target baseline and an editable candidate.
3. The approved backend, frontend, API or data owner implements the plan under `/private/run01/candidate`. Read source content at the pinned source revision. Use the recorded G0 decisions for semantic conflicts. A changed plan requires a new G1 run. Preserve the prior run for audit.
4. Run `python3 tools/retrofit/delivery.py verify --run /private/run01`. Each approved argv executes directly with a fresh filesystem copy, network namespace and five-minute timeout. Review baseline failures, every candidate result and the report under `verification.json`. Route failures to the responsible owner. Use the Factory refinement ceiling of three iterations. A blocked sandbox or missing tool must be resolved before acceptance.
5. Inspect `git diff --no-index -- /private/run01/baseline /private/run01/candidate` (exit 1 means differences). Have the Factory code-review and security agents check behavior, scope, test sufficiency and applicable rules. Record the findings in the Factory audit and put the dispositions in `review.json` in the run directory using the format below. The operator must resolve blocking findings before G2. The CLI enforces test exits and artifact fingerprints. Review quality and identity are operator responsibilities.
6. Run `python3 tools/retrofit/delivery.py apply --run /private/run01`. Approve the displayed hash of the report and its review at G2. Changed inputs, changed candidate content, staged collisions and overlapping target edits block application. The runtime writes unstaged local changes. Use `status --run /private/run01` to inspect progress. An interrupted apply can resume against recorded before/after fingerprints. If a third version appears, reconcile the reported path before retrying.
7. Keep the private evidence directory per the account retention policy. Source snapshots may contain sensitive data. Reports list command arguments, so credentials must never appear there.

## Release qualification

Run the portable suite with `python3 -B -m unittest discover -s tools/retrofit -v` on Linux. On the intended deployment host also run `RETROFIT_SANDBOX_TEST=1 python3 -B -m unittest discover -s tools/retrofit -p test_delivery.py -v`. The opt-in case verifies the real Bubblewrap runner end to end. Complete the same pilot through each deployed IDE's native command with its actual Factory agents before account rollout.

## Review file

Use the report fingerprint printed by verify. Each reviewer identifies the evidence actually inspected and any resolved findings. An absent or blocking disposition prevents G2.

```json
{
  "report_sha256": "<verification report hash>",
  "code_review": {"status": "approved", "reviewer": "<code reviewer>", "evidence": "<diff and regression findings>"},
  "security_review": {"status": "approved", "reviewer": "<security reviewer>", "evidence": "<scope and security findings>"}
}
```
