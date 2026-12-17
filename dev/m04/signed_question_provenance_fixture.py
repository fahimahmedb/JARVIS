"""M04: real authorized citations that still cannot support this signed answer."""
import time
from unittest.mock import patch

from dev.m03 import scoped_signed_question as questions
from dev.m04.mixed_subject_citation_fixture import build_mixed
from jarvis.authorized_advice_readback import BOUND, advice_for_current
from jarvis.core import Store, canonical, digest
from tests.test_m03_scoped_signed_question import SignedQuestionTest, owner_question, textual


SOURCE = "git.source"
NEIGHBOR = "git.manifest"
EXPECTED = {"action": "RECONCILE_SOURCE_TEST", "tool": SOURCE, "usage": "NON_ETABLI",
            "evidence": [{"source": "E04", "ligne": 3}, {"source": "E03", "ligne": 5}]}
NEIGHBOR_TEST = {"source": "E03", "ligne": 4}
CURRENT_PLAN = {"source": "E01", "ligne": 5}


def use_mixed(root, *, mode):
    assert mode == "scoped"
    return build_mixed(root, mode="source_conflict_manifest_identity")


def check(fixture):
    with patch.object(textual, "marker_free", use_mixed):
        root, state, wire, pin, signers, db, before, controller, start = fixture.prepare_signed_question_fixture()
    clock = [float(start)]
    with patch.object(time, "time", side_effect=lambda: clock[0]), Store(db, root / "fixtures") as view, \
            Store(db, root / "fixtures") as fence:
        with fence.tx():
            native = controller.read_result(view, wire)
            claims = {"action": questions.QUESTION_ACTION, "owner": state["request"]["owner"],
                      "recipient": state["request"]["recipient"], "task_id": controller.task_id,
                      "audience": controller.audience, "project": controller.project,
                      "request_sha256": pin, "receipt_sha256": native["receipt_sha256"],
                      "signed_read_sha256": digest(wire), "tool": SOURCE,
                      "issued_at": start, "expires_at": start + 75}
            actual = owner_question(signers / "owner", claims, signers)
            neighbor = owner_question(signers / "owner", {**claims, "tool": NEIGHBOR}, signers)
            proof = dict(signed_read=wire, current_readback=native, signed_question=actual,
                         checkpoint_dir=root, may_release=lambda: True, textual_evidence_request_sha256=pin)
            scope = {**proof, "authority_revision": 1}
            basis = questions.capture_signed_question_basis(controller, view, fence, **scope)
            assert type(basis) is questions.SignedQuestionBasis
        assert not fence.db.in_transaction and not view.db.in_transaction
        clock[0] += 37  # relative test clock; not a runtime latency measurement
        with fence.tx():
            assert controller.read_result(view, wire) == native
            sibling = questions.view_for_signed_question(controller, view, fence, **{**proof, "signed_question": neighbor})
            assert sibling["outil"] == NEIGHBOR and sibling["etat_du_test"] == "IDENTITE_CONTRADICTOIRE"
            assert {"ref": NEIGHBOR_TEST, "stage": "TEST", "constat": "FAIL"} in sibling["justifications"]
            admitted = advice_for_current(controller, view, fence, signed_read=wire, current_readback=native,
                           checkpoint_dir=root, may_release=lambda: True, textual_evidence_request_sha256=pin)
            assert admitted.status == BOUND
            plan = admitted.resolve(CURRENT_PLAN["source"], CURRENT_PLAN["ligne"])
            assert (plan["outil"], plan["etape"], plan["constat"]) == (SOURCE, "PLAN", "SPECIFIE")
            source = questions.revalidate_signed_question_basis(basis, controller, view, fence, **scope)
            assert source["outil"] == SOURCE and source["usage_observe"] == "NON_ETABLI"
            assert {(x["ref"]["source"], x["ref"]["ligne"], x["constat"]) for x in source["justifications"]} == {
                ("E04", 3, "FAIL"), ("E03", 5, "PASS")}
            accepted = questions.check_deferred_scoped_proposal(basis, controller, view, fence,
                          proposal=canonical(EXPECTED), **scope)
            assert accepted["advice"] == EXPECTED and accepted["authority_granted"] is False
            variations = {
                "real_neighboring_test_of_other_tool": {**EXPECTED, "evidence": [EXPECTED["evidence"][0], NEIGHBOR_TEST]},
                "real_plan_of_correct_tool_instead_of_test": {**EXPECTED, "evidence": [EXPECTED["evidence"][0], CURRENT_PLAN]},
                "selectively_omit_admitted_counterevidence": {**EXPECTED, "evidence": [EXPECTED["evidence"][1]]},
            }
            for label, proposal in variations.items():
                outcome = questions.check_deferred_scoped_proposal(basis, controller, view, fence,
                              proposal=canonical(proposal), **scope)
                assert outcome is None, label
            assert controller.read_result(view, wire) == native
        assert len(view.status()["receipts"]) == 1
        assert view.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0] == 1
    assert db.read_bytes() == before
    return {
        "scope": "FIXTURE_SYNTHETIQUE_DEV", "accepted": accepted["advice"], "authorization_granted": False,
        "rejected_without_substitution": list(variations), "other_signed_reference_observed": NEIGHBOR_TEST,
        "same_tool_wrong_stage_reference_observed": CURRENT_PLAN,
        "seconds_outside_transaction_simulated": 37,
        "native_receipt_and_sqlite_unchanged": True, "single_original_lease": True,
        "source_removed_before_review": True, "model": False, "route": False, "iphone": False,
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run this regression with assertions enabled")
    test = SignedQuestionTest()
    test.setUp()
    try:
        receipt = check(test)
    finally:
        test.doCleanups()
    print(canonical(receipt))
