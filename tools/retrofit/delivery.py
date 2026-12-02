"""Local, approval-gated retrofit delivery for Linux workstations."""
import argparse
import getpass
from datetime import datetime, timezone
import contextlib
import fcntl
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from discover import DiscoveryError, digest, discover, git
from validate_plan import read_document, validate_plan


def require(condition, message):
    if not condition:
        raise DiscoveryError(message)


def safe_path(name):
    require(isinstance(name, str) and name and not name.startswith("/") and
            all(p not in ("", ".", "..") and p.lower() != ".git" for p in name.split("/"))
            and "\\" not in name and not any(ord(c) < 32 for c in name),
            f"Unsupported delivery path {name!r}")
    return name


def fingerprint(path):
    if not path.exists() and not path.is_symlink():
        return None
    mode = path.lstat().st_mode
    require(stat.S_ISREG(mode), f"Expected a regular file at {path}")
    return [hashlib.sha256(path.read_bytes()).hexdigest(), bool(mode & stat.S_IXUSR)]


def fail_walk(error):
    raise error


def snapshot(root):
    result = {}
    for directory, dirs, files in os.walk(root, onerror=fail_walk):
        for name in dirs + files:
            path = Path(directory) / name
            relative = safe_path(path.relative_to(root).as_posix())
            require(not path.is_symlink(), f"Unsupported symbolic link {relative}")
            if name in files:
                result[relative] = fingerprint(path)
    return result


def save(path, obj):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as out:
        json.dump(obj, out, sort_keys=True)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)


def current(manifest):
    a, b = manifest["source"], manifest["target"]
    live = discover(a["root"], a["ref"], b["root"], b["ref"])
    require(live == manifest, "Inputs changed. Repeat discovery and G1.")
    head = git(b["root"], "rev-parse", "HEAD").stdout.decode().strip()
    require(head == b["commit"], "Select a target checkout at the approved revision")
    active = git(b["root"], "symbolic-ref", "-q", "HEAD", allowed=(0, 1)).stdout.strip()
    requested = git(b["root"], "rev-parse", "--verify", "--symbolic-full-name", "--end-of-options",
                    b["ref"]).stdout.strip()
    if requested.startswith(b"refs/heads/"):
        require(requested == active, "Check out the approved target branch")
    return os.fsdecode(active)


def approve(gate, token):
    require(sys.stdin.isatty(), f"{gate} requires an interactive operator")
    require(input(f"Type {gate} {token} to approve: ").strip() == f"{gate} {token}",
            "Approval declined")


def prepare(run, manifest, plan):
    receipt = validate_plan(manifest, plan)
    branch = current(manifest)
    paths = plan.get("allowed_paths")
    require(isinstance(paths, list) and paths and len({safe_path(p) for p in paths}) == len(paths),
            "Provide unique, exact allowed_paths in the plan")
    checks = plan.get("tests", [])
    require(checks and all(isinstance(c.get("argv"), list) and c["argv"] and
            all(isinstance(arg, str) and arg for arg in c["argv"]) for c in checks),
            "Each planned test needs an executable argv array")
    for side in ("source", "target"):
        require(not run.is_relative_to(Path(manifest[side]["root"])), "Run directory must be outside both inputs")
    approve("G1", receipt["plan_sha256"])
    acceptance = {"operator": getpass.getuser(), "utc": datetime.now(timezone.utc).isoformat()}
    run.mkdir(mode=0o700)
    try:
        base = run / "baseline"
        base.mkdir()
        target = manifest["target"]
        raw = git(target["root"], "ls-tree", "-rz", target["commit"]).stdout
        for entry in raw.split(b"\0")[:-1]:
            metadata, filename = entry.split(b"\t", 1)
            mode, kind, oid = metadata.decode().split()
            name = safe_path(os.fsdecode(filename))
            require(kind == "blob" and mode in ("100644", "100755"), f"Unsupported tree entry {name}")
            path = base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(git(target["root"], "cat-file", "blob", oid).stdout)
            path.chmod(0o755 if mode == "100755" else 0o644)
        shutil.copytree(base, run / "candidate")
        save(run / "state.json", dict(stage="editing", manifest=manifest, plan=plan, g1=acceptance, target_branch=branch,
             baseline=digest(snapshot(base)), plan_sha256=receipt["plan_sha256"]))
    except BaseException:
        shutil.rmtree(run)
        raise


def run_checks(root, checks):
    results = []
    for check in checks:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work"
            shutil.copytree(root, work)
            args = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session",
                    "--clearenv", "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "HOME", "/tmp",
                    "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev",
                    "--tmpfs", "/tmp", "--bind", str(work), "/work", "--chdir", "/work"]
            for system in ("bin", "lib", "lib64", "sbin"):
                path = Path("/") / system
                if path.is_symlink():
                    args.extend(["--symlink", os.readlink(path), str(path)])
                elif path.is_dir():
                    args.extend(["--ro-bind", str(path), str(path)])
            result = subprocess.run(args + ["--", *check["argv"]], timeout=300, check=False)
            results.append({"id": check["id"], "argv": check["argv"], "exit": result.returncode})
    return results


