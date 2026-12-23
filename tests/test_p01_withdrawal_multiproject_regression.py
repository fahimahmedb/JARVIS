"""P0.1 combined non-regression: #140 withdrawal + #144 multi-project + #143 exact revision."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from dev.m01.document_ed25519 import make_verifier
from dev.m04 import two_project_advice_schedule_fixture as mp_fixture
from dev.m04.bound_tool_advice_fixture import make as make_advice_repo
from dev.m04.git_document_fixture import (
    make_local_git_adapter,
    make_local_git_exact_loader,
    make_local_git_size_inspector,
)
from jarvis.authorized_advice_readback import BOUND, COUNT_ONLY, advice_for_current
from jarvis.authorized_advice_wake import AdviceWake, AdviceWakeSchedule, NONE, READY
from jarvis.authorized_document_reader import L06_MAX_FILE
from jarvis.authorized_documents import (
    AuthorizedDocuments,
    DocumentSizePolicy,
    WITHDRAW_DOMAIN,
    _WITHDRAW_EVENT,
    build_request,
)
from jarvis.core import Refusal, Store, canonical, digest
from jarvis.memory import GitMemory
from jarvis.pilot import Workspace
from jarvis.tools import Grant, ToolBroker
from tests import test_m03_authorized_documents as signed
from tests.test_m03_document_withdrawal import signed_withdrawal


def _setup_scope_with_withdrawal(root: Path, db: Path, project: str, mode: str) -> dict:
    """Mirror two_project_advice_schedule_fixture.setup_scope, also returning a signed withdrawal wire."""
    home = root / project
    home.mkdir(mode=0o700)
    checkpoint = home / "private-companion"
    checkpoint.mkdir(mode=0o700)
    repo, draft, _ = make_advice_repo(home, mode=mode)
    req = build_request(
        project=project,
        owner=signed.OWNER,
        recipient=signed.RECIPIENT,
        repository=f"fixture/{project}",
        commit=draft["commit"],
        files=draft["files"],
    )
    keys = home / "fixture-keys"
    keys.mkdir(mode=0o700)
    owner = signed.setup_key(keys, home / "owner.pub", "owner")
    recipient = signed.setup_key(keys, home / "recipient.pub", "recipient")
    admit_wire = signed.signed(owner, dict(signed.claims("admit", req), project=project))
    read_wire = signed.signed(recipient, dict(signed.claims("read", req), project=project))
    owner_key_bytes = owner.read_bytes()
    owner.unlink()
    recipient.unlink()
    keys.rmdir()

    def reader(bound, running):
        assert bound == req
        return make_local_git_adapter(repo, req["repository"], req["commit"], running, max_file_bytes=L06_MAX_FILE)

    def load_exact(bound):
        assert bound == req
        return make_local_git_exact_loader(repo, req["commit"], max_file_bytes=L06_MAX_FILE)

    wake = AdviceWake(
        checkpoint_dir=checkpoint,
        reader_factory=reader,
        load_exact=load_exact,
        maximum=L06_MAX_FILE,
        count_only_if_basis_missing=True,
    )
    inspector = make_local_git_size_inspector(repo, req["repository"], req["commit"])
    metadata = db.stat()
    controller = AuthorizedDocuments(
        project=project,
        request=req,
        audience=signed.AUDIENCE,
        db_path=db,
        db_identity=(metadata.st_dev, metadata.st_ino),
        service_uid=metadata.st_uid,
        trusted_owner_verify=make_verifier(home / "owner.pub"),
        trusted_recipient_verify=make_verifier(home / "recipient.pub"),
        reader_factory=wake.reader_factory,
        size_policy=DocumentSizePolicy(inspector, max_file_bytes=L06_MAX_FILE),
    )

    def make_withdraw_wire(store: Store) -> bytes:
        now = int(time.time())
        claims = {
            "action": "withdraw",
            "project": controller.project,
            "audience": signed.AUDIENCE,
            "principal": signed.OWNER,
            "task_id": controller.task_id,
            "origin_sha256": digest(canonical(store.provenance(controller.task_id)).encode()),
            "issued_at": now,
            "expires_at": now + 120,
        }
        with tempfile.TemporaryDirectory(prefix="p01-withdraw-key-") as key_dir:
            key_path = Path(key_dir) / "owner.pem"
            key_path.write_bytes(owner_key_bytes)
            key_path.chmod(0o600)
            return signed_withdrawal(key_path, claims, WITHDRAW_DOMAIN)

    return {
        "project": project,
        "repo": repo,
        "checkpoint": checkpoint,
        "controller": controller,
        "wake": wake,
        "admit_wire": admit_wire,
        "read": read_wire,
        "make_withdraw_wire": make_withdraw_wire,
    }


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-c", "protocol.allow=never", "-c", "core.hooksPath=/dev/null", "-C", str(repo), *args],
        text=True,
    ).strip()


class P01WithdrawalMultiprojectRegressionTest(unittest.TestCase):
    def test_withdraw_alpha_preserves_beta_with_identical_counters(self):
        with tempfile.TemporaryDirectory(prefix="p01-withdraw-mp-") as directory:
            root = Path(directory).resolve()
            db = root / "native.db"
            fixtures = root / "fixtures"
            fixtures.mkdir(mode=0o700)
            with Store(db, fixtures, create=True):
                pass

            alpha = _setup_scope_with_withdrawal(root, db, "fixture-alpha", "contradiction")
            beta = _setup_scope_with_withdrawal(root, db, "fixture-beta", "copy")
            group = AdviceWakeSchedule(((alpha["controller"], alpha["wake"]), (beta["controller"], beta["wake"])))

            with Store(db, fixtures) as store:
                self.assertEqual(alpha["controller"].admit(store, alpha["admit_wire"])["status"], "PENDING")
                self.assertEqual(beta["controller"].admit(store, beta["admit_wire"])["status"], "PENDING")

                seen_tasks = set()
                for _ in range(2):
                    out = group.cycle(signed.supervisor(store))
                    self.assertEqual(out["execution"]["status"], "DONE_VERIFIED")
                    self.assertEqual(out["companion"], READY)
                    tid = out["execution"]["task_id"]
                    self.assertNotIn(tid, seen_tasks)
                    seen_tasks.add(tid)

                self.assertEqual(seen_tasks, {alpha["controller"].task_id, beta["controller"].task_id})
                self.assertEqual(
                    store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0],
                    2,
                )
                for scope in (alpha, beta):
                    row = store.db.execute(
                        "SELECT status, attempts FROM tasks WHERE id=?",
                        (scope["controller"].task_id,),
                    ).fetchone()
                    self.assertEqual(row["status"], "DONE_VERIFIED")
                    self.assertEqual(row["attempts"], 1)
                    leased_for_task = store.db.execute(
                        "SELECT COUNT(*) FROM events WHERE kind='LEASED' AND task_id=?",
                        (scope["controller"].task_id,),
                    ).fetchone()[0]
                    self.assertEqual(leased_for_task, 1)

            # Remove disposable source mirrors before any readback
            shutil.rmtree(alpha["repo"])
            shutil.rmtree(beta["repo"])

            def read_advice(scope, native, view, fence):
                return advice_for_current(
                    scope["controller"],
                    view,
                    fence,
                    signed_read=scope["read"],
                    current_readback=native,
                    checkpoint_dir=scope["checkpoint"],
                    may_release=lambda: True,
                )

            # Initial readback: identical counters, distinct advice, zero recalculation
            db_before_read = db.read_bytes()
            with Store(db, fixtures) as view, Store(db, fixtures) as fence, fence.tx():
                a_res = alpha["controller"].read_result(view, alpha["read"])
                b_res = beta["controller"].read_result(view, beta["read"])
                self.assertEqual(a_res["result"], b_res["result"])
                self.assertEqual(a_res["result"]["documents"], 7)
                self.assertEqual(a_res["result"]["queries"], 19)
                self.assertNotEqual(a_res["receipt_sha256"], b_res["receipt_sha256"])

                a_adv = read_advice(alpha, a_res, view, fence)
                b_adv = read_advice(beta, b_res, view, fence)
                self.assertEqual(a_adv.status, BOUND)
                self.assertEqual(a_adv.advice["decision"], "ABSTENTION_SUR_PREUVES_CONTRADICTOIRES")
                self.assertEqual(b_adv.status, BOUND)
                self.assertEqual(b_adv.advice["decision"], "USAGE_REEL_NON_ETABLI")
            self.assertEqual(db.read_bytes(), db_before_read)

            # Signed withdrawal of Alpha (#140) while preserving Beta (#144)
            with Store(db, fixtures) as store:
                alpha_receipt_before = store.db.execute(
                    "SELECT evidence FROM receipts WHERE task_id=?",
                    (alpha["controller"].task_id,),
                ).fetchone()[0]
                beta_receipt_before = store.db.execute(
                    "SELECT evidence FROM receipts WHERE task_id=?",
                    (beta["controller"].task_id,),
                ).fetchone()[0]
                withdraw_wire = alpha["make_withdraw_wire"](store)
                notice = alpha["controller"].withdraw(store, withdraw_wire)
                self.assertEqual(notice["status"], "RETIRED_HISTORY_PRESERVED")
                self.assertEqual(alpha["controller"].withdraw(store, withdraw_wire)["status"], "NO_CHANGE_REQUIRED")
                self.assertEqual(
                    store.db.execute(
                        "SELECT COUNT(*) FROM events WHERE kind=? AND task_id=?",
                        (_WITHDRAW_EVENT, alpha["controller"].task_id),
                    ).fetchone()[0],
                    1,
                )
                # Neither project is globally stopped
                self.assertFalse(store.status()["global_stop"])
                self.assertEqual(
                    {p["id"]: p["stopped"] for p in store.status()["projects"]},
                    {"fixture-alpha": 0, "fixture-beta": 0},
                )

            with Store(db, fixtures) as view, Store(db, fixtures) as fence, fence.tx():
                # Alpha's advice is retired (COUNT_ONLY), historical receipt & readback remain intact
                a_after = alpha["controller"].read_result(view, alpha["read"])
                self.assertEqual(a_after, a_res)
                a_adv_after = read_advice(alpha, a_after, view, fence)
                self.assertEqual(a_adv_after.status, COUNT_ONLY)
                self.assertIsNone(a_adv_after.advice)

                # Beta's receipt, advice, and citations stay strictly intact and readable
                b_after = beta["controller"].read_result(view, beta["read"])
                self.assertEqual(b_after, b_res)
                b_adv_after = read_advice(beta, b_after, view, fence)
                self.assertEqual(b_adv_after.status, BOUND)
                self.assertEqual(b_adv_after.advice["decision"], "USAGE_REEL_NON_ETABLI")
                git_source_row = next(r for r in b_adv_after.advice["outils"] if r["outil"] == "git.source")
                resolved = [b_adv_after.resolve(s["source"], s["ligne"]) for s in git_source_row["test"]["sources"]]
                self.assertEqual({r["constat"] for r in resolved}, {"PASS"})

            # Another scheduler cycle must cause zero recalculation / zero second attempt
            with Store(db, fixtures) as store:
                idle = group.cycle(signed.supervisor(store))
                self.assertEqual(idle["companion"], NONE)
                self.assertEqual(
                    store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0],
                    2,
                )
                self.assertEqual(
                    store.db.execute(
                        "SELECT evidence FROM receipts WHERE task_id=?",
                        (alpha["controller"].task_id,),
                    ).fetchone()[0],
                    alpha_receipt_before,
                )
                self.assertEqual(
                    store.db.execute(
                        "SELECT evidence FROM receipts WHERE task_id=?",
                        (beta["controller"].task_id,),
                    ).fetchone()[0],
                    beta_receipt_before,
                )
                for scope in (alpha, beta):
                    row = store.db.execute(
                        "SELECT status, attempts FROM tasks WHERE id=?",
                        (scope["controller"].task_id,),
                    ).fetchone()
                    self.assertEqual(row["status"], "DONE_VERIFIED")
                    self.assertEqual(row["attempts"], 1)

            # STOP Beta: readback refused while receipt stays intact; RESUME triggers zero re-execution
            with Store(db, fixtures) as brake:
                brake.stop("fixture-beta", True)
            with Store(db, fixtures) as view:
                with self.assertRaises(Refusal):
                    beta["controller"].read_result(view, beta["read"])
                self.assertEqual(
                    view.db.execute(
                        "SELECT evidence FROM receipts WHERE task_id=?",
                        (beta["controller"].task_id,),
                    ).fetchone()[0],
                    beta_receipt_before,
                )
            with Store(db, fixtures) as brake:
                brake.stop("fixture-beta", False)
                idle_after_resume = group.cycle(signed.supervisor(brake))
                self.assertEqual(idle_after_resume["companion"], NONE)
                self.assertEqual(
                    brake.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0],
                    2,
                )
                for scope in (alpha, beta):
                    row = brake.db.execute(
                        "SELECT status, attempts FROM tasks WHERE id=?",
                        (scope["controller"].task_id,),
                    ).fetchone()
                    self.assertEqual(row["status"], "DONE_VERIFIED")
                    self.assertEqual(row["attempts"], 1)

    def test_stop_quarantines_leased_task_without_retry_on_resume(self):
        with tempfile.TemporaryDirectory(prefix="p01-stop-quarantine-") as directory:
            root = Path(directory).resolve()
            fixtures = root / "fixtures"
            fixtures.mkdir(mode=0o700)
            sample = fixtures / "a.txt"
            sample.write_text("hello\n", encoding="utf-8")
            sha = digest(sample.read_bytes())
            db = root / "state.sqlite"
            with Store(db, fixtures, create=True) as store:
                sub = store.submit("proj-a", "sha256", "a.txt", sha, sha, label="sample")
                self.assertEqual(sub["status"], "PENDING")
                lease = store.claim("worker-1")
                self.assertIsNotNone(lease)
                store.stop("proj-a", True)
                row = store.db.execute(
                    "SELECT status, attempts, reason FROM tasks WHERE id=?",
                    (sub["task_id"],),
                ).fetchone()
                self.assertEqual(row["status"], "BLOCK")
                self.assertEqual(row["attempts"], 1)
                self.assertEqual(row["reason"], "STOP_EFFECT_OUTCOME_UNKNOWN")
                store.stop("proj-a", False)
                self.assertIsNone(store.claim("worker-2"))

    def test_exact_revision_refused_before_blob_read(self):
        with tempfile.TemporaryDirectory(prefix="p01-exact-rev-") as directory:
            base = Path(directory).resolve()
            ws_root = base / "synthetic-ws"
            repos = ws_root / "repos"
            cache = ws_root / "cache"
            repos.mkdir(parents=True, mode=0o700)
            cache.mkdir(parents=True, mode=0o700)
            repo = repos / "synthetic-repo"
            repo.mkdir(mode=0o700)
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.name", "fixture")
            _git(repo, "config", "user.email", "fixture@example.invalid")
            (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
            sha = digest((repo / "a.py").read_bytes())
            manifest = {
                "project": "synthetic-p",
                "tasks": [
                    {
                        "op": "sha256",
                        "name": "a.py",
                        "expected": sha,
                        "source_sha": sha,
                        "label": "check",
                        "priority": 1,
                        "capability": "local",
                    }
                ],
            }
            (repo / "jarvis.json").write_text(canonical(manifest), encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "v1")
            head_commit = _git(repo, "rev-parse", "HEAD")
            wrong_commit = ("0" if head_commit[0] != "0" else "1") + head_commit[1:]

            (ws_root / "catalog.json").write_text(
                canonical({"projects": [{"project": "synthetic-p", "repo": "synthetic-repo"}]}),
                encoding="utf-8",
            )
            with Store(ws_root / "state.sqlite", cache, create=True):
                pass

            memory = GitMemory(repos, "synthetic-repo", "synthetic-p")
            with patch.object(GitMemory, "_blob", side_effect=AssertionError("blob must not be read")):
                with self.assertRaisesRegex(Refusal, "SOURCE_SCOPE_OR_HEAD_MISMATCH"):
                    memory.snapshot(expected_commit=wrong_commit)

            workspace = Workspace("synthetic-ws", base=base)
            broker = ToolBroker(
                workspace,
                Grant("qa", frozenset({"synthetic-p"}), frozenset({"git.source"})),
            )
            with patch.object(GitMemory, "_blob", side_effect=AssertionError("blob must not be read")):
                with self.assertRaisesRegex(Refusal, "SOURCE_SCOPE_OR_HEAD_MISMATCH"):
                    broker.invoke(
                        {
                            "tool": "git.source",
                            "project": "synthetic-p",
                            "args": {"name": "a.py", "commit": wrong_commit},
                        }
                    )

    def test_reused_pr144_two_project_scenarios(self):
        res_group = mp_fixture.test_group()
        self.assertTrue(res_group["same_literal_counts"])
        self.assertTrue(res_group["separate_receipts"])
        self.assertEqual(res_group["per_subject_attempts"], [1, 1])
        self.assertEqual(res_group["native_receipts"], 2)
        res_stop = mp_fixture.after_prepared_candidate_then_stop()
        self.assertTrue(res_stop["candidate_prepared_before_stop"])
        self.assertFalse(res_stop["stopped_advice_or_receipt_present"])
        self.assertTrue(res_stop["peer_own_advice_read_back"])


if __name__ == "__main__":
    unittest.main()
