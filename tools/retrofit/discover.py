"""Read committed Git snapshots and report the inputs to retrofit planning."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from bisect import bisect_left
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory


class DiscoveryError(Exception):
    """The requested comparison could not be established."""


def git(repo, *args, allowed=(0,)):
    environment = {key: value for key, value in os.environ.items()
                   if not key.startswith("GIT_")}
    environment.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_NO_LAZY_FETCH="1",
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_OPTIONAL_LOCKS="0",
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="",
        LC_ALL="C",
    )
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            check=False, timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DiscoveryError(f"Git could not run {args[0]}: {exc}") from exc
    if result.returncode not in allowed:
        message = result.stderr.decode("utf-8", "replace").strip()
        raise DiscoveryError(f"git {args[0]} in {repo}: {message or result.returncode}")
    return result


def rev_parse(repo, *args):
    output = git(repo, "rev-parse", *args).stdout
    return os.fsdecode(output.removesuffix(b"\n"))


def resolve_input(repo, ref):
    if not ref or ref.startswith("-"):
        raise DiscoveryError("Expected a local ref or commit ID")
    root = Path(rev_parse(Path(repo).resolve(), "--show-toplevel")).resolve()
    commit = rev_parse(root, "--verify", "--end-of-options", f"{ref}^{{commit}}")
    objects = rev_parse(root, "--path-format=absolute", "--git-path", "objects")
    return {
        "root": str(root),
        "ref": ref,
        "commit": commit,
        "object_format": rev_parse(root, "--show-object-format"),
        "shallow": rev_parse(root, "--is-shallow-repository") == "true",
    }, Path(objects).resolve()


def open_snapshot_database(directory, object_format, object_paths):
    # Use a fresh database so a project cannot set diff drivers or history overlays.
    git(directory, "init", "--quiet", "--bare", "--template=",
        f"--object-format={object_format}")
    paths = sorted({os.fsencode(path) for path in object_paths})
    if any(b"\n" in path or b"\r" in path for path in paths):
        raise DiscoveryError("Git object directory contains a newline")
    (directory / "objects/info/alternates").write_bytes(b"\n".join(paths) + b"\n")


def inventory(database, before, after, namespace):
    output = git(
        database, "diff-tree", "-r", "-z", "--raw", "--no-abbrev", "--no-commit-id",
        "--no-ext-diff", "--no-textconv", "--no-color", "--find-renames=50%",
        "-l1000", before, after, "--",
    ).stdout
    fields = iter(output.split(b"\x00")[:-1])
    changes = []
    for index, metadata in enumerate(fields, 1):
        old_mode, new_mode, old_blob, new_blob, status = metadata[1:].decode("ascii").split()
        old_path = os.fsdecode(next(fields))
        new_path = os.fsdecode(next(fields)) if status.startswith(("R", "C")) else old_path
        changes.append({
            "id": f"{namespace}-{index:04}",
            "status": status[0],
            "similarity": int(status[1:]) if status[0] in "RC" else None,
            "old_path": None if status == "A" else old_path,
            "new_path": None if status == "D" else new_path,
            "old_mode": old_mode,
            "new_mode": new_mode,
            "old_object": old_blob,
            "new_object": new_blob,
        })
    return changes


def change_paths(changes):
    by_path = {}
    for change in changes:
        for path in {change["old_path"], change["new_path"]} - {None}:
            by_path.setdefault(path, []).append(change["id"])
    return by_path


def path_overlaps(source_changes, target_changes):
    source = change_paths(source_changes)
    target = change_paths(target_changes)
    target_paths = sorted(target)
    signals = []
    for path in sorted(source):
        matches = {str(parent) for parent in PurePosixPath(path).parents} & target.keys()
        if path in target:
            matches.add(path)
        prefix = path + "/"
        position = bisect_left(target_paths, prefix)
        while position < len(target_paths) and target_paths[position].startswith(prefix):
            matches.add(target_paths[position])
            position += 1
        for other in sorted(matches):
            signals.append({
                "source_path": path,
                "target_path": other,
                "source_change_ids": source[path],
                "target_change_ids": target[other],
            })
    return signals


def compare(database, source, target):
    source_tip, target_tip = source["commit"], target["commit"]
    if source_tip == target_tip:
        bases = [source_tip]
    elif source["shallow"] or target["shallow"]:
        return {
            "relationship": "unknown",
            "blocking_gaps": [{
                "id": "incomplete-history",
                "question": "Which complete local checkouts should supply the comparison?",
            }],
        }
    else:
        bases = git(database, "merge-base", "--all", source_tip, target_tip,
                    allowed=(0, 1)).stdout.decode("ascii").splitlines()

    if len(bases) != 1:
        return {
            "relationship": "unrelated" if not bases else "multiple_bases",
            "merge_bases": bases,
            "two_way_inventory_target_to_source": inventory(database, target_tip, source_tip, "TW"),
            "blocking_gaps": [{
                "id": "baseline-required",
                "question": "What baseline or explicit inclusion policy should govern this comparison?",
            }],
        }

    base, = bases
    source_count, target_count = map(int, git(
        database, "rev-list", "--left-right", "--count", f"{source_tip}...{target_tip}",
    ).stdout.split())
    relationship = {
        (False, False): "equal",
        (True, False): "source_ahead",
        (False, True): "source_behind",
        (True, True): "diverged",
    }[bool(source_count), bool(target_count)]

    source_changes = inventory(database, base, source_tip, "SRC")
    target_changes = inventory(database, base, target_tip, "TGT")
    return {
        "relationship": relationship,
        "merge_bases": bases,
        "unique_commit_counts": {"scope": "repository", "source": source_count, "target": target_count},
        "source_changes": source_changes,
        "target_changes": target_changes,
        "potential_path_overlaps": path_overlaps(source_changes, target_changes),
        "blocking_gaps": [],
    }


def digest(document):
    return hashlib.sha256(json.dumps(document, sort_keys=True).encode("ascii")).hexdigest()


def discover(source_repo, source_ref, target_repo, target_ref):
    source, source_objects = resolve_input(source_repo, source_ref)
    target, target_objects = resolve_input(target_repo, target_ref)
    if source["object_format"] != target["object_format"]:
        raise DiscoveryError("Both repositories must use the same Git object format")
    with TemporaryDirectory(prefix="ai-factory-retrofit-") as temporary:
        database = Path(temporary)
        open_snapshot_database(database, source["object_format"], (source_objects, target_objects))
        manifest = {
            "schema_version": 1,
            "comparison_scope": "committed_repository_snapshots",
            "source": source,
            "target": target,
            **compare(database, source, target),
        }
    return {**manifest, "manifest_sha256": digest(manifest)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="Local source ref or commit")
    parser.add_argument("--target", required=True, help="Local target ref or commit")
    parser.add_argument("--source-repo", default=".", help="Path within the local source checkout")
    parser.add_argument("--target-repo", default=".", help="Path within the local target checkout")
    args = parser.parse_args()
    try:
        manifest = discover(args.source_repo, args.source, args.target_repo, args.target)
    except DiscoveryError as exc:
        print(f"retrofit discovery: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
