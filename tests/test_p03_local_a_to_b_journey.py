"""P0.3 local isolated A -> autonomous worker -> B journey tests.

Connects PR #131 restitution (NativeRelease, documentary_advice_view,
PrivateTrialWindow, SingleResultSurface) and PR #138 M02 rules
(direct_judgment fix for IDENTITE_CONTRADICTOIRE, closed_evidence_gate) on a
single SQLite Store with zero external network access.
"""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from dev.m01.document_ed25519 import make_verifier
from dev.m02 import closed_evidence_gate as ceg
from dev.m02.l06_tool_judgment import RECONCILE, VERIFY, direct_judgment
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
from tests import test_m03_authorized_documents as signed
from tests.test_m03_document_withdrawal import signed_withdrawal

REPO_ROOT = Path(__file__).resolve().parents[1]
LEASE_READBACK_DIR = REPO_ROOT / "dev" / "m05" / "lease-readback"
COUNTS_RE = re.compile(r"<dd>([0-9]+)</dd>")
M02_CONFIRMED = "Avis documentaire M04, confirmé par la règle M02 sans modèle".encode("utf-8")
M04_ONLY = "Avis documentaire M04.".encode("utf-8")
ADVICE_UNAVAILABLE = "avis indisponible".encode("utf-8")


def _load_release_modules():
    """Load PR #131 modules from the hyphenated lease-readback directory."""
    nr = runpy.run_path(str(LEASE_READBACK_DIR / "native_release.py"))
    ptw_path = str(LEASE_READBACK_DIR)
    added = False
    if ptw_path not in sys.path:
        sys.path.insert(0, ptw_path)
        added = True
    try:
        import importlib
        ptw_mod = importlib.import_module("private_trial_window")
        srs_mod = importlib.import_module("single_result_surface")
    finally:
        if added and ptw_path in sys.path:
            sys.path.remove(ptw_path)
    return nr, ptw_mod, srs_mod


def _make_controller(root: Path, db: Path, req: dict, *, project: str, owner_pub: Path,
                     recipient_pub: Path, repo: Path | None, allow_source: bool):
    checkpoint = root / "private-companion"

    def reader(bound, running):
        if not allow_source or repo is None:
            raise AssertionError("source repo must not be reopened during readback")
        assert bound == req
        return make_local_git_adapter(repo, req["repository"], req["commit"], running, max_file_bytes=L06_MAX_FILE)

    def load_exact(bound):
        if not allow_source or repo is None:
            raise AssertionError("source repo must not be reopened during readback")
        assert bound == req
        return make_local_git_exact_loader(repo, req["commit"], max_file_bytes=L06_MAX_FILE)

    wake = AdviceWake(
        checkpoint_dir=checkpoint,
        reader_factory=reader,
        load_exact=load_exact,
        maximum=L06_MAX_FILE,
        count_only_if_basis_missing=True,
    )
    if allow_source and repo is not None:
        inspector = make_local_git_size_inspector(repo, req["repository"], req["commit"])
    else:
        def inspector(*_args, **_kwargs):
            raise AssertionError("size inspector must not run during readback")
    metadata = db.stat()
    controller = AuthorizedDocuments(
        project=project,
        request=req,
        audience=signed.AUDIENCE,
        db_path=db,
        db_identity=(metadata.st_dev, metadata.st_ino),
        service_uid=metadata.st_uid,
        trusted_owner_verify=make_verifier(owner_pub),
        trusted_recipient_verify=make_verifier(recipient_pub),
        reader_factory=wake.reader_factory,
        size_policy=DocumentSizePolicy(inspector, max_file_bytes=L06_MAX_FILE),
    )
    return controller, wake, checkpoint


