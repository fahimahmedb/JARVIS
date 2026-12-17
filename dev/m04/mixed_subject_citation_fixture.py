"""M04: ask about one tool when another tool has unresolved archive identity."""
from pathlib import Path
import re
import runpy
import tempfile
from unittest.mock import patch

from dev.m02.authorized_closed_advice import after_authorized_readback
from dev.m04.authorized_decision_facts import for_decision
from dev.m04.authorized_decision_facts_fixture import COUNT_KEYS, ROOT, fixture, need
from dev.m04.bound_tool_advice import LOG
from dev.m04.cross_tool_citation_acceptance import rendered
from dev.m04.textual_evidence_wake_fixture import _prepare, build
from jarvis.authorized_advice_readback import BOUND, advice_for_current
from jarvis.core import Store, canonical


SUBJECT = "git.source"
UNRELATED = "git.manifest"


def build_mixed(root, *, mode):
    need(mode == "source_conflict_manifest_identity")

    def add_unrelated_row(work, raw):
        body = raw[LOG]
        old = b"tests/test_l06_doc.py::test_git_manifest PASSED\n"
        row = b"tests/test_l06_doc.py::test_git_manifest FAILED\n"
        need(body.count(old) == 1 and body[-len(row):] == b" " * len(row))
        # Both manifest outcomes carry the *same* archival Run identity.
        # Add a new line in that block, preserving complete blob byte lengths.
        raw[LOG] = body.replace(old, old + row, 1)[:-len(row)]
        return _prepare(work, raw)

    with patch("dev.m04.textual_evidence_wake_fixture._prepare", add_unrelated_row):
        return build(root, mode="separate_failure")


def inspect(demo, wire):
    snapshot = demo.snapshot()
    frame = demo.serve()
    shown = rendered(frame)
    with Store(demo.db, demo.stock) as view, Store(demo.db, demo.stock) as fence:
        need(len(view.status()["receipts"]) == 1)
        need(view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0] == 1)
        with fence.tx():
            native = demo.controller.read_result(view, wire)
            admitted = advice_for_current(demo.controller, view, fence,
                          signed_read=wire, current_readback=native,
                          checkpoint_dir=demo.path, may_release=lambda: True)
            need(admitted.status == BOUND)
            source, = for_decision(admitted, native, requested_tools=(SUBJECT,), may_release=lambda: True)["tools"]
            manifest, = for_decision(admitted, native, requested_tools=(UNRELATED,), may_release=lambda: True)["tools"]
            decision = after_authorized_readback(admitted, native, tool=SUBJECT, may_release=lambda: True)
            uncertain = after_authorized_readback(admitted, native, tool=UNRELATED, may_release=lambda: True)
            need(decision["status"] == "NON_AUTHORIZING_ADVICE" and not decision["authority_granted"])
            need(source["archived_tests"]["state"] == "RESULTATS_CONTRADICTOIRES"
                 and {x["constat"] for x in source["archived_tests"]["references"]} == {"PASS", "FAIL"})
            need(decision["advice"]["action"] == "RECONCILE_SOURCE_TEST"
                 and decision["advice"]["evidence"] ==
                     [x["ref"] for x in source["archived_tests"]["references"]])
    need(snapshot == demo.snapshot())
    counts = [native["result"][x] for x in COUNT_KEYS]
    need(counts == list(map(int, re.findall(rb"<dd>(\d+)</dd>", frame))) == [7, 19, 3, 3, 3])
    return {"tool_fact": source, "other_tool_test": manifest["archived_tests"]["state"],
            "other_tool_advice_status": uncertain["status"], "scoped_decision": decision["advice"],
            "m05_display_claims": list(shown), "m05_only_counts": b"avis indisponible" in frame,
            "counts": counts}, native["receipt_sha256"]


if __name__ == "__main__":
    example = runpy.run_path(str(ROOT / "dev/m05/lease-readback/test_authorized_advice_view.py"))["Example"]
    with tempfile.TemporaryDirectory(prefix="m04-mixed-subject-") as stage:
        base = Path(stage)
        normal, first = inspect(*fixture(base, "separate_failure", example))
        with patch("dev.m04.authorized_decision_facts_fixture.build", build_mixed):
            mixed, second = inspect(*fixture(base, "source_conflict_manifest_identity", example))
    need(first != second and normal["counts"] == mixed["counts"])
    need(normal["other_tool_test"] == "POSITIF_CONSIGNE"
         and mixed["other_tool_test"] == "IDENTITE_CONTRADICTOIRE"
         and mixed["other_tool_advice_status"] == "ABSTAIN_VERIFY_OBSERVATION_IDENTITY")
    # Retain compare-by-claim: adding the unrelated row moves the PASS line in
    # E03, so old coordinates are rightly not reused in the newer receipt.
    def claim_signature(report):
        return {(x["stage"], x["constat"]) for x in report["tool_fact"]["archived_tests"]["references"]}
    need(claim_signature(normal) == claim_signature(mixed) == {("TEST", "PASS"), ("TEST", "FAIL")})
    need(len(normal["m05_display_claims"]) == 2 and not normal["m05_only_counts"])
    need(mixed["m05_display_claims"] == [] and mixed["m05_only_counts"])
    print(canonical(dict(scope="DEV_SYNTHETIQUE_SEULEMENT", target=SUBJECT,
          observation="The exact M05 view hides a supported answer to the named question when another tool's identity is uncertain.",
          decision_M02_verified_separately=True, signed_receipts_distinct=True,
          native_one_lease_per_case=True, owner_corpus=False, iphone_candidate_changed=False,
          model=False, baseline=normal, mixed=mixed)))
