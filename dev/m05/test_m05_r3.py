"""R3 field adapter exercised on the live, local and synthetic M03 fixture."""
from copy import deepcopy
import json
import sys
import unittest
from unittest.mock import patch

from jarvis.core import Refusal, digest
from jarvis.model import strict_json
import r3_document
from test_m05_comparison import subject, A, B, C, setUpModule


def view(f, args, path):
    return dict(packet=args["packet"], review=args["review"], bound=args["bound"],
                authorization=f.resolve("alpha", f.ident),
                selection=dict(project="alpha", task_id=f.ident, path=path, commit=f.env["commit"],
                               profiled_fence_sha256=args["expected_profiled_fence"]),
                expected_profiled_fence=args["expected_profiled_fence"],
                expected_attempt_id=args["expected_attempt_id"],
                expected_review_sha256=args["expected_review_sha256"])


def capture():
    """Only for the offline UI test; these pairs cannot be re-used as authority."""
    with subject() as (f, args):
        rows = []
        for path in (A, B, C):
            pair = r3_document.read_r3_document(**view(f, args, path))
            raw = args["packet"]["wires"][path]
            if pair != dict(document=strict_json(raw), document_sha256=digest(raw.encode("utf-8"))):
                raise AssertionError("document drift")
            rows.append(pair)
        task, = f.store.status()["tasks"]
        return dict(pairs=rows, project=task["project"], raw_task=[
            task["id"], task["status"], task["generation"], None, None],
            fixture_review=args["expected_review_sha256"])


class R3Fields(unittest.TestCase):
    def test_exact_selection_without_rereading_or_sending_the_bundle(self):
        result = capture()
        self.assertEqual(result["raw_task"][1], "LEASED")
        self.assertEqual([x["document"]["path"] for x in result["pairs"]], [A, B, C])
        self.assertEqual(len({x["document_sha256"] for x in result["pairs"]}), 3)
        self.assertTrue(all(set(x) == {"document", "document_sha256"} for x in result["pairs"]))

    def test_absence_returns_no_document_while_zero_has_a_real_wire(self):
        with subject({C: []}) as (f, args):
            self.assertIsNone(r3_document.read_r3_document(**view(f, args, C)))
        with subject({C: ["delta"]}) as (f, args):
            result = r3_document.read_r3_document(**view(f, args, C))
            self.assertEqual(result["document"]["searches"][0]["matching_lines"], 0)

    def test_wrong_attempt_replaced_review_or_out_of_scope_path(self):
        with subject() as (f, args):
            inputs = view(f, args, A)
            altered = deepcopy(args["packet"])
            altered["wires"][A] = altered["wires"][B]
            for change in (dict(selection=dict(inputs["selection"], path="unselected.txt")),
                           dict(expected_attempt_id="a"*64), dict(expected_review_sha256="b"*64),
                           dict(packet=altered)):
                with self.assertRaisesRegex(Refusal, "^R3_DOCUMENT_UNAVAILABLE$"):
                    r3_document.read_r3_document(**dict(inputs, **change))

    def test_stop_after_document_decode_blocks_delivery(self):
        observed = []
        with self.assertRaisesRegex(Refusal, "^R3_DOCUMENT_UNAVAILABLE$"):
            with subject() as (f, args):
                def before_return(raw):
                    document = strict_json(raw)
                    f.store.stop("alpha")
                    task, = f.store.status()["tasks"]
                    observed.append((task["status"], task["reason"]))
                    return document
                with patch.object(r3_document, "strict_json", side_effect=before_return):
                    r3_document.read_r3_document(**view(f, args, A))
        self.assertEqual(observed, [("BLOCK", "STOP_EFFECT_OUTCOME_UNKNOWN")])


def fixture():
    setUpModule()
    return json.dumps(capture(), ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    if sys.argv[1:] == ["--fixture"]:
        sys.stdout.buffer.write(fixture().encode("utf-8"))
    else:
        unittest.main()