def _prepare_scope(base: Path, db: Path, project: str, mode: str) -> dict:
    home = base / project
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
    owner_pub = home / "owner.pub"
    recipient_pub = home / "recipient.pub"
    owner_key = signed.setup_key(keys, owner_pub, "owner")
    recipient_key = signed.setup_key(keys, recipient_pub, "recipient")
    admit_wire = signed.signed(owner_key, dict(signed.claims("admit", req), project=project))
    read_wire = signed.signed(recipient_key, dict(signed.claims("read", req), project=project))
    owner_key_bytes = owner_key.read_bytes()
    recipient_key_bytes = recipient_key.read_bytes()
    owner_key.unlink()
    recipient_key.unlink()
    keys.rmdir()

    (home / "request.json").write_text(canonical(req), encoding="utf-8")
    (home / "admit.wire").write_bytes(admit_wire)
    (home / "read.wire").write_bytes(read_wire)

    controller, wake, _ = _make_controller(
        home, db, req, project=project, owner_pub=owner_pub,
        recipient_pub=recipient_pub, repo=repo, allow_source=True,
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
        with tempfile.TemporaryDirectory(prefix="p03-withdraw-key-") as kd:
            kp = Path(kd) / "owner.pem"
            kp.write_bytes(owner_key_bytes)
            kp.chmod(0o600)
            return signed_withdrawal(kp, claims, WITHDRAW_DOMAIN)

    def make_read_wire(*, issued_at: int, expires_at: int, recipient: str | None = None) -> bytes:
        claims = dict(signed.claims("read", req), project=project, issued_at=issued_at, expires_at=expires_at)
        if recipient is not None:
            claims["principal"] = recipient
        with tempfile.TemporaryDirectory(prefix="p03-read-key-") as kd:
            kp = Path(kd) / "recipient.pem"
            kp.write_bytes(recipient_key_bytes)
            kp.chmod(0o600)
            return signed.signed(kp, claims)

    return {
        "project": project,
        "home": home,
        "repo": repo,
        "checkpoint": checkpoint,
        "request": req,
        "owner_pub": owner_pub,
        "recipient_pub": recipient_pub,
        "admit_wire": admit_wire,
        "read_wire": read_wire,
        "controller": controller,
        "wake": wake,
        "make_withdraw_wire": make_withdraw_wire,
        "make_read_wire": make_read_wire,
    }


def _serve_once(nr_mod, controller, view_store, fence_store, grant_box, *,
                checkpoint: Path, recipient: str, advice_enabled: bool = True,
                decision_rule=None, wall_time=time.time, ticks=time.monotonic,
                max_receipt_age: float = 300.0, max_prepared_age: float = 30.0,
                after_prepare=None):
    @contextmanager
    def locked_authority():
        yield grant_box["grant"]

    def advice_reader(ctrl, view, fence, *, signed_read, current_readback, may_release):
        return advice_for_current(
            ctrl, view, fence,
            signed_read=signed_read,
            current_readback=current_readback,
            checkpoint_dir=checkpoint,
            may_release=may_release,
        )

    release = nr_mod["NativeRelease"](
        controller, view_store, fence_store,
        locked_authority=locked_authority,
        max_receipt_age=max_receipt_age,
        max_prepared_age=max_prepared_age,
        wall_time=wall_time,
        ticks=ticks,
        advice_for_current=advice_reader if advice_enabled else None,
        decision_rule=decision_rule if advice_enabled else None,
    )
    prepared = release.prepare(recipient)
    if after_prepare is not None:
        after_prepare()
    out = {}

    def emit(status, headers, body):
        out["status"] = status
        out["headers"] = headers
        out["body"] = body
        return body

    body = release.handoff(recipient, prepared, emit)
    out["release"] = release
    out["prepared"] = prepared
    out["emit"] = emit
    return out, body


def _make_subprocess_script(role: str) -> str:
    if role == "A":
        return """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from dev.m01.document_ed25519 import make_verifier
from jarvis.authorized_document_reader import L06_MAX_FILE
from jarvis.authorized_documents import AuthorizedDocuments, DocumentSizePolicy
from jarvis.core import Store
from dev.m04.git_document_fixture import make_local_git_size_inspector
from tests import test_m03_authorized_documents as signed

db = Path(sys.argv[2])
fixtures = Path(sys.argv[3])
home = Path(sys.argv[4])
project = sys.argv[5]
repo = Path(sys.argv[6])
req = json.loads((home / "request.json").read_text(encoding="utf-8"))
admit_wire = (home / "admit.wire").read_bytes()
meta = db.stat()
ctrl = AuthorizedDocuments(
    project=project,
    request=req,
    audience=signed.AUDIENCE,
    db_path=db,
    db_identity=(meta.st_dev, meta.st_ino),
    service_uid=meta.st_uid,
    trusted_owner_verify=make_verifier(home / "owner.pub"),
    trusted_recipient_verify=make_verifier(home / "recipient.pub"),
    reader_factory=lambda *_: (_ for _ in ()).throw(AssertionError("A must not execute")),
    size_policy=DocumentSizePolicy(make_local_git_size_inspector(repo, req["repository"], req["commit"]),
                                   max_file_bytes=L06_MAX_FILE),
)
with Store(db, fixtures) as store:
    res = ctrl.admit(store, admit_wire)
assert res["status"] == "PENDING", res
print(json.dumps({"role": "A", "task_id": ctrl.task_id, "status": res["status"]}))
"""
    if role == "WORKER":
        return """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from dev.m01.document_ed25519 import make_verifier
from dev.m04.git_document_fixture import (
    make_local_git_adapter, make_local_git_exact_loader, make_local_git_size_inspector
)
from jarvis.authorized_advice_wake import AdviceWake, AdviceWakeSchedule, NONE, READY
from jarvis.authorized_document_reader import L06_MAX_FILE
from jarvis.authorized_documents import AuthorizedDocuments, DocumentSizePolicy
from jarvis.core import Store
from tests import test_m03_authorized_documents as signed

db = Path(sys.argv[2])
fixtures = Path(sys.argv[3])
home = Path(sys.argv[4])
project = sys.argv[5]
repo = Path(sys.argv[6])
req = json.loads((home / "request.json").read_text(encoding="utf-8"))
meta = db.stat()
wake = AdviceWake(
    checkpoint_dir=home / "private-companion",
    reader_factory=lambda bound, running: make_local_git_adapter(
        repo, req["repository"], req["commit"], running, max_file_bytes=L06_MAX_FILE),
    load_exact=lambda bound: make_local_git_exact_loader(repo, req["commit"], max_file_bytes=L06_MAX_FILE),
    maximum=L06_MAX_FILE,
    count_only_if_basis_missing=True,
)
ctrl = AuthorizedDocuments(
    project=project,
    request=req,
    audience=signed.AUDIENCE,
    db_path=db,
    db_identity=(meta.st_dev, meta.st_ino),
    service_uid=meta.st_uid,
    trusted_owner_verify=make_verifier(home / "owner.pub"),
    trusted_recipient_verify=make_verifier(home / "recipient.pub"),
    reader_factory=wake.reader_factory,
    size_policy=DocumentSizePolicy(make_local_git_size_inspector(repo, req["repository"], req["commit"]),
                                   max_file_bytes=L06_MAX_FILE),
)
sched = AdviceWakeSchedule(((ctrl, wake),))
with Store(db, fixtures) as store:
    first = sched.cycle(signed.supervisor(store))
    assert first["execution"]["status"] == "DONE_VERIFIED", first
    assert first["companion"] == READY, first
    second = sched.cycle(signed.supervisor(store))
    assert second["companion"] == NONE, second
    row = store.db.execute("SELECT status, attempts FROM tasks WHERE id=?", (ctrl.task_id,)).fetchone()
    leased = store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED' AND task_id=?", (ctrl.task_id,)).fetchone()[0]
    done = store.db.execute("SELECT COUNT(*) FROM events WHERE kind='DONE_VERIFIED' AND task_id=?", (ctrl.task_id,)).fetchone()[0]
    ev = json.loads(store.db.execute("SELECT evidence FROM receipts WHERE task_id=?", (ctrl.task_id,)).fetchone()[0])
print(json.dumps({
    "role": "WORKER",
    "task_id": ctrl.task_id,
    "status": row["status"],
    "attempts": row["attempts"],
    "leased_events": leased,
    "done_events": done,
    "receipt_sha256": ev["receipt_sha256"],
}))
"""
    if role == "B":
        return """
import json, re, runpy, sys
from contextlib import contextmanager
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from dev.m01.document_ed25519 import make_verifier
from dev.m02.l06_tool_judgment import VERIFY, direct_judgment
from jarvis.authorized_advice_readback import advice_for_current
from jarvis.authorized_document_reader import L06_MAX_FILE
from jarvis.authorized_documents import AuthorizedDocuments, DocumentSizePolicy
from jarvis.core import Store
from tests import test_m03_authorized_documents as signed

repo_root = Path(sys.argv[1])
db = Path(sys.argv[2])
fixtures = Path(sys.argv[3])
home = Path(sys.argv[4])
project = sys.argv[5]
expected_receipt = sys.argv[6]
req = json.loads((home / "request.json").read_text(encoding="utf-8"))
read_wire = (home / "read.wire").read_bytes()
meta = db.stat()

def forbidden(*_a, **_k):
    raise AssertionError("B must never reopen source repository")

ctrl = AuthorizedDocuments(
    project=project,
    request=req,
    audience=signed.AUDIENCE,
    db_path=db,
    db_identity=(meta.st_dev, meta.st_ino),
    service_uid=meta.st_uid,
    trusted_owner_verify=make_verifier(home / "owner.pub"),
    trusted_recipient_verify=make_verifier(home / "recipient.pub"),
    reader_factory=forbidden,
    size_policy=DocumentSizePolicy(forbidden, max_file_bytes=L06_MAX_FILE),
)
nr = runpy.run_path(str(repo_root / "dev" / "m05" / "lease-readback" / "native_release.py"))
grant = nr["Grant"](
    recipient=signed.RECIPIENT,
    task_id=ctrl.task_id,
    receipt_sha256=expected_receipt,
    revision=1,
    signed_read=read_wire,
)
@contextmanager
def locked_authority():
    yield grant

seen_rule = []
def m02_rule(view, current, *, intent):
    res = direct_judgment(view, current, intent=intent)
    assert res["decision_route"] == "VERIFIED_RULE_NO_MODEL", res
    assert res["public_action"] == VERIFY, res
    assert res["wire_calls"] == 0 and res["tool_calls"] == 0
    assert res["new_execution_authority"] is False
    seen_rule.append(res["public_action"])
    return res

def advice_reader(c, view, fence, *, signed_read, current_readback, may_release):
    return advice_for_current(
        c, view, fence,
        signed_read=signed_read,
        current_readback=current_readback,
        checkpoint_dir=home / "private-companion",
        may_release=may_release,
    )

with Store(db, fixtures) as view, Store(db, fixtures) as fence:
    # Server-side verification of original task identity, receipt, and exact citations (I5)
    with fence.tx():
        native_live = ctrl.read_result(view, read_wire)
        assert native_live["task_id"] == ctrl.task_id
        assert native_live["receipt_sha256"] == expected_receipt
        adv_live = advice_for_current(
            ctrl, view, fence,
            signed_read=read_wire,
            current_readback=native_live,
            checkpoint_dir=home / "private-companion",
            may_release=lambda: True,
        )
        assert adv_live.status == "BOUND_M04_ADVICE"
        git_row = next(r for r in adv_live.advice["outils"] if r["outil"] == "git.source")
        citations = [adv_live.resolve(s["source"], s["ligne"]) for s in git_row["test"]["sources"]]
        assert citations and all(
            c["repere"]["source"] in {"E01", "E02", "E03", "E04"}
            and c["repere"]["ligne"] >= 1
            and c["constat"] == "PASS"
            for c in citations
        ), citations

    release = nr["NativeRelease"](
        ctrl, view, fence,
        locked_authority=locked_authority,
        max_receipt_age=300.0,
        max_prepared_age=30.0,
        advice_for_current=advice_reader,
        decision_rule=m02_rule,
    )
    prepared = release.prepare(signed.RECIPIENT)
    out = {}
    def emit(status, headers, body):
        out["status"] = status
        out["headers"] = headers
        out["body"] = body
        return body
    html = release.handoff(signed.RECIPIENT, prepared, emit)

text = html.decode("utf-8")
counts = [int(x) for x in re.findall(r"<dd>([0-9]+)</dd>", text)]
assert out["status"] == 200
assert seen_rule == [VERIFY, VERIFY], seen_rule
assert counts == [7, 19, 3, 3, 3], counts
assert "Avis documentaire M04, confirmé par la règle M02 sans modèle" in text
assert "Vérifier l’usage de git.source" in text
assert "Justification autorisée de l’avis" in text
# PR #131 intentionally omits internal task/receipt/line coordinates from consumer HTML.
assert ctrl.task_id not in text
assert expected_receipt not in text
print(json.dumps({
    "role": "B",
    "status": out["status"],
    "counts": counts,
    "rule_checks": len(seen_rule),
    "m02_confirmed": True,
    "server_citations_verified": len(citations),
    "task_id": ctrl.task_id,
    "receipt_sha256": expected_receipt,
    "headers": dict(out["headers"]),
}))
"""
    raise ValueError(role)


def _run_py(code: str, *args: str) -> dict:
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, str(REPO_ROOT), *args],
        cwd=str(REPO_ROOT),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"subprocess failed rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