def verify(run, state):
    require(state["stage"] in ("editing", "verified"), "Run is already delivering")
    require(current(state["manifest"]) == state["target_branch"], "Target checkout switched branches")
    base, candidate = run / "baseline", run / "candidate"
    before, after = snapshot(base), snapshot(candidate)
    require(digest(before) == state["baseline"], "Baseline changed")
    changed = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
    require(changed and set(changed) <= set(state["plan"]["allowed_paths"]), "Empty or out-of-scope diff")
    state.update(stage="editing")
    save(run / "state.json", state)
    baseline_results = run_checks(base, state["plan"]["tests"])
    results = run_checks(candidate, state["plan"]["tests"])
    report = dict(plan_sha256=state["plan_sha256"], baseline=baseline_results,
                  candidate=results, candidate_sha256=digest(after), paths=changed)
    save(run / "verification.json", report)
    require(all(r["exit"] == 0 for r in results), "Candidate verification failed")
    require(snapshot(candidate) == after, "Candidate changed during verification")
    state.update(stage="verified", report=digest(report))
    save(run / "state.json", state)
    print("Verification report fingerprint", state["report"])


def target_path(root, name):
    path = root / safe_path(name)
    require(all(not p.is_symlink() and (not p.exists() or p.is_dir())
                for p in path.parents if p.is_relative_to(root)), f"Invalid parent of {name}")
    return path


def apply(run, state):
    require(state["stage"] in ("verified", "applying", "applied"), "Verified candidate required")
    require(current(state["manifest"]) == state["target_branch"], "Target checkout switched branches")
    root = Path(state["manifest"]["target"]["root"])
    report = read_document(run / "verification.json")
    require(digest(report) == state["report"], "Verification report changed")
    before, after = snapshot(run / "baseline"), snapshot(run / "candidate")
    require(digest(before) == state["baseline"] and digest(after) == report["candidate_sha256"],
            "Reviewed snapshots changed")
    names = report["paths"]
    gitdir = Path(git(root, "rev-parse", "--absolute-git-dir").stdout.decode().strip())
    with lock(gitdir / "ai-factory-retrofit.lock"):
        require(current(state["manifest"]) == state["target_branch"], "Target checkout switched branches")
        for name in names:
            path = target_path(root, name)
            expected = [before.get(name)]
            if state["stage"] in ("applying", "applied"):
                expected.append(after.get(name))
            require(fingerprint(path) in expected, f"Overlapping target edit: {name}")
            rc = git(root, "--literal-pathspecs", "diff", "--cached", "--quiet", "--no-ext-diff",
                     "HEAD", "--", name, allowed=(0, 1)).returncode
            require(rc == 0, f"Overlapping staged edit: {name}")
        if state["stage"] == "verified":
            review = read_document(run / "review.json")
            require(review.get("report_sha256") == state["report"], "Review is for a different report")
            for role in ("code_review", "security_review"):
                decision = review.get(role)
                require(isinstance(decision, dict) and decision.get("status") == "approved"
                        and all(isinstance(decision.get(key), str) and decision[key].strip()
                                for key in ("reviewer", "evidence")),
                        f"Missing or blocking {role}")
            acceptance = digest({"report": state["report"], "review": review})
            approve("G2", acceptance)
            state["review"] = review
            state["g2"] = {"operator": getpass.getuser(), "utc": datetime.now(timezone.utc).isoformat(),
                           "report": state["report"], "acceptance_sha256": acceptance}
        if state["stage"] == "applied":
            require(all(fingerprint(root / n) == after.get(n) for n in names), "Delivered content changed")
            return
        state["stage"] = "applying"
        save(run / "state.json", state)
        for name in names:
            path = target_path(root, name)
            observed = fingerprint(path)
            if observed == after.get(name):
                continue
            require(observed == before.get(name), f"Target drift: {name}")
            if name not in after:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                    temp = Path(tmp.name)
                try:
                    shutil.copyfile(run / "candidate" / name, temp)
                    temp.chmod(0o755 if after[name][1] else 0o644)
                    require(fingerprint(temp) == after[name], "Candidate drift")
                    os.replace(temp, path)
                finally:
                    temp.unlink(missing_ok=True)
        require(all(fingerprint(root / n) == after.get(n) for n in names), "Delivery mismatch")
        state["stage"] = "applied"
        save(run / "state.json", state)


@contextlib.contextmanager
def lock(path):
    with path.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "verify", "apply", "status"))
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--manifest")
    parser.add_argument("--plan")
    args = parser.parse_args()
    run = args.run.resolve()
    if args.action == "prepare":
        require(args.manifest and args.plan, "Supply --manifest and --plan")
        prepare(run, read_document(args.manifest), read_document(args.plan))
        return
    with lock(run / "run.lock"):
        state = read_document(run / "state.json")
        require(digest(state["plan"]) == state["plan_sha256"], "Plan changed")
        if args.action == "status":
            print(state["stage"])
        elif args.action == "verify":
            verify(run, state)
        else:
            apply(run, state)


if __name__ == "__main__":
    try:
        main()
    except (DiscoveryError, OSError, ValueError, subprocess.TimeoutExpired, EOFError) as exc:
        sys.exit(f"retrofit delivery: {exc}")
