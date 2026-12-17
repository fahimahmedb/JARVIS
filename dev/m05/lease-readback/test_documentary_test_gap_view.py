"""Consume the exact separate M04 test-gap proofs via native M03 readback."""

from copy import deepcopy
from dataclasses import replace
from hashlib import sha1, sha256
import json
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
BASE = runpy.run_path(str(HERE / "test_authorized_advice_view.py"))
from native_release import UNAVAILABLE

M04 = "16d050e60a5938ae6935c4d61db82862c6dd73d7"
PINS = {
    "dev/m04/bound_tool_advice.py": "c78222a8b26795e5ac757bb1bb7359ba1ee90aed",
    "dev/m04/bound_tool_advice_fixture.py": "53f918e147bc4521b26a6c1c14f8e391352d869c",
    "dev/m04/bound_advice_checkpoint.py": "571339f13e7507cb276be9a53478caa85bc276d8",
}
CASES = (
    ("one_archived_failure", "Identifier la cause de l’échec archivé", "Un résultat négatif",
     ("TEST", "FAIL"), {"source": "E03", "ligne": 2}),
    ("one_archived_test_missing", "Retrouver une preuve de test", "Le plan spécifie git.source",
     ("PLAN", "SPECIFIE"), {"source": "E01", "ligne": 2}),
)


def actual(example):
    with example.lock() as grant, example.store_class(example.db, example.stock) as view, \
            example.store_class(example.db, example.stock) as fence:
        with fence.tx():
            live = example.controller.read_result(view, grant.signed_read)
            verified = BASE["advice_for_current"](example.controller, view, fence,
                signed_read=grant.signed_read, current_readback=live, checkpoint_dir=example.path,
                may_release=lambda: True)
            assert verified.status == "BOUND_M04_ADVICE"
            return verified.advice


def wrong_tool_api(*a, **k):
    """Substitute only the requested citation selector in this DEV test."""
    real = BASE["advice_for_current"](*a, **k)
    p = deepcopy(real.advice)
    row = next(r for r in p["outils"] if r["outil"] == "git.source")
    assert row["test"]["etat"] == "NON_ETABLI" and not row["test"]["sources"]
    prior = real.resolve("E03", 2)
    assert (prior["outil"], prior["etape"], prior["constat"]) == ("python.syntax", "TEST", "PASS")
    row["exigence"]["source"] = prior["repere"]
    return replace(real, advice=p)


def main():
    for path, want in PINS.items():
        data = (BASE["REPO"] / path).read_bytes()
        assert sha1(f"blob {len(data)}\0".encode()+data).hexdigest() == want, path
    results = {}
    with tempfile.TemporaryDirectory(prefix="m05-test-gap-") as new:
        for mode, headline, quote, (stage, value), cite in CASES:
            p = Path(new) / mode
            x = BASE["Example"](p, BASE["demo"](p, mode, "after"), mode)
            before = x.snapshot()
            assert len(before["tasks"]) == len(before["receipts"]) == 1
            authentic = actual(x)
            row = next(r for r in authentic["outils"] if r["outil"] == "git.source")
            assert (row["test"]["sources"] if stage == "TEST" else [row["exigence"]["source"]]) == [cite]
            page = x.serve()
            assert [int(n) for n in BASE["COUNTS"].findall(page)] == [7, 19, 3, 3, 3]
            assert headline.encode() in page and quote.encode() in page
            assert b'href="#avis-justification-1"' in page and b'id="avis-justification-1"' in page
            assert b"#avis-justification-2" not in page
            assert "Un résultat positif".encode() not in page
            assert "Vérifier l’usage de git.source".encode() not in page
            if stage == "PLAN":
                assert "Un résultat négatif".encode() not in page
                with patch.dict(BASE["Example"].serve.__globals__, advice_for_current=wrong_tool_api):
                    changed = x.serve()
                assert "avis indisponible".encode() in changed
                assert b"avis-justification-" not in changed
                assert [int(n) for n in BASE["COUNTS"].findall(changed)] == [7, 19, 3, 3, 3]
            for secret in (x.original.task_id, x.original.receipt_sha256, BASE["S"], "E01", "E03", "python.syntax"):
                assert secret.encode() not in page
            try:
                assert x.serve(after_prepare=lambda:setattr(x, "permit", None)) == UNAVAILABLE
            finally:
                x.permit = x.original
            assert before == x.snapshot()
            results[mode] = {"body_git_blob": sha1(f"blob {len(page)}\0".encode()+page).hexdigest(),
                             "body_sha256": sha256(page).hexdigest(), "counters": [7,19,3,3,3],
                             "reference_type": stage, "observed": value, "one_justification": True}
    print(json.dumps({"m04_commit":M04, "results":results, "local_frame_only":True,
                      "wrong_tool_plan_reference_withholds_advice":True,
                      "recipient_revocation_neutral":True, "sources_removed_before_read":True,
                      "sqlite_unchanged":True, "webkit":False,"iphone":False,"deployed":False},
                      sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
