"""M04: read the same named advice after worker exit and producer expiry (DEV)."""
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from dev.m04.authorized_decision_facts_fixture import ROOT, fixture, need
from dev.m04.mixed_subject_citation_fixture import SUBJECT, build_mixed
from dev.m04.scoped_documentary_advice import AdmittedToolQuestion, for_admitted_tool
from dev.m04.signed_advice_restart_fixture import signed
from jarvis.authorized_advice_readback import BOUND, advice_for_current
from jarvis.core import Refusal, Store, canonical, digest
from jarvis.model import strict_json


ALT = "jarvis-document-dev:other"


def reopened(root, mode, start, request_pin, receipt_pin):
    state = strict_json((root / "state").read_bytes())
    need(not Path(state["checkout"]).exists() and not (root / "keys").exists()
         and not (root / "read-wire").exists())
    # This process is the reader; any attempt to reopen a source is a test
    # failure, even though its checkout was removed.
    def no_source(*_):
        raise AssertionError("document source unexpectedly reached during authenticated readback")

    audience = ALT if mode == "other_audience" else signed.AUDIENCE
    ctrl = signed.runtime(root, dict(state, scope_sizes=False), factory=no_source, audience=audience)
    wire = sys.stdin.buffer.read(4097)
    need(0 < len(wire) <= 4096)
    db, cache = root / "native.db", root / "fixtures"
    with patch.object(time, "time", return_value=float(start)), Store(db, cache) as view, Store(db, cache) as fence:
        with fence.tx():
            try:
                native = ctrl.read_result(view, wire)
            except Refusal as exc:
                expected = {
                    "other_audience": "DOCUMENT_APPROVAL_SCOPE_MISMATCH",
                    "recipient_expired": "DOCUMENT_APPROVAL_EXPIRED_OR_INVALID",
                }
                need(str(exc) == expected.get(mode))
                return {"native_readback": "REFUSED", "reason": str(exc), "view": None}
            need(mode in ("original_audience", "no_admitted_question"))
            need(native["receipt_sha256"] == receipt_pin)
            authorized = advice_for_current(ctrl, view, fence, signed_read=wire, current_readback=native,
                                checkpoint_dir=root, may_release=lambda: True,
                                textual_evidence_request_sha256=ctrl.request_sha256)
            need(authorized.status == BOUND)
            # Test's registered question was selected before wake, by exact
            # trusted request pin; not by a term, receipt substring or wire.
            question = (AdmittedToolQuestion(SUBJECT, native["task_id"], receipt_pin)
                        if request_pin == ctrl.request_sha256 else None)
            scoped = for_admitted_tool(authorized, native, question=question, may_release=lambda: True)
            if mode == "no_admitted_question":
                need(scoped is None)
            else:
                need(scoped is not None and scoped["outil"] == SUBJECT
                     and scoped["action"] == "RECONCILIER_LES_RESULTATS_CONSIGNES"
                     and scoped["usage_observe"] == "NON_ETABLI"
                     and {f["constat"] for f in scoped["justifications"]} == {"PASS", "FAIL"})
                safe = canonical(scoped)
                need(native["task_id"] not in safe and receipt_pin not in safe and request_pin not in safe)
            return {"native_readback": "SAME_VERIFIED_RECEIPT", "view": scoped}


def check(stage):
    example = runpy.run_path(str(ROOT / "dev/m05/lease-readback/test_authorized_advice_view.py"))["Example"]
    generated = {}
    real_sign = signed.signed

    def fixture_wires(private, claims):
        signature = real_sign(private, claims)
        if claims["action"] == "admit":
            generated["production_expires"] = claims["expires_at"]
            generated["configured_subject"] = claims["request"]["task_id"]
            generated["configured_request_pin"] = digest(canonical(claims["request"]).encode())
        else:
            at = generated["production_expires"] + 1
            fresh = {**claims, "issued_at": at, "expires_at": at + 120}
            generated["original_audience"] = real_sign(private, fresh)
            generated["other_audience"] = real_sign(private, {**fresh, "audience": ALT})
        return signature

    with patch("dev.m04.authorized_decision_facts_fixture.build", build_mixed), \
            patch.object(signed, "signed", fixture_wires):
        demo, _ = fixture(stage, "source_conflict_manifest_identity", example)
    need(demo.controller.task_id == generated["configured_subject"] and demo.original is not None)
    at = generated["production_expires"] + 1
    receipt = demo.original.receipt_sha256
    pin = generated["configured_request_pin"]
    need(pin == demo.controller.request_sha256)
    stored = {name: (demo.path / name).read_bytes() for name in ("native.db", "sealed-checkpoint", "controller-pins")}
    out = {}
    for mode, wire, clock, selection in (
        ("original_audience", generated["original_audience"], at, pin),
        ("other_audience", generated["other_audience"], at, pin),
        ("recipient_expired", generated["original_audience"], at + 120, pin),
        ("no_admitted_question", generated["original_audience"], at, "0" * 64),
    ):
        response = subprocess.run(
            [sys.executable, "-B", "-m", "dev.m04.scoped_documentary_restart", "reopened",
             str(demo.path), mode, str(clock), selection, receipt],
            input=wire, capture_output=True, timeout=16, check=True, start_new_session=True,
        )
        out[mode] = strict_json(response.stdout)
    with Store(demo.db, demo.stock) as view:
        need(len(view.status()["receipts"]) == 1
             and view.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0] == 1)
    need(all((demo.path / name).read_bytes() == raw for name, raw in stored.items()))
    return {
        "scope": "FIXTURE_SYNTHETIQUE_DEV", "outcomes": out,
        "child_process_per_read": True, "old_worker_already_exited": True,
        "producer_right_expired": True, "new_recipient_proof_required": True,
        "receipt_unchanged": True, "no_second_lease": True,
        "no_model_or_route": True, "source_removed_before_read": True, "real_documents": False,
        "iphone_trial_unchanged": True,
    }


if __name__ == "__main__":
    if len(sys.argv) == 7 and sys.argv[1] == "reopened":
        print(canonical(reopened(Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), sys.argv[5], sys.argv[6])))
    else:
        need(len(sys.argv) == 1)
        with tempfile.TemporaryDirectory(prefix="m04-named-advice-reopened-") as p:
            report = check(Path(p))
        need(not Path(p).exists())
        print(canonical(report))
