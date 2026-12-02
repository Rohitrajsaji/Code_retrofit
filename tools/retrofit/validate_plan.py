"""Validate a retrofit draft against a fresh discovery manifest."""

import argparse
import json
import sys
from pathlib import Path

from discover import DiscoveryError, digest


DISPOSITIONS = {"bring_over", "retain_target", "combine", "equivalent", "exclude"}


def require_text(record, field):
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise DiscoveryError(f"{field} must contain text")
    return value


def index(document, section):
    rows = document.get(section)
    if not isinstance(rows, list):
        raise DiscoveryError(f"{section} must be a list")
    by_id = {}
    for row in rows:
        if not isinstance(row, dict):
            raise DiscoveryError(f"{section} entries must be objects")
        key = require_text(row, "id")
        if key in by_id:
            raise DiscoveryError(f"Duplicate {section} ID: {key}")
        by_id[key] = row
    return by_id


def require_links(record, field, known, *, required):
    links = record.get(field)
    if (not isinstance(links, list)
            or (required and not links)
            or any(not isinstance(link, str) or link not in known for link in links)):
        raise DiscoveryError(f"{record['id']} has missing or unknown {field}")


def validate_plan(manifest, plan):
    if manifest.get("schema_version") != 1 or plan.get("schema_version") != 1:
        raise DiscoveryError("Expected schema version 1 for discovery and planning")
    payload = {name: value for name, value in manifest.items() if name != "manifest_sha256"}
    snapshot = digest(payload)
    if manifest.get("manifest_sha256") != snapshot or plan.get("manifest_sha256") != snapshot:
        raise DiscoveryError("Plan does not match the discovery manifest")
    if manifest.get("blocking_gaps"):
        raise DiscoveryError("Resolve discovery blockers before drafting a reviewable plan")

    source = index(manifest, "source_changes")
    target = index(manifest, "target_changes")
    ledger = index(plan, "preservation")
    gaps = index(plan, "questions")
    cases = index(plan, "tests")
    missing = set(source | target) - ledger.keys()
    extra = ledger.keys() - (source | target).keys()
    if missing or extra:
        raise DiscoveryError(f"Preservation coverage mismatch. Missing {sorted(missing)}, extra {sorted(extra)}")

    for question in gaps.values():
        for field in ("evidence", "question", "decision", "decided_by"):
            require_text(question, field)

    for case in cases.values():
        for field in ("behavior", "check", "expected_result"):
            require_text(case, field)

    for entry in ledger.values():
        disposition = require_text(entry, "disposition")
        if disposition not in DISPOSITIONS:
            raise DiscoveryError(f"{entry['id']} has an invalid disposition")
        require_text(entry, "reason")
        require_links(entry, "question_ids", gaps, required=disposition == "exclude")
        require_links(entry, "test_ids", cases, required=disposition != "exclude")

    return {
        "status": "ready_for_human_review",
        "manifest_sha256": snapshot,
        "plan_sha256": digest(plan),
        "preservation_rows": len(ledger),
        "test_cases": len(cases),
    }


def read_document(path):
    document = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(document, dict):
        raise DiscoveryError(f"Expected a JSON object in {path}")
    return document


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--plan", required=True)
    args = parser.parse_args()
    try:
        receipt = validate_plan(read_document(args.manifest), read_document(args.plan))
    except (OSError, ValueError, DiscoveryError) as exc:
        print(f"retrofit plan: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
