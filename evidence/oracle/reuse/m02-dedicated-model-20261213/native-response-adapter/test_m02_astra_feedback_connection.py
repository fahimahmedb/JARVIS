"""Exercise the native response adapter with pinned Astra evaluator functions.
No model, runtime, native claim/STOP, network, or new production state.
By default read existing local Git objects; --pins-dir accepts exact excerpts
for a detached test container. Never fetch missing objects.
"""
from dataclasses import dataclass, replace
from hashlib import sha1, sha256
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
from m02_native_response import completion_text

PINS = (
    ("feedback.py", "82e64aafaf7aa9032e69e126cecb8c3743c8e442", None, 2734, "6e7bcc7c25316f10c604481eba0d4537c8bb095a62c8065d78cd96fe7f83147f"),
    ("projection.py", "ce0bde15e9ff7978df3e62187439d58a0082f313", None, 1269, "08a5bfe48fc0b06d0ec77b83a9a12debbe299c3a9245df3f8f90edf46366c77d"),
    ("strategy_helpers.py", "f7317e0d44448d75efd19e7cf4bfe7b6d6202592", (8, 18), 253, "31ce20334cddaee429eb632b81122413458e573db9c4afa978bace2d3e7cf805"),
    ("portfolio.py", "f7317e0d44448d75efd19e7cf4bfe7b6d6202592", (43, 132), 3940, "1546c5533d23c6f43b45f0d02f567beafa3a21c29814a8cd4ebdf678289cb3c6"),
    ("reasoning.py", "01077c32daca298831cd6ad26a8d795e6fe630c6", (12, 125), 3775, "4ba7af5b2772b6194627ef5cd9f5857b57ffcd2b77b5da97204af04d6635ba8b"),
)


def blob(raw):
    return sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def load(pins_dir):
    for name, git_pin, lines, length, pin in PINS:
        if pins_dir is None:
            raw = subprocess.check_output(["git", "--no-lazy-fetch", "cat-file", "blob", git_pin])
            assert blob(raw) == git_pin
            if lines is not None:
                a, b = lines
                raw = b"".join(raw.splitlines(keepends=True)[a-1:b])
        else:
            raw = (pins_dir / name).read_bytes()
            if lines is None:
                assert blob(raw) == git_pin
        assert len(raw) == length and sha256(raw).hexdigest() == pin, name
        print("PIN_EXACT", name, length, pin)
        exec(compile(raw, name, "exec"), globals())


def observe_text(text):
    raw = json.dumps({"object": "chat.completion", "model": "jarvis-qwen35-4b", "choices": [
        {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}
    ]}, ensure_ascii=True).encode()
    r = completion_text(raw, model="jarvis-qwen35-4b", http_status=200)
    assert r["status"] == "TEXT_ONLY"
    return r


def exercise():
    rows = {"X": (1, 1, (), True, True, False), "Y": (1, 6, ("X",), True, True, False), "Z": (1, 5, (), True, True, False)}
    scope = seal(rows, 2, "v1")
    # Independent by inspection: X+Y=7; X+Z=6; Z alone=5;
    # Y requires X, and the total duration cap is 2. No model or final corpus.
    ref = (scope, 7)
    first = observe_text(' ["Z"]\n')
    final = observe_text('["X","Y"]\n')
    consumed = []  # Test double only, not the native authority/claim state.

    def consume(record, terminal):
        if any(record == old for old, _ in consumed):
            return False
        consumed.append((record, terminal))
        return True

    def record(arm, turn, observation):
        return Attempt("fixture-mission", "fixture-run-" + arm, "fixture-attempt", arm,
                       scope, turn, digest(b"fixture prompt " + str(turn).encode()),
                       observation["response_sha256"])

    def call(expected, delivered, text):
        return feedback_turn(expected, delivered, text, rows, 2, "v1", ref,
                             project_feedback, consume, allowed=True, room=True)

    b, e = (record(arm, 0, first) for arm in ("B", "E"))
    bad = replace(e, response_sha256=first["envelope_sha256"])
    assert call(bad, bad, first["text"])["status"] == "UNKNOWN" and not consumed
    print("PASS_ENVELOPE_HASH_IS_NOT_CONTENT_HASH")
    assert call(e, e, first["text"].strip())["status"] == "UNKNOWN" and not consumed
    print("PASS_NORMALIZED_TEXT_IS_NOT_OBSERVED_TEXT")
    assert call(e, replace(e, prompt_sha256=digest(b"different request")), first["text"])["status"] == "UNKNOWN" and not consumed
    print("PASS_REQUEST_DRIFT_REFUSED")
    rb = call(b, b, first["text"])
    assert rb == {"status": "REVISE", "message": {"status": "REVISE"}, "execution_authorized": False}
    print("PASS_EXTRACTED_B_BINARY_ONLY")
    re = call(e, e, first["text"])
    assert re == {"status": "REVISE", "message": {"status": "REVISE", "codes": ["VALUE_BELOW_REFERENCE"]}, "execution_authorized": False}
    print("PASS_EXTRACTED_E_DIAGNOSTIC_ONLY")
    assert call(e, e, first["text"])["status"] == "UNCONFIRMED" and len(consumed) == 2
    print("PASS_EXTRACTED_DUPLICATE_CONSUMER_FIXTURE")
    repaired = record("E", 1, final)
    rr = call(repaired, repaired, final["text"])
    assert rr == {"status": "ACCEPT", "message": None, "execution_authorized": False}
    assert [terminal for _, terminal in consumed] == [False, False, True]
    print("PASS_EXTRACTED_REPAIR_ACCEPTED_BY_REFERENCE")
    print("PASS_SCOPE_M02_NATIVE_RESPONSE_ASTRA_COMPOSITION_FIXTURE_ONLY", 7)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pins-dir", type=Path)
    args = parser.parse_args()
    print("PRIMARY", os.getpid(), platform.python_version())
    load(args.pins_dir)
    exercise()
