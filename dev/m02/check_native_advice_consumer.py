"""Test the advice release boundary; do not score, rerun or impersonate Qwen."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from native_advice_consumer import conditional_suggestion

CAPTURE = "c7d6edd4ddcb6084c9310ebb2aea5f7d6c2c58c39539e891a4f631b2edeef773"
FACTS = "459de0af0c37c1989b15f949486b3d924cbc81d5dd008e673ec57f6f742905b3"
REVEAL = "a1a1c05835b8045ffe4090054c0b83cf2e7ec29c6a4115a93e1e061876f06b3e"


def check(raw_facts, raw_capture, raw_reveal):
    assert [sha256(blob).hexdigest() for blob in (raw_facts, raw_capture, raw_reveal)] == [FACTS, CAPTURE, REVEAL]

    def call(capture, permission, *, wanted_capture_sha=None, facts=raw_facts):
        return conditional_suggestion(
            facts_bytes=facts, immutable_capture_bytes=capture,
            expected_facts_sha256=FACTS,
            expected_capture_sha256=wanted_capture_sha or sha256(capture).hexdigest(),
            may_release=permission,
        )

    blocked = call(raw_capture, lambda: True)
    assert blocked == {"status": "MODEL_PROPOSAL_BLOCKED", "advice": None, "authority_granted": False}
    assert call(raw_capture, lambda: {"allowed":True})["status"] == "NO_CURRENT_RELEASE"
    assert call(raw_capture, lambda: True, facts=raw_facts+b"\n")["status"] == "PIN_MISMATCH"
    assert call(raw_capture+b"\n", lambda: True, wanted_capture_sha=CAPTURE)["status"] == "PIN_MISMATCH"
    expected = json.loads(raw_reveal)["expected"]
    # Synthetic positive control, specifically NOT Qwen output or authentic native transport.
    # Preserve the input/digest semantics but build the entire stand-in object explicitly.
    synthetic = {"outcome": "ATTESTED_OUTPUT_NOT_SCORED",
                 "capture": {"schema": "JARVIS-M02-SABLE-NATIVE-CAPTURE/1", "status": "CAPTURED_NOT_SCORED",
                             "input_sha256": FACTS, "authority_granted": False,
                             "native_final": json.dumps({"cases": expected})}}
    control = json.dumps(synthetic).encode()
    assert call(control, lambda: True) == {
        "status": "NON_AUTHORIZING_SUGGESTION", "advice": expected, "authority_granted": False}
    cancelled = iter((True, False))
    assert call(control, lambda: next(cancelled))["status"] == "NO_CURRENT_RELEASE"
    synthetic["capture"]["input_sha256"] = "--other-input--"
    assert call(json.dumps(synthetic).encode(), lambda: True)["status"] == "NO_MATCHED_NATIVE_TERMINAL"

    def broken():
        raise RuntimeError("fixture-only controller failure")
    assert call(raw_capture, broken)["status"] == "NO_CURRENT_RELEASE"
    return {"frozen_raw_sable_blocked": blocked, "positive_control": "SYNTHETIC_NON_AUTHORIZING_ONLY",
            "checks": ["independent_permission", "case_pin", "terminal_pin", "contract_pass_non_authority",
                       "stop_between_read_and_delivery", "cross_input_terminal", "controller_failure"],
            "model_requests": 0, "oracle_execution": False, "delivery": False}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("facts", type=Path)
    cli.add_argument("capture", type=Path)
    cli.add_argument("reveal", type=Path)
    args = cli.parse_args()
    print(json.dumps(check(*(path.read_bytes() for path in (args.facts, args.capture, args.reveal))),
                     indent=2, sort_keys=True))
