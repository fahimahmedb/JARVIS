"""DEV compatibility check. Needs a scratch tree created by verify.py, no real grant."""
from pathlib import Path
import json
import sys

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT),str(ROOT / "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts")]
from jarvis.core import Refusal
from jarvis.memory import document_page
from jarvis.hermes_document import document_result, _checked_projection
from tools.m06_l10_receipt_dev_test import fixture, PATH
from tools.m06_l10_native_find_dev import verify_find_receipt


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def denied(call, reason):
    try:
        call()
    except Refusal as exc:
        check(str(exc) == reason, str(exc))
    else:
        raise ValueError("unexpected acceptance " + reason)


def run(directory, text, label, quote, other):
    # Synthetic local Git, no GitHub reader, tool registry, process authority or model.
    directory.mkdir()
    _, memory, grant = fixture(directory, "a", text)
    doc = memory.read_document(grant, PATH)
    pages = [document_page(doc, i) for i in range(len(doc.segments))]

    def project(**kw):
        args = dict(path=PATH, commit=grant.commit, **kw)
        result = document_result(grant, args, memory.read_document, lambda: True)
        return json.loads(_checked_projection(grant, args, result))

    def verify(query, literal, result):
        return verify_find_receipt(grant, PATH, query, literal, pages, result,
                                   lambda g,p: g == grant and p == PATH and memory.head() == g.commit)

    hit = project(find=label)
    row = verify(label, quote, hit)
    check(row["claim_status"] == "UNKNOWN" and row["authority_granted"] is False
          and row["model_coverage"] == "EXCERPTS_ONLY" and row["quote_visible_in_verified_excerpt"] is True,
          "citation is not a verdict")
    if other is None:
        return row["context"]
    denied(lambda: verify(label, other, hit), "QUOTE_NOT_IN_RETURNED_EXCERPTS")
    hidden = project(find="A-9")
    denied(lambda: verify("A-9", quote, hidden), "QUOTE_NOT_IN_RETURNED_EXCERPTS")
    batch = project(find_many=["A-9",label])
    check(batch["searches"] == [hidden["search"], hit["search"]], "unexpected batch")
    # Existing single-query verifier must not be handed a multi-query payload.
    denied(lambda: verify(label, quote, batch), "FIND_RESULT_MISMATCH")
    return hidden["search"]


if __name__ == "__main__":
    data = json.loads((Path(__file__).resolve().parents[1]/"evidence/transfer-dev.json").read_text())
    mode = sys.argv[1]
    check(mode in ("original","candidate"), "mode")
    test = ROOT / ("projection-" + mode)
    test.mkdir()
    label = "décision définitive"
    positive,negative = label+" validée",label+" rejetée"
    a = run(test/"D07", data[-2]["document"], label, positive, negative)
    b = run(test/"D08", data[-1]["document"], label, negative, positive)
    check(a == b, "first excerpts differ")
    q = "release is approved"
    line = "NOT\u2028"+q
    value = run(test/"negation",line,q,q,None)
    check(value == (q if mode == "original" else line), "negation")
    print("M04",mode,"find=2/2 hidden_refused=2/2 opposite_refused=2/2",
          "batch_rejected_by_single_verifier=2/2 negation_preserved="+str(value == line))
