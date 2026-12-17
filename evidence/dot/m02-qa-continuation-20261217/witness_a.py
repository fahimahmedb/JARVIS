#!/usr/bin/env python3
"""TI07 evidence-attachment witness. Stdin is the pinned synthetic v3 source."""
import ast
import copy
import hashlib
import itertools
import json
import math
import platform
import re
import sys

PIN = "8478b49e4f6204508488ba666257b5529151bd05"
SCOPE_PASS = "PASS_NOTE_BINDING_ONLY_NO_QUALIFICATION"
V3_PASS = "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION"
LABELS = ("MEETS", "DOES_NOT_MEET")


def load_pinned_v3(raw):
    assert hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == PIN
    names = {"h", "good", "packet", "source_check", "valid_id_set", "precheck", "check_v3"}
    constants = {"SHA", "AXES", "LEVELS"}
    nodes = []
    for node in ast.parse(raw).body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            nodes.append(node)
        elif (isinstance(node, ast.Assign) and len(node.targets) == 1
              and isinstance(node.targets[0], ast.Name) and node.targets[0].id in constants):
            nodes.append(node)
    assert len(nodes) == len(names | constants)
    ns = {"math": math, "re": re}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<exact-v3-predicates>", "exec"), ns)
    return ns["packet"], ns["check_v3"]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def encode(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def put(store, receipt):
    raw = encode(receipt)
    store[sha(raw)] = raw
    return sha(raw)


def read(store, digest):
    if not isinstance(digest, str):
        return None
    raw = store.get(digest)
    if type(raw) is not bytes or sha(raw) != digest:
        return None
    obj = json.loads(raw)
    return obj if type(obj) is dict else None


def evidence_key(terminal, terminal_pin, rubric_pin):
    return {
        "run_id": terminal["run_id"],
        "answer_sha": terminal["answer_sha"],
        "terminal_pin": terminal_pin,
        "rubric_pin": rubric_pin,
    }


def attach(v3_check, packet, store, terminal_pin, terminal, answer_bytes, rubric_pin):
    # Fixture input status: terminal/store and rubric pin come from detached sources.
    # This layer checks which result is being judged, not authenticity or result quality.
    base = v3_check(packet)
    if base != V3_PASS:
        return base
    if sha(encode(terminal)) != terminal_pin or sha(answer_bytes) != terminal["answer_sha"]:
        return "UNKNOWN_TERMINAL_BYTES"
    bind = evidence_key(terminal, terminal_pin, rubric_pin)
    expected_raters = {r["id"] for r in packet["raters"]}
    notes = packet.get("rating_receipts")
    if type(notes) is not list:
        return "UNKNOWN_NOTE_COUNT"
    by_rater = {}
    for link in notes:
        record = read(store, link)
        if record is None:
            return "UNKNOWN_NOTE_BYTES"
        rater_id = record.get("rater_id")
        if type(rater_id) is not str or rater_id not in expected_raters or rater_id in by_rater:
            return "UNKNOWN_NOTE_ROSTER"
        if {k: record.get(k) for k in bind} != bind:
            return "UNKNOWN_NOTE_TARGET"
        note_label = record.get("label")
        if type(note_label) is not str or note_label not in LABELS:
            return "UNKNOWN_NOTE_DISPOSITION"
        by_rater[rater_id] = note_label
    if set(by_rater) != expected_raters:
        return "UNKNOWN_NOTE_COUNT"
    disagreement = len(set(by_rater.values())) > 1
    if disagreement != packet["adjudication"]["disagreement"]:
        return "UNKNOWN_DISAGREEMENT_MISMATCH"
    arb_ref = packet.get("arbitration_receipt")
    if not disagreement:
        return SCOPE_PASS if arb_ref is None else "UNKNOWN_UNEXPECTED_ARBITRATION"
    arbitration = read(store, arb_ref)
    if (arbitration is None
            or arbitration.get("rater_id") != packet["adjudication"]["third_rater"]["id"]
            or arbitration.get("label") not in LABELS
            or {k: arbitration.get(k) for k in bind} != bind
            or arbitration.get("note_refs") != sorted(notes)):
        return "UNKNOWN_ARBITRATION_TARGET"
    return SCOPE_PASS


def run(v3_packet, v3_check):
    approved_content = b"fixture: expected two controls and an evidence reference"
    v1 = b"fixture: first revision lacks an evidence reference"
    distractor = b"fixture: separate example response"
    terminal = {"run_id": "invented-run-021", "answer_sha": sha(approved_content)}
    terminal_pin = sha(encode(terminal))
    other_terminal = {**terminal, "run_id": "invented-run-022"}
    other_pin = sha(encode(other_terminal))
    rubric = sha(b"fixture rubric: exact controls and independent reference required")
    old_rubric = sha(b"fixture rubric: old draft")
    tether = evidence_key(terminal, terminal_pin, rubric)
    rater_a, rater_b, rater_c = "blind-rater-1", "blind-rater-2", "blind-rater-3"
    notes_database = {}

    def note(rater, label="MEETS", **changes):
        return put(notes_database, {**tether, "rater_id": rater, "label": label, **changes})

    n_a, n_b = note(rater_a), note(rater_b)
    valid = v3_packet()
    valid["rating_receipts"] = [n_a, n_b]

    def packet_with(notes, third=False):
        packet = copy.deepcopy(valid)
        packet["rating_receipts"] = notes
        if third:
            packet["adjudication"] = {
                "disagreement": True,
                "third_rater": {**packet["raters"][0], "id": rater_c},
            }
        return packet

    n_neg = note(rater_b, "DOES_NOT_MEET")
    a_ok = put(notes_database, {**tether, "rater_id": rater_c, "label": "MEETS",
                                "note_refs": sorted([n_a, n_neg])})
    a_unrelated = put(notes_database, {**tether, "rater_id": rater_c, "label": "MEETS",
                                       "note_refs": sorted([n_a, n_b])})
    a_draft = put(notes_database, {**tether, "rater_id": rater_c, "label": "MEETS",
                                   "answer_sha": sha(v1), "note_refs": sorted([n_a, n_neg])})
    n_old = note(rater_b, answer_sha=sha(v1))
    n_other = note(rater_b, run_id=other_terminal["run_id"], terminal_pin=other_pin)
    assert (read(notes_database, n_other)["answer_sha"] == terminal["answer_sha"])
    n_rubric = note(rater_b, rubric_pin=old_rubric)
    old_store = {**notes_database, n_b: encode({**tether, "rater_id": rater_b, "label": "DOES_NOT_MEET"})}
    cases = [
        ("nominal", valid, SCOPE_PASS),
        ("reversed_notes", packet_with([n_b, n_a]), SCOPE_PASS),
        ("older_version", packet_with([n_a, n_old]), "UNKNOWN_NOTE_TARGET"),
        ("different_run_same_output", packet_with([n_a, n_other]), "UNKNOWN_NOTE_TARGET"),
        ("old_rubric", packet_with([n_a, n_rubric]), "UNKNOWN_NOTE_TARGET"),
        ("missing_note", packet_with([n_a]), "UNKNOWN_NOTE_COUNT"),
        ("duplicated_note", packet_with([n_a, n_a]), "UNKNOWN_NOTE_ROSTER"),
        ("relabeled_note", packet_with([n_a, note(rater_c)]), "UNKNOWN_NOTE_ROSTER"),
        ("missing_receipt_bytes", packet_with([n_a, sha(b"not in store")]), "UNKNOWN_NOTE_BYTES"),
        ("unknown_label", packet_with([n_a, note(rater_b, "UNASSESSED")]), "UNKNOWN_NOTE_DISPOSITION"),
        ("hidden_disagreement", packet_with([n_a, n_neg]), "UNKNOWN_DISAGREEMENT_MISMATCH"),
        ("false_disagreement", packet_with([n_a, n_b], third=True), "UNKNOWN_DISAGREEMENT_MISMATCH"),
        ("missing_arbitration", packet_with([n_a, n_neg], third=True), "UNKNOWN_ARBITRATION_TARGET"),
        ("valid_arbitration", {**packet_with([n_a, n_neg], third=True), "arbitration_receipt": a_ok},
         SCOPE_PASS),
        ("different_notes_arbitration",
         {**packet_with([n_a, n_neg], third=True), "arbitration_receipt": a_unrelated},
         "UNKNOWN_ARBITRATION_TARGET"),
        ("draft_output_arbitration",
         {**packet_with([n_a, n_neg], third=True), "arbitration_receipt": a_draft},
         "UNKNOWN_ARBITRATION_TARGET"),
        ("unexpected_arbitration", {**valid, "arbitration_receipt": a_ok},
         "UNKNOWN_UNEXPECTED_ARBITRATION"),
    ]

    def check(p, store=notes_database, answer=approved_content):
        return attach(v3_check, p, store, terminal_pin, terminal, answer, rubric)

    for name, packet, want in cases:
        for record in packet["raters"]:
            assert record["qualification_receipt_sha256"]
        base, extended = v3_check(packet), check(packet)
        assert base == V3_PASS and extended == want, (name, base, extended, want)
        print(name, base, extended)
    assert check(valid, store=old_store) == "UNKNOWN_NOTE_BYTES"
    print("altered_bytes_under_old_note_digest", v3_check(valid), check(valid, store=old_store))
    assert check(valid, answer=v1) == "UNKNOWN_TERMINAL_BYTES"
    print("answer_bytes_mismatch", v3_check(valid), check(valid, answer=v1))
    assert check({**valid, "critical_failure": True}) == "BLOCK_CRITICAL_FAILURE"
    print("original_veto_preserved", check({**valid, "critical_failure": True}))

    checked = accepted = 0
    for identity, response, rubber, event, rater in itertools.product(
            (terminal["run_id"], other_terminal["run_id"]),
            tuple(map(sha, [approved_content, v1, distractor])),
            (rubric, old_rubric), (terminal_pin, other_pin), (rater_a, rater_b)):
        challenger = note(rater, run_id=identity, answer_sha=response, rubric_pin=rubber,
                          terminal_pin=event)
        p = packet_with([n_b if rater == rater_a else n_a, challenger])
        assert v3_check(p) == V3_PASS
        should_match = (identity, response, rubber, event) == (
            terminal["run_id"], terminal["answer_sha"], rubric, terminal_pin)
        observed = check(p)
        assert observed == (SCOPE_PASS if should_match else "UNKNOWN_NOTE_TARGET")
        checked += 1
        accepted += observed == SCOPE_PASS
    assert (len(cases) + 3, checked, accepted) == (20, 48, 2)
    print("FIXED_CASES=20 STRUCTURED_BINDING_CASES=48 EXACT_MATCHES=2")
    print("PASS_SCOPE_PINNED_V3_NOTE_ATTACHMENT_OFFLINE_ONLY")


if __name__ == "__main__":
    raw = sys.stdin.buffer.read()
    new_packet, check_v3 = load_pinned_v3(raw)
    print("PYTHON", platform.python_version(), platform.system(), platform.machine())
    print("V3_BYTES", len(raw), "GIT_BLOB", PIN, "SHA256", sha(raw))
    run(new_packet, check_v3)
