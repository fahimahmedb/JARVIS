"""P0.2 local simulated security tests: STOP, expiry-after-effect, anti-Quant, retired model."""
from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis import oracle_wake
from jarvis.authorized_documents import AuthorizedDocumentSchedule
from jarvis.core import LOCAL_READONLY_IDEMPOTENT_OPS, Refusal, Store, canonical, digest, observe
from tests import test_m03_authorized_schedule as sched_fixture
from tests.test_m03_authorized_schedule import A, B, controller, row

ROOT = Path(__file__).resolve().parents[1]
QUANT_UNITS = (
    "quant-research-worker-v2.timer",
    "quant-research-worker.timer",
    "quant-research-worker.service",
    "quant-research-worker-v2.service",
)


def _extract_assert_quant_inactive(script_path: Path) -> str:
    text = script_path.read_text(encoding="utf-8")
    m = re.search(
        r"(assert_quant_units_inactive\(\)\s*\{.*?\n\})",
        text,
        re.DOTALL,
    )
    if not m:
        raise AssertionError(f"assert_quant_units_inactive missing in {script_path}")
    return m.group(1)


class P02LocalSecurityTests(unittest.TestCase):
    def test_p02_doc_expiry_after_effect_before_receipt_quarantines_across_restart(self):
        case = sched_fixture.AuthorizedDocumentScheduleTest()
        self.addCleanup(case.doCleanups)
        case.setUp()

        clock = [time.time()]
        effects = []

        with Store(case.path, case.fixtures) as store:
            doc_a, _, _ = case.submit(store, A, "expiry-after-effect-doc")
            doc_b, _, _ = case.submit(store, B, "independent-peer-doc")
            orig_factory = doc_a._reader_factory

            class SpyAdapter:
                def __init__(self, inner):
                    self.inner = inner

                def read(self, *args):
                    return self.inner.read(*args)

                def verify(self, *args):
                    res = self.inner.verify(*args)
                    effects.append(("verify", doc_a.task_id))
                    # Simulate lease expiring after effect observed, before durable receipt commit.
                    clock[0] += 35.0
                    return res

            doc_a._reader_factory = lambda req, running: SpyAdapter(orig_factory(req, running))
            with patch("time.time", side_effect=lambda: clock[0]):
                outcome = case.walk(store, doc_a)
            self.assertEqual(outcome["status"], "BLOCK")
            self.assertEqual(outcome["task_id"], doc_a.task_id)
            self.assertEqual(effects, [("verify", doc_a.task_id)])

        # Simulated restart: reopen Store from disk
        with Store(case.path, case.fixtures) as store:
            self.assertEqual(row(store, doc_a.task_id)["status"], "BLOCK")
            self.assertEqual(row(store, doc_a.task_id)["attempts"], 1)
            self.assertEqual(store.status()["receipts"], [])
            self.assertEqual(store.unpark("local"), 0)

            with patch("time.time", side_effect=lambda: clock[0]):
                peer_out = case.walk(store, doc_a, doc_b)
                self.assertEqual(peer_out["status"], "DONE_VERIFIED")
                self.assertEqual(peer_out["task_id"], doc_b.task_id)
                self.assertEqual(case.walk(store, doc_a, doc_b)["status"], "IDLE_NO_ADMISSIBLE_WORK")

            self.assertEqual(effects, [("verify", doc_a.task_id)])
            self.assertEqual(
                store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED' AND task_id=?", (doc_a.task_id,)).fetchone()[0],
                1,
            )
            self.assertEqual([r["task_id"] for r in store.status()["receipts"]], [doc_b.task_id])

    def test_p02_stop_after_effect_before_receipt_quarantines_across_restart(self):
        # Part 1: ordinary task hits STOP after effect observed, before finish/receipt.
        with tempfile.TemporaryDirectory(prefix="p02-stop-ord-") as directory:
            root = Path(directory).resolve()
            fixtures = root / "fixtures"
            fixtures.mkdir(mode=0o700)
            target = fixtures / "item.txt"
            target.write_text("payload\n", encoding="utf-8")
            sha = digest(target.read_bytes())
            db = root / "state.sqlite"
            with Store(db, fixtures, create=True) as store:
                sub = store.submit("proj-a", "sha256", "item.txt", sha, sha, label="ord")
                lease = store.claim("worker-a")
                observed = observe(fixtures, lease["op"], lease["input"])
                store.stop("proj-a", True)
                with self.assertRaisesRegex(Refusal, "STALE_OR_STOPPED_LEASE"):
                    store.finish(lease, observed)
            # Restart & RESUME
            with Store(db, fixtures) as store:
                store.stop("proj-a", False)
                self.assertEqual(store.unpark("local"), 0)
                self.assertIsNone(store.claim("worker-b"))
                self.assertEqual(store.run_once()["status"], "IDLE_NO_ADMISSIBLE_WORK")
                t = store.db.execute("SELECT status, attempts, reason FROM tasks WHERE id=?", (sub["task_id"],)).fetchone()
                self.assertEqual((t["status"], t["attempts"], t["reason"]), ("BLOCK", 1, "STOP_EFFECT_OUTCOME_UNKNOWN"))
                self.assertEqual(store.status()["receipts"], [])

        # Part 2: documentary task hits STOP after verify effect, before receipt commit.
        case = sched_fixture.AuthorizedDocumentScheduleTest()
        self.addCleanup(case.doCleanups)
        case.setUp()
        doc_effects = []
        with Store(case.path, case.fixtures) as store:
            doc_a, _, _ = case.submit(store, A, "stop-after-doc-effect")
            orig_factory = doc_a._reader_factory

            class StopAdapter:
                def __init__(self, inner):
                    self.inner = inner

                def read(self, *args):
                    return self.inner.read(*args)

                def verify(self, *args):
                    res = self.inner.verify(*args)
                    doc_effects.append(doc_a.task_id)
                    with Store(case.path, case.fixtures) as brake:
                        brake.stop(A, True)
                    return res

            doc_a._reader_factory = lambda req, running: StopAdapter(orig_factory(req, running))
            res = case.walk(store, doc_a)
            self.assertEqual(res["status"], "BLOCK")
            self.assertEqual(res["reason"], "STOP_EFFECT_OUTCOME_UNKNOWN")
            self.assertEqual(doc_effects, [doc_a.task_id])

        with Store(case.path, case.fixtures) as store:
            store.stop(A, False)
            self.assertEqual(store.unpark("local"), 0)
            self.assertEqual(case.walk(store, doc_a)["status"], "IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(doc_effects, [doc_a.task_id])
            self.assertEqual(row(store, doc_a.task_id)["status"], "BLOCK")
            self.assertEqual(row(store, doc_a.task_id)["reason"], "STOP_EFFECT_OUTCOME_UNKNOWN")
            self.assertEqual(row(store, doc_a.task_id)["attempts"], 1)
            self.assertEqual(store.status()["receipts"], [])

    def test_p02_ordinary_readonly_idempotent_expiry_vs_uncertain_op(self):
        self.assertEqual(LOCAL_READONLY_IDEMPOTENT_OPS, frozenset({"sha256", "line_count"}))
        with tempfile.TemporaryDirectory(prefix="p02-expiry-class-") as directory:
            root = Path(directory).resolve()
            fixtures = root / "fixtures"
            fixtures.mkdir(mode=0o700)
            target = fixtures / "f.txt"
            target.write_text("abc\n", encoding="utf-8")
            sha = digest(target.read_bytes())
            db = root / "state.sqlite"
            now = 1_700_000_000.0
            with Store(db, fixtures, create=True) as store:
                # 1. Local read-only idempotent op retries after expiry and completes once.
                sub = store.submit("proj-ro", "sha256", "f.txt", sha, sha, label="ro")
                lease = store.claim("w1", seconds=10.0, now=now)
                self.assertEqual(lease["attempts"], 1)
                lease2 = store.claim("w2", seconds=10.0, now=now + 20.0)
                self.assertEqual(lease2["id"], sub["task_id"])
                self.assertEqual(lease2["attempts"], 2)
                proposal = observe(fixtures, lease2["op"], lease2["input"])
                done = store.finish(lease2, proposal, now=now + 21.0)
                self.assertEqual(done["status"], "DONE_VERIFIED")
                self.assertEqual(len(store.status()["receipts"]), 1)

                # 2. Non-idempotent / unknown op whose lease expires quarantines permanently.
                ext_id = "f" * 64
                with store.tx():
                    store.db.execute("INSERT OR IGNORE INTO projects VALUES('proj-ext', 0, 0)")
                    store.db.execute(
                        "INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            ext_id,
                            "proj-ext",
                            "external_write",
                            "f.txt",
                            canonical({"ok": True}),
                            sha,
                            "ext",
                            5,
                            "local",
                            "LEASED",
                            "w-ext",
                            1,
                            now + 10.0,
                            1,
                            None,
                        ),
                    )
                    store.event("SUBMITTED", ext_id)
                    store.event("LEASED", ext_id, owner="w-ext", generation=1)

            # Restart and attempt reclaim after expiry
            with Store(db, fixtures) as store:
                self.assertIsNone(store.claim("w-after", now=now + 20.0))
                t = store.db.execute(
                    "SELECT status, owner, lease_until, generation, attempts, reason FROM tasks WHERE id=?",
                    (ext_id,),
                ).fetchone()
                self.assertEqual(t["status"], "BLOCK")
                self.assertIsNone(t["owner"])
                self.assertIsNone(t["lease_until"])
                self.assertEqual(t["generation"], 2)
                self.assertEqual(t["attempts"], 1)
                self.assertEqual(t["reason"], "EXPIRED_EFFECT_OUTCOME_UNKNOWN")
                self.assertEqual(store.unpark("local"), 0)
                self.assertIsNone(store.claim("w-after-2", now=now + 30.0))
                self.assertEqual(len(store.status()["receipts"]), 1)

    def test_p02_systemd_unit_has_no_quant_dependency_or_pullin(self):
        service = (ROOT / "deploy/systemd/jarvis-oracle.service").read_text(encoding="utf-8")
        timer = (ROOT / "deploy/systemd/jarvis-oracle.timer").read_text(encoding="utf-8")
        for name, content in (("jarvis-oracle.service", service), ("jarvis-oracle.timer", timer)):
            with self.subTest(unit=name):
                # No Quant unit reference in any non-comment directive line.
                active_lines = [ln for ln in content.splitlines() if ln.strip() and not ln.strip().startswith("#")]
                for ln in active_lines:
                    self.assertNotIn("quant", ln.lower(), f"unexpected Quant reference in {name}: {ln}")
        self.assertIn("--model ${JARVIS_MODEL}", service)
        self.assertIn("--model-port ${JARVIS_MODEL_PORT}", service)
        for directive in ("NoNewPrivileges=yes", "ProtectSystem=strict", "IPAddressDeny=any", "IPAddressAllow=localhost"):
            self.assertIn(directive, service)

    def test_p02_deploy_scripts_never_reactivate_quant_simulated(self):
        bash = shutil.which("bash")
        self.assertIsNotNone(bash)
        scripts = (
            ROOT / "deploy/oracle_stage.sh",
            ROOT / "deploy/oracle_m01_repair.sh",
            ROOT / "deploy/oracle_m02_stage.sh",
        )
        for script in scripts:
            with self.subTest(script=script.name):
                syn = subprocess.run([bash, "-n", str(script)], capture_output=True, text=True)
                self.assertEqual(syn.returncode, 0, syn.stderr)
                src = script.read_text(encoding="utf-8")
                self.assertNotIn("restore_timer", src)
                self.assertNotRegex(src, r"systemctl\s+(start|stop|restart|enable|reload)\b")
                fn_def = _extract_assert_quant_inactive(script)

                with tempfile.TemporaryDirectory(prefix="p02-fake-systemctl-") as bin_dir:
                    stub = Path(bin_dir) / "systemctl"
                    stub.write_text(
                        "#!/usr/bin/env bash\n"
                        "if [[ \"$1\" != \"show\" ]]; then exit 99; fi\n"
                        "unit=\"$2\"\n"
                        "if [[ \"$unit\" == \"${FAIL_UNIT:-}\" ]]; then exit 1; fi\n"
                        "if [[ \"$unit\" == \"${ACTIVE_UNIT:-}\" ]]; then echo \"${ACTIVE_STATE:-active}\"; exit 0; fi\n"
                        "echo inactive\n",
                        encoding="utf-8",
                    )
                    stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
                    base_env = {"PATH": f"{bin_dir}:{os.defpath}"}
                    snippet = "TIMER=quant-research-worker-v2.timer\n" + fn_def + "\nassert_quant_units_inactive\n"

                    # Nominal: all 4 Quant units inactive -> exit 0
                    ok = subprocess.run([bash, "-euo", "pipefail", "-c", snippet], env=base_env, capture_output=True, text=True)
                    self.assertEqual(ok.returncode, 0, ok.stderr)

                    # Fail closed on active / activating / failed / systemctl error
                    for unit in QUANT_UNITS:
                        for state in ("active", "activating", "failed"):
                            bad = subprocess.run(
                                [bash, "-euo", "pipefail", "-c", snippet],
                                env={**base_env, "ACTIVE_UNIT": unit, "ACTIVE_STATE": state},
                                capture_output=True,
                                text=True,
                            )
                            self.assertEqual(bad.returncode, 2)
                            self.assertIn("BLOCK_QUANT_UNIT_NOT_INACTIVE", bad.stderr)
                    err = subprocess.run(
                        [bash, "-euo", "pipefail", "-c", snippet],
                        env={**base_env, "FAIL_UNIT": QUANT_UNITS[0]},
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(err.returncode, 2)
                    self.assertIn("BLOCK_QUANT_UNIT_STATE_UNKNOWN", err.stderr)

                # Direct invocation must immediately fail closed before touching systemctl/sudo.
                direct = subprocess.run(
                    [bash, str(script)],
                    env={"PATH": "/usr/bin:/bin"},
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(direct.returncode, 2, direct.stdout + direct.stderr)
                self.assertIn("BLOCK_LEGACY_QUANT_GPTOSS_STAGE_RUNNER", direct.stderr)

    def test_p02_oracle_wake_refuses_default_and_retired_gptoss_model(self):
        self.assertFalse(hasattr(oracle_wake, "MODEL"))
        retired_variants = (
            "gpt-oss-10.2b-q4-k-m",
            "GPT-OSS-10.2b-q4-k-m",
            "GPT-OSS-10.2B-Q4-K-M",
            "models/gpt-oss-10.2b-q4-k-m",
            "local:gpt-oss-10.2b-q4-k-m",
            "gpt-oss-10b-q4_k_m.gguf",
            "gpt-oss-10.2b-q4-k-m-v2",
            "gpt-oss-20b",
        )
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(Refusal, "^EXPLICIT_MODEL_REQUIRED$"):
                oracle_wake.resolve_model_config()
            with self.assertRaisesRegex(Refusal, "^EXPLICIT_MODEL_REQUIRED$"):
                oracle_wake.resolve_model_config("   ", 8080)
            for bad_model in retired_variants:
                with self.subTest(bad_model=bad_model):
                    with self.assertRaisesRegex(Refusal, "^HISTORICAL_MODEL_RETIRED$"):
                        oracle_wake.resolve_model_config(bad_model, 8080)
            with patch.dict(os.environ, {"JARVIS_MODEL": "GPT-OSS-10.2b-q4-k-m"}, clear=True):
                with self.assertRaisesRegex(Refusal, "^HISTORICAL_MODEL_RETIRED$"):
                    oracle_wake.resolve_model_config()
            for bad_port in (0, 70000, -1, "abc", True, "65536"):
                with self.subTest(bad_port=bad_port):
                    with self.assertRaisesRegex(Refusal, "^INVALID_MODEL_PORT$"):
                        oracle_wake.resolve_model_config("qwen3.5-4b-instruct", bad_port)
            self.assertEqual(
                oracle_wake.resolve_model_config("qwen3.5-4b-instruct", 8080),
                ("qwen3.5-4b-instruct", 8080),
            )
            self.assertEqual(
                oracle_wake.resolve_model_config("qwen3.5-4b-instruct", "8081"),
                ("qwen3.5-4b-instruct", 8081),
            )
        with patch.dict(os.environ, {"JARVIS_MODEL": "gpt-oss-10.2b-q4-k-m", "JARVIS_MODEL_PORT": "8080"}, clear=True):
            with self.assertRaisesRegex(Refusal, "^HISTORICAL_MODEL_RETIRED$"):
                oracle_wake.resolve_model_config()
        with patch.dict(os.environ, {"JARVIS_MODEL": "qwen3.5-4b-instruct", "JARVIS_MODEL_PORT": "8090"}, clear=True):
            self.assertEqual(oracle_wake.resolve_model_config(), ("qwen3.5-4b-instruct", 8090))


if __name__ == "__main__":
    unittest.main()
