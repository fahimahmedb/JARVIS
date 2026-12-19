"""Verify the opt-in M04 view through real signed synthetic wakes/readbacks."""
from dataclasses import asdict, replace
import argparse
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch

from dev.m04.authorized_decision_facts_fixture import COUNT_KEYS, ROOT, fixture, need
from dev.m04.bound_tool_advice import LOG
from dev.m04.mixed_subject_citation_fixture import SUBJECT, UNRELATED, build_mixed
from dev.m04.scoped_documentary_advice import AdmittedToolQuestion, for_admitted_tool
from dev.m04.textual_evidence_wake_fixture import _prepare, build
from jarvis.authorized_advice_readback import BOUND, COUNT_ONLY, advice_for_current
from jarvis.core import Refusal, Store, canonical


def build_only_failure(root, *, mode):
    need(mode == "source_archive_failure")

    def replace_one_status(work, raw):
        body = raw[LOG]
        old = b"tests/test_l06_doc.py::test_git_source PASSED\n"
        new = b"tests/test_l06_doc.py::test_git_source FAILED\n"
        need(body.count(old) == 1 and len(old) == len(new))
        raw[LOG] = body.replace(old, new)
        return _prepare(work, raw)

    with patch("dev.m04.textual_evidence_wake_fixture._prepare", replace_one_status):
        return build(root, mode="nominal")


def get_scope(read, tool):
    # This fixture has preregistered a question about a named tool. This mock
    # of admission is not in the signed read wire or the renderer in production.
    return AdmittedToolQuestion(tool, read["task_id"], read["receipt_sha256"])


def checked(companion, now, question, may_release, expected_action, expected_stage, expected_claims):
    calls = []

    def record(*ref):
        found = companion.resolve(*ref)
        calls.append(found["outil"])
        return found

    packet = for_admitted_tool(replace(companion, resolve=record), now,
                               question=question, may_release=may_release)
    need(packet is not None and packet["action"] == expected_action and packet["outil"] == question.tool
         and packet["usage_observe"] == "NON_ETABLI" and packet["disponibilite_actuelle"] == "NON_VERIFIEE")
    need(calls and set(calls) == {question.tool})
    rendered = canonical(packet)
    need(now["task_id"] not in rendered and now["receipt_sha256"] not in rendered
         and companion.version not in rendered and "execution" not in rendered
         and "journal_20261217" not in rendered and "nouvelle_verification" not in rendered)
    evidence = packet["justifications"]
    need({c["stage"] for c in evidence} == {expected_stage} and
         {c["constat"] for c in evidence} == expected_claims)
    return packet, len(calls)


def inspect(demo, wire, *, expected, foreign=None, with_manifest=False, lineage=False):
    original = demo.snapshot()
    before = demo.serve()
    allowed = [True]
    permit = lambda: allowed[0]
    with Store(demo.db, demo.stock) as view, Store(demo.db, demo.stock) as fence:
        need(len(view.status()["receipts"]) == 1)
        need(view.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0] == 1)
        with fence.tx():
            native = demo.controller.read_result(view, wire)
            read_args = dict(signed_read=wire, current_readback=native, checkpoint_dir=demo.path,
                             may_release=permit)
            if lineage and expected is not None:
                # The exact request hash is known to this fixture's trusted
                # controller. Gate only the optional, configured local path.
                unconfigured = advice_for_current(demo.controller, view, fence, **read_args)
                need(unconfigured.status == COUNT_ONLY
                     and for_admitted_tool(unconfigured, native, question=get_scope(native, SUBJECT),
                                           may_release=permit) is None)
                read_args["textual_evidence_request_sha256"] = demo.controller.request_sha256
            companion = advice_for_current(demo.controller, view, fence, **read_args)
            scope = get_scope(native, SUBJECT)
            read_args = dict(question=scope, may_release=permit)
            if expected is None:
                need(companion.status == COUNT_ONLY
                     and for_admitted_tool(companion, native, **read_args) is None)
                packet = checks = None
            else:
                need(companion.status == BOUND)
                packet, checks = checked(companion, native, scope, permit, *expected)
                need(for_admitted_tool(companion, native, question=asdict(scope), may_release=permit) is None)
                need(for_admitted_tool(companion, native, question=None, may_release=permit) is None)
                need(for_admitted_tool(companion, native,
                      question=replace(scope, tool="unadmitted"), may_release=permit) is None)
                fence_steps = iter((True, True, True, False))
                need(for_admitted_tool(companion, native, question=scope,
                                      may_release=lambda: next(fence_steps)) is None)
                need(next(fence_steps, None) is None)
                if foreign is not None:
                    old_scope, old_native, old_packet = foreign
                    need(old_native["result"] == native["result"] and old_scope.receipt_sha256 != scope.receipt_sha256)
                    need(for_admitted_tool(companion, native, question=old_scope, may_release=permit) is None)
                    need(for_admitted_tool(companion, old_native, question=old_scope, may_release=permit) is None)
                    # PASS migrated to a different line. The old cached packet
                    # cannot supply that citation, even with its same wording.
                    previous, = [c["ref"] for c in old_packet["justifications"] if c["constat"] == "PASS"]
                    current, = [c["ref"] for c in packet["justifications"] if c["constat"] == "PASS"]
                    need(previous != current and companion.resolve(previous["source"], previous["ligne"])["outil"] == UNRELATED)
                    stale_attempt = []

                    def uses_old_coordinates(src, line):
                        if {"source": src, "ligne": line} == current:
                            stale_attempt.append(True)
                            return companion.resolve(previous["source"], previous["ligne"])
                        return companion.resolve(src, line)

                    need(for_admitted_tool(replace(companion, resolve=uses_old_coordinates),
                                           native, **read_args) is None and stale_attempt == [True])
            detail = {}
            if with_manifest:
                alternate, visits = checked(companion, native, get_scope(native, UNRELATED), permit,
                    "VERIFIER_IDENTITE_DU_JOURNAL", "TEST", {"PASS", "FAIL"})
                need(alternate["etat_du_test"] == "IDENTITE_CONTRADICTOIRE"
                     and "Ne pas les compter comme des essais distincts" in alternate["avis"]
                     and b"avis indisponible" in before)
                others = {}
                for tool in ("python.syntax", "task.verify", "project.status"):
                    known, points = checked(companion, native, get_scope(native, tool), permit,
                        "VERIFIER_USAGE_SUR_UNE_DEMANDE_ADMISE", "TEST", {"PASS"})
                    others[tool] = dict(etat=known["etat_du_test"], usage=known["usage_observe"],
                                        selected_reference_checks=points)
                detail = dict(manifest=alternate, manifest_reference_checks=visits,
                              other_named_tools=others, global_counts_only=True)
            allowed[0] = False
            need(for_admitted_tool(companion, native, **read_args) is None)
            allowed[0] = True
        # A saved selector cannot serve another local transaction even while
        # the same caller says its current permission is still true.
        with fence.tx():
            need(for_admitted_tool(companion, native, **read_args) is None)
        need([native["result"][x] for x in COUNT_KEYS] == [7, 19, 3, 3, 3])
    need(demo.snapshot() == original and demo.serve() == before)
    return (
        dict(view=packet, selected_reference_checks=checks, old_global_frame_unchanged=True, **detail),
        (scope, native, packet),
    )


