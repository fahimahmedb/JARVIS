"""Developer-only synthetic integration with M03's manual handoff.

Run in an isolated checkout with jarvis/m03_manual_handoff.py from commit
2893a905c1d569f68f8941a83f33284e17e88aef. No real dossier or Git remote
is opened. The seven-piece synthetic archive builder is shared with the tests.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys

from jarvis.core import Refusal, canonical, digest
from jarvis.m03_manual_handoff import bind
from jarvis.m04_dossier import inspect_dossier
from jarvis.m06_literal_review import review


def run():
    from tests.test_m06_literal_archive import archived_fixture
    with TemporaryDirectory() as tmp:
        cap, _, body, raw = archived_fixture(Path(tmp))
        mode, pin = body["mode"], digest(raw)
        receipt = inspect_dossier(raw,expected_plan_sha256=pin,root=cap,mode=mode)
        payload = canonical(receipt).encode()
        # A caller holding this result separately can require it when creating the handoff.
        source_digest = receipt["result_sha256"]
        packet = bind(raw,pin,payload,expected_result_sha256=source_digest)
        checked = review(raw,pin,payload,root=cap,mode=mode)
        keys_match = (packet["plan_sha256"] == checked["plan_sha256"] == pin
                      and packet["result_sha256"] == checked["source_receipt_sha256"] == source_digest
                      and packet["commit"] == checked["commit"] == body["commit"]
                      and packet["mode"] == checked["mode"] == mode)
        refs = [r for f in packet["findings"] for r in f["references"]]
        ns = sum(len(r["lines_shown"]) for r in refs)
        if not (keys_match and len(refs)==checked["references"] and ns==checked["displayed_coordinates"]
                and not (checked["authority_granted"] or packet["authority_granted"])):
            raise ValueError("archive handoff identity/counts changed")
        # M03 does not read raw lines. A *plausible* but wrong coordinate can
        # still have a well-formed handoff, which M06 must not accept.
        f = receipt["comparison"]["findings"][0]["references"][0]
        if len(f["lines_shown"]) != 1:
            raise ValueError("synthetic scenario changed")
        f["lines_shown"][0] += 1
        del receipt["result_sha256"]
        receipt["result_sha256"] = digest(canonical(receipt).encode())
        changed = canonical(receipt).encode()
        other = bind(raw,pin,changed,expected_result_sha256=receipt["result_sha256"])
        if other["result_sha256"] == packet["result_sha256"]:
            raise ValueError("unexpected identical receipt")
        try:
            review(raw,pin,changed,root=cap,mode=mode)
        except Refusal:
            pass
        else:
            raise ValueError("wrong LF coordinate not detected")
        return dict(status="ARCHIVED_SYNTHETIC_HANDOFF_AND_LITERAL_REVIEW_MATCH",
                    bytes=checked["bytes"], sources=checked["paths"], terms=checked["queries"],
                    references=len(refs), coordinates=ns, plan_sha256=pin,
                    result_sha256=source_digest, handoff_sha256=packet["handoff_sha256"],
                    altered_coordinate="SHAPE_ACCEPTED_BUT_BYTES_DISAGREE",
                    semantic_claim="UNKNOWN", mission_qualified=False, authority_granted=False)


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))

