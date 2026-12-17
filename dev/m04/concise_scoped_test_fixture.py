"""M04: display only necessary claims while leaving the signed evidence intact."""
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch

from dev.m04.authorized_decision_facts_fixture import COUNT_KEYS, ROOT, fixture, need
from dev.m04.bound_tool_advice import CHALLENGE
from dev.m04.concise_scoped_test_advice import for_concise_named_tool
from dev.m04.scoped_documentary_advice import AdmittedToolQuestion, for_admitted_tool
from dev.m04.textual_evidence_cards import HEADINGS
from dev.m04.textual_evidence_wake_fixture import _prepare, build
from jarvis.authorized_advice_readback import BOUND, advice_for_current
from jarvis.core import Store, canonical


TOOL = "git.source"


def build_partial(root, *, mode):
    need(mode in {"retitled_excerpt", "retitled_excerpt_with_new_scope"})

    def replace_annex(directory, raw):
        lines = [HEADINGS["TEST"], "Run: excerpt_label", "tests/test_l06_doc.py::test_git_source PASSED"]
        if mode == "retitled_excerpt_with_new_scope":
            lines.append("tests/test_l06_doc.py::test_python_syntax FAILED")
        # Neither format nor metadata establishes the origin or independence
        # of this excerpt. Keep the same request shape and lengths.
        lines.extend(("", "L06 : extrait de recette sans preuve d’usage.", ""))
        body = "\n".join(lines).encode()
        width = len(raw[CHALLENGE])
        need(len(body) < width)
        raw[CHALLENGE] = body + b" " * (width - len(body))
        return _prepare(directory, raw)

    with patch("dev.m04.textual_evidence_wake_fixture._prepare", replace_annex):
        return build(root, mode="nominal")


def inspect(demo, wire):
    baseline = demo.snapshot()
    before_bytes = demo.db.read_bytes()
    with Store(demo.db, demo.stock) as view, Store(demo.db, demo.stock) as fence:
        need(len(view.status()["receipts"]) == 1)
        need(view.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0] == 1)
        with fence.tx():
            native = demo.controller.read_result(view, wire)
            companion = advice_for_current(demo.controller, view, fence, signed_read=wire,
                            current_readback=native, checkpoint_dir=demo.path, may_release=lambda: True)
            need(companion.status == BOUND)
            chosen = AdmittedToolQuestion(TOOL, native["task_id"], native["receipt_sha256"])
            full = for_admitted_tool(companion, native, question=chosen, may_release=lambda: True)
            brief = for_concise_named_tool(companion, native, question=chosen, may_release=lambda: True)
            need(full is not None and brief is not None)
            need({k: v for k, v in full.items() if k != "justifications"} ==
                 {k: v for k, v in brief.items() if k != "justifications"})
            need(full["usage_observe"] == brief["usage_observe"] == "NON_ETABLI")
            for claim in brief["justifications"]:
                need(claim in full["justifications"])
                ref = claim["ref"]
                observed = companion.resolve(ref["source"], ref["ligne"])
                need((observed["outil"], observed["etape"], observed["constat"]) ==
                     (TOOL, claim["stage"], claim["constat"]))
            steps = iter((True, True, True, True, False))
            need(for_concise_named_tool(companion, native, question=chosen,
                      may_release=lambda: next(steps)) is None and next(steps, None) is None)
        need(for_concise_named_tool(companion, native, question=chosen, may_release=lambda: True) is None)
        counts = [native["result"][x] for x in COUNT_KEYS]
        need(counts == [7, 19, 3, 3, 3])
    need(demo.snapshot() == baseline and demo.db.read_bytes() == before_bytes)
    return {
        "counts": counts, "action": brief["action"], "state": brief["etat_du_test"],
        "original_archive_mentions": full["justifications"],
        "concise_claims": brief["justifications"], "usage": brief["usage_observe"],
    }, native["receipt_sha256"]


if __name__ == "__main__":
    example = runpy.run_path(str(ROOT / "dev/m05/lease-readback/test_authorized_advice_view.py"))["Example"]
    modes = ("nominal", "retitled_excerpt", "retitled_excerpt_with_new_scope",
             "separate_failure", "same_archive_disagrees")
    results, receipts = {}, set()
    with tempfile.TemporaryDirectory(prefix="m04-concise-archive-advice-") as p:
        root = Path(p)
        for mode in modes:
            if mode.startswith("retitled"):
                with patch("dev.m04.authorized_decision_facts_fixture.build", build_partial):
                    pair = fixture(root, mode, example)
            else:
                pair = fixture(root, mode, example)
            results[mode], receipt = inspect(*pair)
            receipts.add(receipt)
    need(len(receipts) == len(modes))
    for mode in modes[1:3]:
        one = results["nominal"]
        extra = results[mode]
        need(len(one["original_archive_mentions"]) == 1 and len(extra["original_archive_mentions"]) == 2
             and extra["action"] == one["action"]
             and extra["concise_claims"] == one["concise_claims"])
    need(results["separate_failure"]["action"] == "RECONCILIER_LES_RESULTATS_CONSIGNES")
    need(results["same_archive_disagrees"]["action"] == "VERIFIER_IDENTITE_DU_JOURNAL")
    for mode in modes[-2:]:
        need({x["constat"] for x in results[mode]["concise_claims"]} == {"PASS", "FAIL"})
    print(canonical(dict(scope="FIXTURE_SYNTHETIQUE_DEV", cases=results, no_independence_inferred=True,
                         scope_siblings_never_rendered=True, real_documents=False, model=False,
                         journal_kept_unchanged=True, current_right_rechecked=True,
                         signed_questions_or_iphone_changed=False)))
