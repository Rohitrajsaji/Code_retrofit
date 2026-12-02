import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import delivery
from discover import DiscoveryError, discover


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.repo = root / "repo"
        self.repo.mkdir()
        self.run = root / "run"
        self.git("init", "--template=")
        (self.repo / "value").write_text("before")
        self.git("add", "value")
        self.git("commit", "-m", "base")
        self.git("branch", "target")
        (self.repo / "value").write_text("after")
        self.git("commit", "-am", "source")
        self.git("branch", "source")
        self.git("switch", "target")
        self.manifest = discover(self.repo, "source", self.repo, "target")
        self.plan = dict(schema_version=1, manifest_sha256=self.manifest["manifest_sha256"],
                         questions=[], allowed_paths=["value"], preservation=[dict(
                             id="SRC-0001", disposition="bring_over", reason="carry change",
                             test_ids=["T"], question_ids=[])], tests=[dict(
                                 id="T", behavior="new value", check="read value",
                                 expected_result="after", argv=["grep", "-qx", "after", "value"])])

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.test", "-c", "commit.gpgsign=false", *args],
            stderr=subprocess.DEVNULL)

    def state(self):
        return json.loads((self.run / "state.json").read_text())

    def prepare(self):
        with patch.object(delivery, "approve"):
            delivery.prepare(self.run, self.manifest, self.plan)
        (self.run / "candidate/value").write_text("after")

    def verify(self):
        # Exercise the real check on trusted fixture data. Sandbox availability is tested separately.
        def fixture_checks(root, checks):
            return [dict(id=c["id"], argv=c["argv"],
                         exit=subprocess.run(c["argv"], cwd=root).returncode) for c in checks]
        with patch.object(delivery, "run_checks", fixture_checks):
            delivery.verify(self.run, self.state())

        self.review()

    def review(self):
        decision = {"status": "approved", "reviewer": "fixture reviewer", "evidence": "fixture diff inspected"}
        (self.run / "review.json").write_text(json.dumps(dict(report_sha256=self.state()["report"],
            code_review=decision, security_review=decision)))

    def test_missing_review_blocks(self):
        self.prepare()
        self.verify()
        (self.run / "review.json").unlink()
        with self.assertRaises(FileNotFoundError):
            delivery.apply(self.run, self.state())
        self.assertEqual(self.state()["stage"], "verified")

    def test_delivery_and_repeat(self):
        self.prepare()
        self.verify()
        self.assertEqual((self.repo / "value").read_text(), "before")
        with patch.object(delivery, "approve") as approval:
            delivery.apply(self.run, self.state())
            delivery.apply(self.run, self.state())
            approval.assert_called_once()
        self.assertEqual((self.repo / "value").read_text(), "after")
        self.assertEqual(self.git("diff", "--cached"), b"")

    def test_staged_overlap_blocks(self):
        self.prepare()
        self.verify()
        (self.repo / "value").write_text("staged")
        self.git("add", "value")
        (self.repo / "value").write_text("before")
        with self.assertRaisesRegex(DiscoveryError, "staged"):
            delivery.apply(self.run, self.state())

    def test_candidate_drift_blocks(self):
        self.prepare()
        self.verify()
        (self.run / "candidate/value").write_text("different")
        with self.assertRaisesRegex(DiscoveryError, "snapshots changed"):
            delivery.apply(self.run, self.state())

    def test_outside_scope_blocks(self):
        self.prepare()
        (self.run / "candidate/other").write_text("extra")
        with self.assertRaisesRegex(DiscoveryError, "out-of-scope"):
            self.verify()

    def test_failed_verification_blocks_delivery(self):
        self.prepare()
        (self.run / "candidate/value").write_text("wrong")
        with self.assertRaisesRegex(DiscoveryError, "verification failed"):
            self.verify()
        with self.assertRaisesRegex(DiscoveryError, "Verified candidate"):
            delivery.apply(self.run, self.state())

    def test_unapproved_prepare(self):
        with patch.object(delivery, "approve", side_effect=DiscoveryError("declined")):
            with self.assertRaisesRegex(DiscoveryError, "declined"):
                delivery.prepare(self.run, self.manifest, self.plan)
        self.assertFalse(self.run.exists())

    @unittest.skipUnless(os.environ.get("RETROFIT_SANDBOX_TEST") == "1", "requires enabled Linux namespaces")
    def test_real_sandbox_delivery(self):
        self.prepare()
        delivery.verify(self.run, self.state())
        self.review()
        report = json.loads((self.run / "verification.json").read_text())
        self.assertEqual(report["baseline"][0]["exit"], 1)
        self.assertEqual(report["candidate"][0]["exit"], 0)
        with patch.object(delivery, "approve"):
            delivery.apply(self.run, self.state())
        self.assertEqual((self.repo / "value").read_text(), "after")

    def test_interrupted_apply_resumes(self):
        self.prepare()
        self.verify()
        with patch.object(delivery, "approve"), patch.object(delivery.shutil, "copyfile", side_effect=OSError):
            with self.assertRaises(OSError):
                delivery.apply(self.run, self.state())
        self.assertEqual(self.state()["stage"], "applying")
        delivery.apply(self.run, self.state())
        self.assertEqual(self.state()["stage"], "applied")
