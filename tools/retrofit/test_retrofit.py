import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from discover import DiscoveryError, discover
from validate_plan import validate_plan


class RetrofitTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / "application"
        self.init_repo(self.repo)
        self.write("rename me.txt", "same old content")
        self.write("common.txt", "base")
        self.commit("baseline")
        self.tip = self.git(self.repo, "rev-parse", "HEAD")

    def git(self, repo, *args):
        return subprocess.run(
            ["git", "-C", str(repo), *args],
            check=True, capture_output=True, text=True,
        ).stdout.strip()

    def init_repo(self, repo):
        repo.mkdir()
        self.git(repo, "init", "--initial-branch=main", "--template=")
        self.git(repo, "config", "user.name", "Retrofit Fixture")
        self.git(repo, "config", "user.email", "fixture@example.test")
        self.git(repo, "config", "commit.gpgsign", "false")

    def write(self, name, content):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def commit(self, message):
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-m", message)

    def divergent(self):
        self.git(self.repo, "switch", "-c", "shipment")
        self.git(self.repo, "mv", "rename me.txt", "renamed.txt")
        self.write("common.txt", "shipment")
        (self.repo / "payload.bin").write_bytes(b"\x00\x80\xff")
        self.commit("shipment")
        self.git(self.repo, "switch", "-c", "inventory", self.tip)
        self.write("rename me.txt", "inventory modified")
        self.write("inventory.txt", "stock")
        self.commit("inventory")

    def test_divergent_manifest_tracks_both_sides_without_writes(self):
        self.divergent()
        self.write("common.txt", "staged work")
        self.git(self.repo, "add", "common.txt")
        self.write("common.txt", "unstaged work")
        self.write("untracked.txt", "untracked work")
        before = self.git(self.repo, "status", "--porcelain")
        manifest = discover(self.repo, "shipment", self.repo, "inventory")
        self.assertEqual(manifest["relationship"], "diverged")
        self.assertEqual(manifest["merge_bases"], [self.tip])
        self.assertEqual(manifest["unique_commit_counts"], {
            "scope": "repository", "source": 1, "target": 1,
        })
        rename, = [change for change in manifest["source_changes"] if change["status"] == "R"]
        self.assertEqual((rename["old_path"], rename["new_path"]), ("rename me.txt", "renamed.txt"))
        binary, = [change for change in manifest["source_changes"] if change["new_path"] == "payload.bin"]
        self.assertEqual(binary["new_object"], self.git(self.repo, "rev-parse", "shipment:payload.bin"))
        overlap, = manifest["potential_path_overlaps"]
        self.assertEqual(overlap["source_change_ids"], [rename["id"]])
        self.assertEqual(self.git(self.repo, "status", "--porcelain"), before)
        self.assertEqual((self.repo / "common.txt").read_text(), "unstaged work")
        self.assertEqual(manifest, discover(self.repo, "shipment", self.repo, "inventory"))

    def test_ancestry_and_equal_snapshots(self):
        self.divergent()
        for source, target, expected in [
            ("main", "shipment", "source_behind"),
            ("shipment", "main", "source_ahead"),
            ("main", self.tip, "equal"),
        ]:
            with self.subTest(expected=expected):
                self.assertEqual(discover(self.repo, source, self.repo, target)["relationship"], expected)

    def test_two_clones_with_independent_commits(self):
        clone = self.root / "other"
        self.git(self.root, "clone", "--template=", str(self.repo), str(clone))
        self.divergent()
        self.git(clone, "config", "user.name", "Retrofit Fixture")
        self.git(clone, "config", "user.email", "fixture@example.test")
        self.git(clone, "config", "commit.gpgsign", "false")
        (clone / "detached tree").mkdir()
        (clone / "detached tree" / "readme").write_text("new work")
        self.git(clone, "add", "-A")
        self.git(clone, "commit", "-m", "independent")
        manifest = discover(self.repo, "shipment", clone, "HEAD")
        self.assertEqual(manifest["relationship"], "diverged")
        self.assertEqual(manifest["merge_bases"], [self.tip])
        self.assertEqual(manifest["target_changes"][0]["new_path"], "detached tree/readme")

    def test_unrelated_history_requests_baseline(self):
        unrelated = self.root / "other"
        self.init_repo(unrelated)
        (unrelated / "different.txt").write_text("other")
        self.git(unrelated, "add", "-A")
        self.git(unrelated, "commit", "-m", "different base")
        manifest = discover(self.repo, "HEAD", unrelated, "HEAD")
        self.assertEqual(manifest["relationship"], "unrelated")
        self.assertIn("two_way_inventory_target_to_source", manifest)
        self.assertEqual(manifest["blocking_gaps"][0]["id"], "baseline-required")
        with self.assertRaisesRegex(DiscoveryError, "discovery blockers"):
            validate_plan(manifest, {"schema_version": 1, "manifest_sha256": manifest["manifest_sha256"]})

    def test_shallow_history_requests_complete_local_checkout(self):
        self.divergent()
        clone = self.root / "shallow"
        self.git(self.root, "clone", "--depth=1", "--branch=shipment", self.repo.as_uri(), str(clone))
        manifest = discover(clone, "HEAD", self.repo, "inventory")
        self.assertEqual(manifest["relationship"], "unknown")
        self.assertEqual(manifest["blocking_gaps"][0]["id"], "incomplete-history")

    def test_directory_file_overlap(self):
        self.git(self.repo, "switch", "-c", "shipment")
        self.write("reservation", "file")
        self.commit("file")
        self.git(self.repo, "switch", "-c", "inventory", self.tip)
        self.write("reservation/policy", "inside directory")
        self.commit("directory")
        manifest = discover(self.repo, "shipment", self.repo, "inventory")
        self.assertEqual(manifest["potential_path_overlaps"], [{
            "source_path": "reservation",
            "target_path": "reservation/policy",
            "source_change_ids": ["SRC-0001"],
            "target_change_ids": ["TGT-0001"],
        }])

    def test_plan_links_every_change_and_invalidates_on_branch_movement(self):
        self.divergent()
        manifest = discover(self.repo, "shipment", self.repo, "inventory")
        plan = {
            "schema_version": 1,
            "manifest_sha256": manifest["manifest_sha256"],
            "questions": [],
            "preservation": [
                {"id": change["id"], "disposition": "combine", "reason": "Preserve the journey",
                 "question_ids": [], "test_ids": ["TC-001"]}
                for change in manifest["source_changes"] + manifest["target_changes"]
            ],
            "tests": [
                {"id": "TC-001", "behavior": "Reserve once", "check": "Local fixture",
                 "expected_result": "One reservation"}
            ],
        }
        result = validate_plan(manifest, plan)
        self.assertEqual(result["status"], "ready_for_human_review")
        replacement_test = copy.deepcopy(plan)
        replacement_test["tests"][0]["expected_result"] = "Alert on duplicate"
        self.assertNotEqual(result["plan_sha256"], validate_plan(manifest, replacement_test)["plan_sha256"])
        incomplete = copy.deepcopy(plan)
        incomplete["preservation"].pop()
        with self.assertRaisesRegex(DiscoveryError, "coverage mismatch"):
            validate_plan(manifest, incomplete)
        excluded = copy.deepcopy(plan)
        excluded["preservation"][0]["disposition"] = "exclude"
        with self.assertRaisesRegex(DiscoveryError, "question_ids"):
            validate_plan(manifest, excluded)
        self.write("extra.txt", "a new target change")
        self.commit("target moves")
        with self.assertRaisesRegex(DiscoveryError, "does not match"):
            validate_plan(discover(self.repo, "shipment", self.repo, "inventory"), plan)

    def test_discover_cli_reports_invalid_ref(self):
        script = Path(__file__).with_name("discover.py")
        result = subprocess.run(
            ["python3", str(script), "--source-repo", str(self.repo), "--source", "missing",
             "--target-repo", str(self.repo), "--target", "HEAD"], capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("retrofit discovery", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_discover_cli_outputs_json(self):
        script = Path(__file__).with_name("discover.py")
        result = subprocess.run(
            ["python3", str(script), "--source-repo", str(self.repo), "--source", "HEAD",
             "--target-repo", str(self.repo), "--target", "HEAD"], capture_output=True, text=True,
            check=True,
        )
        self.assertEqual(json.loads(result.stdout)["relationship"], "equal")


if __name__ == "__main__":
    unittest.main()