def stop_stays_neutral(demo, wire, receipt, *, lineage=False):
    with Store(demo.db, demo.stock) as control, Store(demo.db, demo.stock) as view, Store(demo.db, demo.stock) as fence:
        control.stop(demo.controller.project)
        try:
            demo.controller.read_result(view, wire)
        except Refusal:
            pass
        else:
            raise AssertionError("STOP exposed the native result")
        control.stop(demo.controller.project, value=False)
        with fence.tx():
            verified = demo.controller.read_result(view, wire)
            need(verified["receipt_sha256"] == receipt.receipt_sha256)
            options = {"textual_evidence_request_sha256": demo.controller.request_sha256} if lineage else {}
            old = advice_for_current(demo.controller, view, fence, signed_read=wire, current_readback=verified,
                                     checkpoint_dir=demo.path, may_release=lambda: True, **options)
            need(old.status == COUNT_ONLY and
                 for_admitted_tool(old, verified, question=receipt, may_release=lambda: True) is None)
        need(control.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0] == 1)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--m03-textual-lineage", action="store_true")
    lineage = cli.parse_args().m03_textual_lineage
    example = runpy.run_path(str(ROOT / "dev/m05/lease-readback/test_authorized_advice_view.py"))["Example"]
    conflict = ("RECONCILIER_LES_RESULTATS_CONSIGNES", "TEST", {"PASS", "FAIL"})
    with tempfile.TemporaryDirectory(prefix="m04-scope-regression-") as stage:
        root = Path(stage)
        normal, first = inspect(*fixture(root, "separate_failure", example), expected=conflict, lineage=lineage)
        with patch("dev.m04.authorized_decision_facts_fixture.build", build_mixed):
            mixed_demo, wire = fixture(root, "source_conflict_manifest_identity", example)
        mixed, mixed_scope = inspect(mixed_demo, wire, expected=conflict, foreign=first,
                                    with_manifest=True, lineage=lineage)
        baseline_facts = {(x["stage"], x["constat"]) for x in normal["view"]["justifications"]}
        mixed_facts = {(x["stage"], x["constat"]) for x in mixed["view"]["justifications"]}
        need(baseline_facts == mixed_facts and normal["view"]["justifications"] != mixed["view"]["justifications"])
        stop_stays_neutral(mixed_demo, wire, mixed_scope[0], lineage=lineage)
        report = {"conflict_alone": normal, "mixed": mixed}
        for mode, expected in {
            "nominal": ("VERIFIER_USAGE_SUR_UNE_DEMANDE_ADMISE", "TEST", {"PASS"}),
            "quoted_not_tested": ("RETROUVER_PREUVE_DE_TEST", "PLAN", {"SPECIFIE"}),
            "legacy_no_profile": None,
        }.items():
            report[mode], _ = inspect(*fixture(root, mode, example), expected=expected, lineage=lineage)
        with patch("dev.m04.authorized_decision_facts_fixture.build", build_only_failure):
            report["source_archive_failure"], _ = inspect(*fixture(root, "source_archive_failure", example),
                                              expected=("EXPLIQUER_ECHEC_CONSIGNE", "TEST", {"FAIL"}), lineage=lineage)
    print(canonical(dict(scope="DEV_SYNTHETIQUE_SEULEMENT", scenarios=report, native_wakes_per_case=1,
          no_cross_receipt_or_citation_reuse=True, browser_dict_is_not_a_question=True,
          refusal_on_revocation_and_expired_readback_fence=True, stop_resume_no_former_advice=True,
          source_removed_before_readback=True, m03_trusted_textual_lineage=lineage,
          production_wired=False, real_documents=False,
          iphone_fixture_changed=False, model=False)))
