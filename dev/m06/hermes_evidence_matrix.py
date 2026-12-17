"""Classify two redacted Hermes receipts without combining separate runs.

No runner, model, tools, network or deployment. A content pin identifies bytes,
not a real operator, approval, freshness, or authenticity of the underlying log.
"""
from __future__ import annotations

import argparse
import os
import re
import stat
import sys
import math

from jarvis.core import Refusal, canonical, digest
from jarvis.model import strict_json

HEX40 = re.compile(r"[a-f0-9]{40}")
HEX64 = re.compile(r"[a-f0-9]{64}")
MAX_RECEIPT_BYTES = 64 * 1024


def need(test, reason):
    if not test:
        raise Refusal(reason)


def is_hash(value, short=False):
    return type(value) is str and (HEX40 if short else HEX64).fullmatch(value) is not None


def section(doc, key):
    value = doc.get(key)
    need(type(value) is dict, "RECEIPT_SECTION_MISSING")
    return value


def pinned(raw, digest_expected):
    need(type(raw) is bytes and 0 < len(raw) <= MAX_RECEIPT_BYTES
         and is_hash(digest_expected) and digest(raw) == digest_expected, "SOURCE_PIN_MISMATCH")
    receipt = strict_json(raw.decode("utf-8"))
    need(type(receipt) is dict, "RECEIPT_FORMAT")
    return receipt


def assess(text_wire, text_pin, mock_wire, mock_pin):
    """Recognize the two supported receipt scopes; never evidence for a new run."""
    text, mock = pinned(text_wire,text_pin), pinned(mock_wire,mock_pin)
    need(text.get("scope") == "Observed isolated Oracle ARM64 non-admin text canary, not historical tool-loop parity",
         "TEXT_RECEIPT_SCOPE_OR_COUNTS")
    observation, server, runner = [section(text,k) for k in ("result","server","supervisor")]
    runtime = observation.get("hermes_commit")
    elapsed = runner.get("wall_seconds")
    total = server.get("total_ms")
    need(observation.get("text_canary") == "PASS"
         and observation.get("final_equals_wire") is True
         and observation.get("socket_peer_matches_process") is True
         and observation.get("pinned_model_mapped_by_process") is True
         and is_hash(runtime,short=True)
         and all(is_hash(observation.get(k)) for k in ("runtime_sha256","model_sha256",
                                                       "request_sha256","response_sha256"))
         and all(type(o.get(k)) is int and o[k] == target for o,k,target in
                 ((observation,"wire_calls",1),(observation,"tool_calls",0),
                  (server,"completed_tasks",1),(runner,"exit_code",0),
                  (runner,"remaining_fixture_processes",0)))
         and type(server.get("generated_tokens")) is int and server["generated_tokens"] > 0
         and type(elapsed) in (float,int) and math.isfinite(elapsed) and elapsed > 0
         and type(total) in (float,int) and math.isfinite(total) and 0 < total <= 1000*elapsed
         and runner.get("socket_removed") is True,
         "TEXT_RECEIPT_SCOPE_OR_COUNTS")

    cases = mock.get("observed")
    need(mock.get("scope") == "real pinned Hermes, simulated HTTP provider echoes only wire-received tool result, negative control refuses forged result"
         and mock.get("source_commit") == runtime
         and mock.get("model_executed") is False and mock.get("server_started") is False
         and mock.get("legacy_launcher_or_c2_used") is False
         and type(mock.get("exit_code")) is int and mock["exit_code"] == 0
         and is_hash(mock.get("harness_commit"),short=True)
         and type(cases) is list and len(cases) == 3,
         "MOCK_RECEIPT_SCOPE_OR_RUNTIME")
    results = []
    for case in cases[:2]:
        need(type(case) is dict and case.get("actual_pinned_hermes") is True
             and case.get("mock_provider") is True and case.get("model_executed") is False,
             "MOCK_CASE_SCOPE")
        r = section(case,"result")
        pairs = r.get("wire_sha256")
        need(r.get("scope") == "tool canary observations only"
             and type(r.get("wire_calls")) is int and r["wire_calls"] == 2
             and type(r.get("tool_calls")) is int and r["tool_calls"] == 1
             and type(r.get("mock_count")) is int and is_hash(r.get("fixture_sha256"))
             and type(pairs) is list and len(pairs) == 2 and
             all(type(p) is list and len(p) == 2 and all(is_hash(v) for v in p) for p in pairs)
             and r.get("final_equals_tool_result") is True and r.get("fixture_registry_removed") is True
             and r.get("mock_reply_derived_from_received_tool_message") is True,
             "MOCK_EVENT_COUNTS")
        results.append(r)
    negative = cases[2]
    need(type(negative) is dict and negative.get("actual_pinned_hermes") is True
         and negative.get("mock_provider") is True and negative.get("model_executed") is False
         and negative.get("prior_or_forged_result_rejected") is True
         and negative.get("fixture_registry_removed") is True and "result" not in negative,
         "MOCK_NEGATIVE_CONTROL_MISSING")
    a, b = results
    # In this pinned fixture, only the tool result changes after the first turn.
    need(sorted((a["mock_count"],b["mock_count"])) == [3,8]
         and a["fixture_sha256"] != b["fixture_sha256"]
         and a["wire_sha256"][0] == b["wire_sha256"][0]
         and all(x != y for x,y in zip(a["wire_sha256"][1],b["wire_sha256"][1])),
         "MOCK_COUNTERFACTUAL_NOT_DISTINCT")
    return dict(schema="JARVIS-M06-SEPARATE-HERMES-RECEIPTS/1", status="PINNED_SCOPES_CONSISTENT",
                text_receipt_sha256=text_pin, native_mock_receipt_sha256=mock_pin,
                shared_hermes_commit=runtime, text_model_exchange="REPORTED_PASS_WITHOUT_TOOL",
                native_tool_roundtrip="REPORTED_WITH_CAUSAL_MOCK_PROVIDER",
                negative_control="REPORTED_REJECTED_REASON_NOT_ATTESTED",
                tool_and_real_model_same_trial="NOT_ESTABLISHED",
                production="NOT_ESTABLISHED", permissions_granted=False,
                underlying_logs_rechecked=False)


def read(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        info = os.fstat(stream.fileno())
        need(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX_RECEIPT_BYTES,"RECEIPT_FILE")
        return stream.read(MAX_RECEIPT_BYTES+1)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__)
    for key in ("text","text-sha256","mock","mock-sha256"):
        a.add_argument("--"+key,required=True)
    arg = a.parse_args(argv)
    try:
        result = assess(read(arg.text),arg.text_sha256,read(arg.mock),arg.mock_sha256)
    except (Refusal, ValueError, UnicodeError, OSError, TypeError, RecursionError, OverflowError):
        print('{"status":"UNVERIFIED_RECEIPTS"}',file=sys.stderr)
        return 2
    print(canonical(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
