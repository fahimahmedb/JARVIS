"""Cross-process delivery tests: only synthetic data and temporary state."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from jarvis.core import Refusal, canonical, digest
from jarvis import m03_dossier_delivery as d
from dev.m04.run_dossier import request


class DossierDelivery(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        repo, _, _, self.raw = request(self.root)
        self.pin = digest(self.raw)
        self.repo = repo
        self.plan = self.root / "plan.json"
        self.plan.write_bytes(self.raw)
        self.state = self.root / "private"
        self.w = d.Delivery(self.state)

    def call(self, name="case-a", repo=None, raw=None):
        data = self.raw if raw is None else raw
        return d.Delivery(self.state).run(name, data, digest(data), root=repo or self.repo,
                                          mode="LOCAL_MAIN_ONLY")

    def command(self):
        return [sys.executable, "-B", "-m", "jarvis.m03_dossier_delivery", "--state-dir", str(self.state)]

    def args(self):
        return ["--request-id", "case-a", "--plan", str(self.plan),
                "--expected-plan-sha256", self.pin, "--repo-root", str(self.repo)]

    def test_real_chain_and_cached_result_after_new_process(self):
        first = subprocess.check_output(self.command() + ["run"] + self.args(), timeout=6)
        payload = json.loads(first)
        self.assertEqual(payload["attempt"], 1)
        self.assertEqual(payload["request_id"], "case-a")
        self.assertEqual(payload["report"]["counts"]["paths"], 7)
        self.assertEqual(payload["report"]["counts"]["references"], 7)
        self.assertEqual(payload["report"]["plan_sha256"], self.pin)
        self.assertFalse(payload["report"]["mission_qualified"])
        self.assertNotIn(b"MANDAT.md", first)
        # Exact same stored result after the process has ended, with the source
        # now deliberately unavailable. This is not a new successful observation.
        rerun = self.args()
        rerun[-1] = str(self.root / "missing")
        second = subprocess.check_output(self.command() + ["run"] + rerun, timeout=6)
        self.assertEqual(first, second)
        self.assertEqual(self.w.status("case-a")["attempts"], 1)

    def test_historical_delivery_survives_removal_of_the_entire_capture(self):
        from tests.test_m06_literal_archive import archived_fixture
        with TemporaryDirectory() as archived:
            cap, _, _, raw = archived_fixture(Path(archived))
            pin = digest(raw)
            plan_file = Path(archived) / "pinned.json"
            plan_file.write_bytes(raw)
            out = subprocess.check_output(self.command()+["run", "--request-id", "historical",
                      "--plan", str(plan_file), "--expected-plan-sha256", pin, "--capture", str(cap)], timeout=6)
        payload = json.loads(out)
        self.assertEqual(payload["report"]["mode"], "HISTORICAL_CAPTURE_ONLY")
        self.assertEqual(payload["report"]["counts"]["bytes"], 696062)
        self.assertEqual(payload["report"]["source_receipt_sha256"],
                         "2c9d8605f86cdf1cf234ce338732a0c25f82c966f63556efa096057916613406")
        same = subprocess.check_output(self.command()+["readback", "--request-id", "historical",
                         "--expected-plan-sha256", pin, "--expected-delivery-sha256",
                         payload["delivery_sha256"]], timeout=6)
        self.assertEqual(out, same)

    def test_mobile_readback_uses_neither_plan_file_nor_source(self):
        delivered = self.call()
        self.plan.unlink()
        args = ["readback", "--request-id", "case-a", "--expected-plan-sha256", self.pin,
                "--expected-delivery-sha256", delivered["delivery_sha256"]]
        wire = subprocess.check_output(self.command() + args, timeout=6)
        self.assertEqual(delivered, json.loads(wire))
        with self.assertRaisesRegex(Refusal, "PLAN_PIN"):
            self.w.readback("case-a", "0"*64)
        with self.assertRaisesRegex(Refusal, "REPORT_PIN"):
            self.w.readback("case-a", self.pin, expected_delivery="0"*64)
        with self.assertRaisesRegex(Refusal, "NO_COMMITTED_REPORT"):
            self.w.readback("case-b", self.pin)
        self.w.set_stop(True)
        with self.assertRaisesRegex(Refusal, "STOPPED"):
            self.w.readback("case-a", self.pin)

    def test_same_id_cannot_be_rebound(self):
        self.call()
        other = self.root / "variant"
        other.mkdir()
        repo, _, _, raw = request(other, counterfactual=True)
        with self.assertRaisesRegex(Refusal, "REQUEST_CONFLICT"):
            self.call(repo=repo, raw=raw)
        self.assertEqual(self.w.status("case-a")["attempts"], 1)
        replacement = self.call("case-b", repo=repo, raw=raw)
        self.assertEqual(replacement["report"]["counts"]["references"], 8)

    def test_contending_process_cannot_start_second_read(self):
        with self.w.read_slot():
            r = subprocess.run(self.command() + ["run"] + self.args(), timeout=6,
                               capture_output=True, check=False)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, b"")
        self.assertIn(b"M03_DELIVERY_BUSY", r.stderr)
        self.assertEqual(self.w.status("case-a")["attempts"], 0)

    def test_stop_survives_restart_and_forbids_cached_republication(self):
        self.call()
        one = self.w.set_stop(True)
        self.assertEqual(one, d.Delivery(self.state).set_stop(True))
        with self.assertRaisesRegex(Refusal, "STOPPED"):
            self.call(repo=self.root/"missing")
        self.assertTrue(d.Delivery(self.state).status("case-a")["stopped"])
        self.assertGreater(self.w.set_stop(False)["stop_epoch"], one["stop_epoch"])
        self.assertEqual(self.call()["attempt"], 1)

    def test_stop_and_resume_during_read_reject_late_result(self):
        before, release = threading.Event(), threading.Event()
        real, errors = d.read_and_review, []
        def delay(*args, **kwargs):
            result = real(*args, **kwargs)
            before.set()
            if not release.wait(5):
                raise RuntimeError("test wait")
            return result
        def ask():
            try:
                self.call()
            except Exception as exc:
                errors.append(str(exc))
        with patch.object(d, "read_and_review", delay):
            worker=threading.Thread(target=ask)
            worker.start()
            try:
                self.assertTrue(before.wait(5))
                self.assertEqual(self.w.status("case-a")["status"], "READ_REGISTERED_NO_RESULT")
                self.w.set_stop(True)
                self.w.set_stop(False)
            finally:
                release.set()
                worker.join(6)
        self.assertEqual(errors, ["M03_DELIVERY_STOP_INVALIDATED"])
        self.assertEqual(self.w.status("case-a")["status"], "STOP_INVALIDATED")
        self.assertEqual(self.call()["attempt"], 2)

    def test_process_crash_and_retry_without_duplicate_delivery(self):
        code = ("import os,sys; from pathlib import Path; "
                "from jarvis import m03_dossier_delivery as d; "
                "d.read_and_review=lambda *a,**k:os._exit(37); "
                "d.Delivery(sys.argv[1]).run('case-a',Path(sys.argv[2]).read_bytes(),"
                "sys.argv[3],root=sys.argv[4],mode='LOCAL_MAIN_ONLY')")
        crashed = subprocess.run([sys.executable,"-B","-c",code,str(self.state),str(self.plan),self.pin,
                                  str(self.repo)], timeout=6, capture_output=True, check=False)
        self.assertEqual(crashed.returncode, 37)
        self.assertEqual(crashed.stdout, b"")
        self.assertEqual(self.w.status("case-a")["status"], "INTERRUPTED_NO_RESULT")
        self.assertEqual(self.call()["attempt"], 2)
        self.assertEqual(self.call(repo=self.root/"missing")["attempt"], 2)

    def test_failed_or_unexpected_output_is_not_deliverable(self):
        real=d.read_and_review
        def expanded(*a, **k):
            report=real(*a,**k)
            report.pop("report_sha256")
            report["unapproved_future_field"] = "[synthetic placeholder]"
            return d.signed_shape(report,"report_sha256")
        with patch.object(d, "read_and_review", expanded):
            with self.assertRaisesRegex(Refusal, "REPORT_SCOPE"):
                self.call()
        self.assertEqual(self.w.status("case-a")["status"], "FAILED_NO_RESULT")
        self.assertEqual(self.call()["attempt"], 2)

    def test_corrupted_cache_is_not_silently_emitted_or_reexecuted(self):
        self.call()
        with sqlite3.connect(self.state/"state.sqlite") as db:
            db.execute("UPDATE requests SET report=? WHERE id='case-a'", (canonical(dict(marker="test")),))
        with self.assertRaisesRegex(Refusal, "STORED_DELIVERY"):
            self.call()
        self.assertEqual(self.w.status("case-a")["attempts"], 1)

    def test_shared_or_redirected_state_refused(self):
        nope=self.root/"public"; nope.mkdir(mode=0o755)
        nope.chmod(0o755)
        with self.assertRaisesRegex(Refusal,"PRIVATE_STATE"):
            d.Delivery(nope)
        redir=self.root/"redirected"; redir.symlink_to(self.state,target_is_directory=True)
        with self.assertRaisesRegex(Refusal,"PRIVATE_STATE"):
            d.Delivery(redir)


if __name__ == "__main__":
    unittest.main()
