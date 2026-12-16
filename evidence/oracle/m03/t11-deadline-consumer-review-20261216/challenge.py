#!/usr/bin/env python3
"""Counterexample against the pinned M03 T11 comparator; no product/runtime access."""
import base64
import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
archive = (ROOT / "source-evidence.json.gz.b64").read_bytes()

def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()

assert git_blob(archive) == "c7c90dc8dec4714935b9e89415fb5898eabd59eb"
bundle = json.loads(gzip.decompress(base64.b64decode(archive)))
witness = bundle["witness.py"].encode()
assert git_blob(witness) == "a24728c419e7070f6c0207279f939b0cf73715b6"

# Import the exact pinned comparator without invoking its original 7-test suite.
ns = {"__name__": "m03_t11_deadline_challenge"}
exec(compile(witness, "pinned-t11-witness.py", "exec"), ns)
print("PYTHON", sys.version.split()[0], "WITNESS_BLOB", git_blob(witness), flush=True)

# Proven hard miss: the current comparator returns UNKNOWN_OR_INCOMPARABLE,
# not the M02 TI08 contract's FAIL_DEADLINE.
rows = ns["fixture"]()
rows["A"].update({
    "deadline_met": False,
    "deadline_kind": "HARD",
    "deadline_at": 100,
    "finished_at": 101,
    "clock_trusted": True,
    "finish_verified": True,
})
hard_miss = ns["compare"](rows)
assert hard_miss["unknown"].get("A") == "UNKNOWN_OR_INCOMPARABLE"
assert "A" not in hard_miss["invalid"]
print("HARD_DEADLINE_MISS expected=FAIL_DEADLINE actual=UNKNOWN_OR_INCOMPARABLE", flush=True)

# Untrusted clock and unverified finish are ignored when deadline_met is True.
rows = ns["fixture"]()
rows["A"].update({
    "deadline_met": True,
    "deadline_kind": "HARD",
    "deadline_at": 100,
    "finished_at": 101,
    "clock_trusted": False,
    "finish_verified": False,
})
untrusted = ns["compare"](rows)
assert "A" in untrusted["vectors"]
print("UNTRUSTED_CLOCK_UNVERIFIED_FINISH accepted=True", flush=True)

print("PASS_SCOPE_T11_DEADLINE_CONSUMER_COUNTEREXAMPLE", flush=True)