class P03LocalAToBJourneyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nr, cls.ptw_mod, cls.srs_mod = _load_release_modules()

    def test_p03_a_submit_close_autonomous_worker_once_b_readback_with_m02_rule(self):
        with tempfile.TemporaryDirectory(prefix="p03-a2b-proc-") as directory:
            root = Path(directory).resolve()
            db = root / "native.db"
            fixtures = root / "fixtures"
            fixtures.mkdir(mode=0o700)
            with Store(db, fixtures, create=True):
                pass
            scope = _prepare_scope(root, db, "p03-nominal", "nominal")

            # Process A submits unpublished signed request and exits completely
            out_a = _run_py(
                _make_subprocess_script("A"),
                str(db), str(fixtures), str(scope["home"]), scope["project"], str(scope["repo"]),
            )
            self.assertEqual(out_a["status"], "PENDING")
            self.assertEqual(out_a["task_id"], scope["controller"].task_id)

            # Detached autonomous worker executes exactly once and exits
            out_w = _run_py(
                _make_subprocess_script("WORKER"),
                str(db), str(fixtures), str(scope["home"]), scope["project"], str(scope["repo"]),
            )
            self.assertEqual(out_w["status"], "DONE_VERIFIED")
            self.assertEqual(out_w["attempts"], 1)
            self.assertEqual(out_w["leased_events"], 1)
            self.assertEqual(out_w["done_events"], 1)

            # Delete disposable source mirror before B reads anything
            shutil.rmtree(scope["repo"])
            self.assertFalse(scope["repo"].exists())

            db_before_b = db.read_bytes()

            # Process B reads back original result, receipt, citations, and M04+M02 advice
            out_b = _run_py(
                _make_subprocess_script("B"),
                str(db), str(fixtures), str(scope["home"]), scope["project"], out_w["receipt_sha256"],
            )
            self.assertEqual(out_b["status"], 200)
            self.assertEqual(out_b["counts"], [7, 19, 3, 3, 3])
            self.assertEqual(out_b["rule_checks"], 2)
            self.assertTrue(out_b["m02_confirmed"])
            self.assertGreaterEqual(out_b["server_citations_verified"], 1)
            self.assertEqual(out_b["headers"]["Cache-Control"], "private, no-store, max-age=0")
            self.assertEqual(out_b["headers"]["Referrer-Policy"], "no-referrer")
            self.assertEqual(out_b["headers"]["X-Content-Type-Options"], "nosniff")
            self.assertIn("frame-ancestors 'none'", out_b["headers"]["Content-Security-Policy"])

            # Zero recalculation and historical preservation
            self.assertEqual(db.read_bytes(), db_before_b)
            with Store(db, fixtures) as store:
                row = store.db.execute(
                    "SELECT status, attempts FROM tasks WHERE id=?",
                    (scope["controller"].task_id,),
                ).fetchone()
                self.assertEqual(row["status"], "DONE_VERIFIED")
                self.assertEqual(row["attempts"], 1)
                self.assertEqual(
                    store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0],
                    1,
                )

    def test_p03_rejects_substitution_between_equal_counter_requests(self):
        with tempfile.TemporaryDirectory(prefix="p03-equal-cnt-") as directory:
            root = Path(directory).resolve()
            db = root / "native.db"
            fixtures = root / "fixtures"
            fixtures.mkdir(mode=0o700)
            with Store(db, fixtures, create=True):
                pass
            alpha = _prepare_scope(root, db, "p03-alpha", "contradiction")
            beta = _prepare_scope(root, db, "p03-beta", "copy")
            sched = AdviceWakeSchedule(((alpha["controller"], alpha["wake"]), (beta["controller"], beta["wake"])))
            receipts = {}
            with Store(db, fixtures) as store:
                alpha["controller"].admit(store, alpha["admit_wire"])
                beta["controller"].admit(store, beta["admit_wire"])
                for _ in range(2):
                    res = sched.cycle(signed.supervisor(store))
                    self.assertEqual(res["execution"]["status"], "DONE_VERIFIED")
                    self.assertEqual(res["companion"], READY)
                    tid = res["execution"]["task_id"]
                    ev = json.loads(store.db.execute("SELECT evidence FROM receipts WHERE task_id=?", (tid,)).fetchone()[0])
                    receipts[tid] = ev["receipt_sha256"]

            shutil.rmtree(alpha["repo"])
            shutil.rmtree(beta["repo"])

            a_tid = alpha["controller"].task_id
            b_tid = beta["controller"].task_id
            a_grant = self.nr["Grant"](signed.RECIPIENT, a_tid, receipts[a_tid], 1, alpha["read_wire"])
            b_grant = self.nr["Grant"](signed.RECIPIENT, b_tid, receipts[b_tid], 1, beta["read_wire"])

            with Store(db, fixtures) as view, Store(db, fixtures) as fence:
                # Legitimate reads produce identical counts [7,19,3,3,3] but distinct advice
                _, a_html = _serve_once(
                    self.nr, alpha["controller"], view, fence, {"grant": a_grant},
                    checkpoint=alpha["checkpoint"], recipient=signed.RECIPIENT, decision_rule=direct_judgment,
                )
                _, b_html = _serve_once(
                    self.nr, beta["controller"], view, fence, {"grant": b_grant},
                    checkpoint=beta["checkpoint"], recipient=signed.RECIPIENT, decision_rule=direct_judgment,
                )
                self.assertEqual([int(n) for n in COUNTS_RE.findall(a_html.decode())], [7, 19, 3, 3, 3])
                self.assertEqual([int(n) for n in COUNTS_RE.findall(b_html.decode())], [7, 19, 3, 3, 3])
                self.assertIn(M02_CONFIRMED, a_html)
                self.assertIn("réconcilier d’abord les deux résultats contradictoires".encode(), a_html)
                self.assertIn(M02_CONFIRMED, b_html)
                self.assertIn("Vérifier l’usage de git.source".encode(), b_html)

                # Cross-checkpoint substitution: Beta's checkpoint served for Alpha degrades to advice unavailable
                _, a_swapped = _serve_once(
                    self.nr, alpha["controller"], view, fence, {"grant": a_grant},
                    checkpoint=beta["checkpoint"], recipient=signed.RECIPIENT, decision_rule=direct_judgment,
                )
                self.assertIn(ADVICE_UNAVAILABLE, a_swapped)
                self.assertNotIn(b"V\xc3\xa9rifier l\xe2\x80\x99usage", a_swapped)
                self.assertNotIn(M02_CONFIRMED, a_swapped)

                # Cross-receipt / cross-read-wire substitution is strictly UNAVAILABLE
                bad_receipt = self.nr["Grant"](signed.RECIPIENT, a_tid, receipts[b_tid], 1, alpha["read_wire"])
                _, res_bad_rcpt = _serve_once(
                    self.nr, alpha["controller"], view, fence, {"grant": bad_receipt},
                    checkpoint=alpha["checkpoint"], recipient=signed.RECIPIENT, decision_rule=direct_judgment,
                )
                self.assertEqual(res_bad_rcpt, self.nr["UNAVAILABLE"])

                bad_wire = self.nr["Grant"](signed.RECIPIENT, a_tid, receipts[a_tid], 1, beta["read_wire"])
                _, res_bad_wire = _serve_once(
                    self.nr, alpha["controller"], view, fence, {"grant": bad_wire},
                    checkpoint=alpha["checkpoint"], recipient=signed.RECIPIENT, decision_rule=direct_judgment,
                )
                self.assertEqual(res_bad_wire, self.nr["UNAVAILABLE"])

                # Unauthorized recipient gets strictly UNAVAILABLE
                _, res_wrong_recip = _serve_once(
                    self.nr, alpha["controller"], view, fence, {"grant": a_grant},
                    checkpoint=alpha["checkpoint"], recipient="other-recipient", decision_rule=direct_judgment,
                )
                self.assertEqual(res_wrong_recip, self.nr["UNAVAILABLE"])

    def test_p03_rejects_stale_calque_decoy_fact_and_conflicting_identity(self):
        # CALQUE V27/F4-style well-formed decoy: stale old-revision PASS + current-revision PLAN/LIVRAISON
        records = [
            {
                "id": "F4",
                "type": "TEST_ARCHIVE",
                "scope": "git.source",
                "revision": "rev-old-001",
                "execution": "exec-old",
                "observation_pin": "pin-old",
                "observation": "PASS",
            },
            {
                "id": "F1",
                "type": "PLAN",
                "scope": "git.source",
                "revision": "rev-current-002",
            },
            {
                "id": "F2",
                "type": "LIVRAISON",
                "scope": "git.source",
                "revision": "rev-current-002",
            },
            {
                "id": "F3",
                "type": "TEST_ARCHIVE",
                "scope": "other.tool",
                "revision": "rev-current-002",
                "execution": "exec-other",
                "observation_pin": "pin-other",
                "observation": "PASS",
            },
        ]
        decision = ceg.resolve(records, scope="git.source", revision="rev-current-002")
        self.assertEqual(decision.recommendation, "ABSTENTION")
        self.assertEqual(decision.reason, "NO_SUFFICIENT_IN_SCOPE_PASS")
        self.assertEqual(decision.references, ())

        # A well-formed model proposal citing stale F4 must be blocked
        proposal = json.dumps({
            "cases": {
                "case-calque": {
                    "recommendation": "VERIFIER_USAGE",
                    "references": ["F4"],
                    "usage": "NON_ETABLI",
                }
            }
        })
        verdict = ceg.review(
            proposal,
            [{"id": "case-calque", "scope": "git.source", "revision": "rev-current-002", "records": records}],
        )
        self.assertEqual(verdict["status"], "MODEL_PROPOSAL_BLOCKED")
        self.assertIsNone(verdict["validated_suggestion"])
        self.assertFalse(verdict["authority_granted"])
        self.assertIn("RECOMMENDATION_CONTRADICTS_FACTS", verdict["cases"]["case-calque"]["errors"])
        self.assertIn("REFERENCES_MISMATCH", verdict["cases"]["case-calque"]["errors"])

        # Same observation identity with PASS and FAIL -> ABSTENTION in closed_evidence_gate
        conflict_records = [
            {
                "id": "T1",
                "type": "TEST_ARCHIVE",
                "scope": "git.source",
                "revision": "rev-current-002",
                "execution": "exec-same",
                "observation_pin": "pin-1",
                "observation": "PASS",
            },
            {
                "id": "T2",
                "type": "TEST_ARCHIVE",
                "scope": "git.source",
                "revision": "rev-current-002",
                "execution": "exec-same",
                "observation_pin": "pin-2",
                "observation": "FAIL",
            },
        ]
        conflict = ceg.resolve(conflict_records, scope="git.source", revision="rev-current-002")
        self.assertEqual(conflict.recommendation, "ABSTENTION")
        self.assertEqual(conflict.reason, "CONFLICT_WITHIN_SAME_OBSERVATION_IDENTITY")

        # PR #138 fix in dev/m02/l06_tool_judgment.py: IDENTITE_CONTRADICTOIRE -> RULE_NOT_DETERMINATE
        tools = ("git.manifest", "git.source", "python.syntax", "task.verify", "project.status")
        rows = []
        for idx, tool in enumerate(tools, 1):
            state = "IDENTITE_CONTRADICTOIRE" if tool == "git.source" else "POSITIF_CONSIGNE"
            rows.append({
                "outil": tool,
                "exigence": {"etat": "SPECIFIE", "source": {"source": "E01", "ligne": idx}},
                "livraison": {"etat": "DECLARATION_DU_LOT"},
                "test": {
                    "etat": state,
                    "preuves_distinctes": 2 if tool == "git.source" else 1,
                    "sources": (
                        [{"source": "E03", "ligne": 1}, {"source": "E04", "ligne": 1}]
                        if tool == "git.source" else [{"source": "E03", "ligne": idx}]
                    ),
                },
                "usage": {"etat": "NON_ETABLI"},
                "actualite": "NON_VERIFIEE",
            })
        view_conflict = {
            "schema": "JARVIS-M04-BOUND-ADVICE-VIEW/1",
            "perimetre": "FIXTURE_SYNTHETIQUE_DEV",
            "outils": rows,
            "decision": "ABSTENTION_SUR_PREUVES_CONTRADICTOIRES",
            "prochaine_action": "none",
        }
        rule_out = direct_judgment(view_conflict, lambda: True, intent="L06_NEXT_STEP_FROM_VERIFIED_PROOFS")
        self.assertEqual(rule_out["decision_route"], "RULE_NOT_DETERMINATE")
        self.assertIsNone(rule_out["public_action"])
        self.assertEqual(rule_out["wire_calls"], 0)
        self.assertEqual(rule_out["tool_calls"], 0)
        self.assertFalse(rule_out["new_execution_authority"])

        # Sidecar attribution guard in NativeRelease: rule claiming wrong proof scope cannot gain M02 confirmation
        with tempfile.TemporaryDirectory(prefix="p03-calque-nr-") as directory:
            root = Path(directory).resolve()
            db = root / "native.db"
            fixtures = root / "fixtures"
            fixtures.mkdir(mode=0o700)
            with Store(db, fixtures, create=True):
                pass
            scope = _prepare_scope(root, db, "p03-scope-guard", "nominal")
            with Store(db, fixtures) as store:
                scope["controller"].admit(store, scope["admit_wire"])
                res = AdviceWakeSchedule(((scope["controller"], scope["wake"]),)).cycle(signed.supervisor(store))
                ev = json.loads(store.db.execute(
                    "SELECT evidence FROM receipts WHERE task_id=?", (scope["controller"].task_id,)
                ).fetchone()[0])
                rcpt = ev["receipt_sha256"]
            shutil.rmtree(scope["repo"])
            grant = self.nr["Grant"](signed.RECIPIENT, scope["controller"].task_id, rcpt, 1, scope["read_wire"])

            def forged_scope_rule(view, current, *, intent):
                r = direct_judgment(view, current, intent=intent)
                r["synthetic_reviewed_evidence"] = [{"source": "E04", "ligne": 999}]
                return r

            with Store(db, fixtures) as view, Store(db, fixtures) as fence:
                _, html_forged = _serve_once(
                    self.nr, scope["controller"], view, fence, {"grant": grant},
                    checkpoint=scope["checkpoint"], recipient=signed.RECIPIENT, decision_rule=forged_scope_rule,
                )
            self.assertNotIn(M02_CONFIRMED, html_forged)
            self.assertIn(M04_ONLY, html_forged)

    def test_p03_rejects_withdrawal_expiry_stop_and_revocation_preserving_history(self):
        with tempfile.TemporaryDirectory(prefix="p03-guards-") as directory:
            root = Path(directory).resolve()
            db = root / "native.db"
            fixtures = root / "fixtures"
            fixtures.mkdir(mode=0o700)
            with Store(db, fixtures, create=True):
                pass
            alpha = _prepare_scope(root, db, "p03-guard-a", "contradiction")
            beta = _prepare_scope(root, db, "p03-guard-b", "copy")
            sched = AdviceWakeSchedule(((alpha["controller"], alpha["wake"]), (beta["controller"], beta["wake"])))
            receipts = {}
            with Store(db, fixtures) as store:
                alpha["controller"].admit(store, alpha["admit_wire"])
                beta["controller"].admit(store, beta["admit_wire"])
                for _ in range(2):
                    out = sched.cycle(signed.supervisor(store))
                    tid = out["execution"]["task_id"]
                    ev = json.loads(store.db.execute("SELECT evidence FROM receipts WHERE task_id=?", (tid,)).fetchone()[0])
                    receipts[tid] = ev["receipt_sha256"]
                alpha_evidence_before = store.db.execute(
                    "SELECT evidence FROM receipts WHERE task_id=?", (alpha["controller"].task_id,)
                ).fetchone()[0]
                beta_evidence_before = store.db.execute(
                    "SELECT evidence FROM receipts WHERE task_id=?", (beta["controller"].task_id,)
                ).fetchone()[0]
            shutil.rmtree(alpha["repo"])
            shutil.rmtree(beta["repo"])

            a_grant = self.nr["Grant"](
                signed.RECIPIENT, alpha["controller"].task_id, receipts[alpha["controller"].task_id], 1, alpha["read_wire"]
            )
            b_grant = self.nr["Grant"](
                signed.RECIPIENT, beta["controller"].task_id, receipts[beta["controller"].task_id], 1, beta["read_wire"]
            )

            # 1. Expired receipt age -> UNAVAILABLE
            with Store(db, fixtures) as view, Store(db, fixtures) as fence:
                _, expired_rcpt = _serve_once(
                    self.nr, alpha["controller"], view, fence, {"grant": a_grant},
                    checkpoint=alpha["checkpoint"], recipient=signed.RECIPIENT,
                    decision_rule=direct_judgment,
                    wall_time=lambda: time.time() + 1000.0,
                    max_receipt_age=300.0,
                )
                self.assertEqual(expired_rcpt, self.nr["UNAVAILABLE"])

                # 2. Expired signed_read envelope -> UNAVAILABLE
                now = int(time.time())
                old_wire = alpha["make_read_wire"](issued_at=now - 200, expires_at=now - 10)
                old_grant = self.nr["Grant"](
                    signed.RECIPIENT, alpha["controller"].task_id, receipts[alpha["controller"].task_id], 1, old_wire
                )
                _, expired_wire = _serve_once(
                    self.nr, alpha["controller"], view, fence, {"grant": old_grant},
                    checkpoint=alpha["checkpoint"], recipient=signed.RECIPIENT, decision_rule=direct_judgment,
                )
                self.assertEqual(expired_wire, self.nr["UNAVAILABLE"])

                # 3. Expired Prepared window -> UNAVAILABLE
                clock = [100.0]
                def advance_ticks():
                    clock[0] += 60.0
                _, expired_prep = _serve_once(
                    self.nr, alpha["controller"], view, fence, {"grant": a_grant},
                    checkpoint=alpha["checkpoint"], recipient=signed.RECIPIENT,
                    decision_rule=direct_judgment,
                    ticks=lambda: clock[0],
                    max_prepared_age=5.0,
                    after_prepare=advance_ticks,
                )
                self.assertEqual(expired_prep, self.nr["UNAVAILABLE"])

                # 4. Authority revoked between prepare and handoff -> UNAVAILABLE + AlreadyHandedOff on replay
                grant_box = {"grant": a_grant}
                res_rev, body_rev = _serve_once(
                    self.nr, alpha["controller"], view, fence, grant_box,
                    checkpoint=alpha["checkpoint"], recipient=signed.RECIPIENT,
                    decision_rule=direct_judgment,
                    after_prepare=lambda: grant_box.__setitem__("grant", None),
                )
                self.assertEqual(body_rev, self.nr["UNAVAILABLE"])
                with self.assertRaises(self.nr["AlreadyHandedOff"]):
                    res_rev["release"].handoff(signed.RECIPIENT, res_rev["prepared"], res_rev["emit"])

            # 5. Signed withdrawal of Alpha: advice unavailable on Alpha, Beta stays M04+M02 confirmed, history preserved
            with Store(db, fixtures) as store:
                w_wire = alpha["make_withdraw_wire"](store)
                self.assertEqual(alpha["controller"].withdraw(store, w_wire)["status"], "RETIRED_HISTORY_PRESERVED")
            with Store(db, fixtures) as view, Store(db, fixtures) as fence:
                _, a_withdrawn = _serve_once(
                    self.nr, alpha["controller"], view, fence, {"grant": a_grant},
                    checkpoint=alpha["checkpoint"], recipient=signed.RECIPIENT, decision_rule=direct_judgment,
                )
                self.assertIn(ADVICE_UNAVAILABLE, a_withdrawn)
                self.assertNotIn(M02_CONFIRMED, a_withdrawn)
                _, b_still_ok = _serve_once(
                    self.nr, beta["controller"], view, fence, {"grant": b_grant},
                    checkpoint=beta["checkpoint"], recipient=signed.RECIPIENT, decision_rule=direct_judgment,
                )
                self.assertIn(M02_CONFIRMED, b_still_ok)

            # 6. STOP before prepare, STOP between prepare and handoff, and post-STOP/RESUME stale advice neutralization
            with Store(db, fixtures) as brake:
                brake.stop(beta["project"], True)
            with Store(db, fixtures) as view, Store(db, fixtures) as fence:
                _, b_stopped = _serve_once(
                    self.nr, beta["controller"], view, fence, {"grant": b_grant},
                    checkpoint=beta["checkpoint"], recipient=signed.RECIPIENT, decision_rule=direct_judgment,
                )
                self.assertEqual(b_stopped, self.nr["UNAVAILABLE"])
            with Store(db, fixtures) as brake:
                brake.stop(beta["project"], False)
            with Store(db, fixtures) as view, Store(db, fixtures) as fence:
                def stop_midflight():
                    with Store(db, fixtures) as b2:
                        b2.stop(beta["project"], True)
                _, b_mid = _serve_once(
                    self.nr, beta["controller"], view, fence, {"grant": b_grant},
                    checkpoint=beta["checkpoint"], recipient=signed.RECIPIENT,
                    decision_rule=direct_judgment,
                    after_prepare=stop_midflight,
                )
                self.assertEqual(b_mid, self.nr["UNAVAILABLE"])
            with Store(db, fixtures) as brake:
                brake.stop(beta["project"], False)
                # Zero re-execution after RESUME
                idle = sched.cycle(signed.supervisor(brake))
                self.assertEqual(idle["companion"], NONE)
                # Historical receipts preserved byte-for-byte
                self.assertEqual(
                    brake.db.execute("SELECT evidence FROM receipts WHERE task_id=?", (alpha["controller"].task_id,)).fetchone()[0],
                    alpha_evidence_before,
                )
                self.assertEqual(
                    brake.db.execute("SELECT evidence FROM receipts WHERE task_id=?", (beta["controller"].task_id,)).fetchone()[0],
                    beta_evidence_before,
                )
                for sc in (alpha, beta):
                    row = brake.db.execute("SELECT status, attempts FROM tasks WHERE id=?", (sc["controller"].task_id,)).fetchone()
                    self.assertEqual((row["status"], row["attempts"]), ("DONE_VERIFIED", 1))
                self.assertEqual(brake.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0], 2)

            # After STOP -> RESUME, old pre-STOP advice stays unavailable (completion <= epoch)
            with Store(db, fixtures) as view, Store(db, fixtures) as fence:
                _, b_post_resume = _serve_once(
                    self.nr, beta["controller"], view, fence, {"grant": b_grant},
                    checkpoint=beta["checkpoint"], recipient=signed.RECIPIENT, decision_rule=direct_judgment,
                )
                self.assertIn(ADVICE_UNAVAILABLE, b_post_resume)
                self.assertNotIn(M02_CONFIRMED, b_post_resume)

    def test_p03_single_result_surface_and_private_trial_window_local_asgi(self):
        with tempfile.TemporaryDirectory(prefix="p03-asgi-") as directory:
            root = Path(directory).resolve()
            db = root / "native.db"
            fixtures = root / "fixtures"
            fixtures.mkdir(mode=0o700)
            with Store(db, fixtures, create=True):
                pass
            scope = _prepare_scope(root, db, "p03-asgi", "nominal")
            with Store(db, fixtures) as store:
                scope["controller"].admit(store, scope["admit_wire"])
                res = AdviceWakeSchedule(((scope["controller"], scope["wake"]),)).cycle(signed.supervisor(store))
                ev = json.loads(store.db.execute(
                    "SELECT evidence FROM receipts WHERE task_id=?", (scope["controller"].task_id,)
                ).fetchone()[0])
                rcpt = ev["receipt_sha256"]
                rcpt_created = store.db.execute(
                    "SELECT created FROM receipts WHERE task_id=?", (scope["controller"].task_id,)
                ).fetchone()[0]
            shutil.rmtree(scope["repo"])

            now = time.time()
            tick_now = time.monotonic()
            read_exp = json.loads(scope["read_wire"])["claims"]["expires_at"]
            grant = self.nr["Grant"](signed.RECIPIENT, scope["controller"].task_id, rcpt, 1, scope["read_wire"])
            window = self.ptw_mod.PrivateTrialWindow(
                seconds=60,
                receipt_created=rcpt_created,
                receipt_max_age=300.0,
                verified_read_expires=read_exp,
                authorization_started_utc=now,
                authorization_started_ticks=tick_now,
                authorization_boot="boot-dev-1",
                current_boot="boot-dev-1",
                authorized_browser_subject="owner-browser",
                authorized_recipient=signed.RECIPIENT,
                authorized_task_id=scope["controller"].task_id,
                authorized_receipt_sha256=rcpt,
            )
            self.assertTrue(window.permits_result(signed.RECIPIENT, scope["controller"].task_id, rcpt))
            self.assertFalse(window.permits_result("other", scope["controller"].task_id, rcpt))

            async def inner_app(asgi_scope, receive, send):
                with Store(db, fixtures) as view, Store(db, fixtures) as fence:
                    res_out, html = _serve_once(
                        self.nr, scope["controller"], view, fence, {"grant": grant},
                        checkpoint=scope["checkpoint"], recipient=signed.RECIPIENT, decision_rule=direct_judgment,
                    )
                hdrs = [(k.lower().encode("ascii"), v.encode("ascii")) for k, v in res_out["headers"]]
                await send({"type": "http.response.start", "status": res_out["status"], "headers": hdrs})
                await send({"type": "http.response.body", "body": html})

            surface = self.srs_mod.SingleResultSurface(inner_app, window)

            async def call(path: str, method: str = "GET", query: bytes = b""):
                msgs = []
                asgi_scope = {
                    "type": "http",
                    "method": method,
                    "path": path,
                    "raw_path": path.encode("ascii"),
                    "query_string": query,
                    "root_path": "",
                }
                async def recv():
                    return {"type": "http.request", "body": b"", "more_body": False}
                async def send(msg):
                    msgs.append(msg)
                await surface(asgi_scope, recv, send)
                return msgs

            # Valid GET /jarvis-lecture-test -> 200 with verified result + M04/M02 + safe headers
            ok_msgs = asyncio.run(call(self.srs_mod.LANDING))
            self.assertEqual(ok_msgs[0]["status"], 200)
            hdr_map = {k.lower(): v for k, v in ok_msgs[0]["headers"]}
            self.assertEqual(hdr_map[b"cache-control"], b"private, no-store, max-age=0")
            self.assertEqual(hdr_map[b"referrer-policy"], b"no-referrer")
            self.assertEqual(hdr_map[b"x-content-type-options"], b"nosniff")
            self.assertIn(b"frame-ancestors 'none'", hdr_map[b"content-security-policy"])
            self.assertIn(M02_CONFIRMED, ok_msgs[1]["body"])

            # Wrong path, wrong method, query injection -> 404 with empty body
            for bad_path, bad_method, bad_query in [
                ("/other", "GET", b""),
                (self.srs_mod.LANDING, "POST", b""),
                (self.srs_mod.LANDING, "GET", b"id=other"),
                ("/login", "GET", b"next=/evil"),
            ]:
                bad_msgs = asyncio.run(call(bad_path, bad_method, bad_query))
                self.assertEqual(bad_msgs[0]["status"], 404)
                self.assertEqual(bad_msgs[1]["body"], b"")

            # Closed window -> 404 with empty body
            window.close()
            closed_msgs = asyncio.run(call(self.srs_mod.LANDING))
            self.assertEqual(closed_msgs[0]["status"], 404)
            self.assertEqual(closed_msgs[1]["body"], b"")


if __name__ == "__main__":
    unittest.main()
