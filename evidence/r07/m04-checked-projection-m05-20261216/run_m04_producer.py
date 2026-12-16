import hashlib
import json
from pathlib import Path
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, pinned_document_from_bytes
from jarvis.hermes_document import document_result, _checked_projection

OUT = Path(__file__).parent
COMMIT_A = "a" * 40
COMMIT_B = "b" * 40

def git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def produce(path: str, commit: str, data: bytes, queries: list[str]):
    blob = git_blob(data)
    grant = DocumentGrant("synthetic-project", commit, ((path, blob),))
    pinned = pinned_document_from_bytes(grant, path, blob, data)
    reader_calls = []
    def reader(g, p):
        reader_calls.append((g.project, g.commit, p))
        return pinned
    args = {"path": path, "commit": commit, "find_many": queries}
    row = document_result(grant, args, reader, lambda: True)
    wire = _checked_projection(grant, args, row)
    projection = json.loads(wire)
    assert len(reader_calls) == 1
    assert projection["source_blob"] == blob
    assert projection["source_sha256"] == hashlib.sha256(data).hexdigest()
    return projection

# One-segment M04 producer output, generated from actual memory/hermes_document code.
one_data = (
    b"alpha evidence quote phrase for R07 native bridge test.\n"
    b"bravo marker appears in the second row.\n"
    b"charlie marker appears in the third row.\n"
    b"delta marker appears in the fourth row.\n"
)
one = produce("fixture-one.md", COMMIT_A, one_data, ["alpha", "bravo", "charlie", "delta"])
(OUT / "m04-producer-one-segment.json").write_text(json.dumps(one, ensure_ascii=False, indent=2) + "\n")

# Two-segment source; BLOCK_LATE crosses the 16,384-byte page boundary.
line1 = b"x" * 16380 + b"BLOCK_LATE" + b"z" * 32
line2 = b"FINAL PASS_FIXTURE"
two_data = line1 + b"\n" + line2 + b"\n"
assert len(two_data) == 16442
two = produce("fixture-two.md", COMMIT_B, two_data, ["BLOCK_LATE", "PASS_FIXTURE", "ABSENT"])
(OUT / "m04-producer-two-segment.json").write_text(json.dumps(two, ensure_ascii=False, indent=2) + "\n")

# Actual M04 request guard: duplicate queries are rejected before the reader is called.
blob = git_blob(one_data)
grant = DocumentGrant("synthetic-project", COMMIT_A, (("fixture-one.md", blob),))
reader_calls = []
def reader(g, p):
    reader_calls.append(p)
    return pinned_document_from_bytes(g, p, blob, one_data)
try:
    document_result(grant, {"path":"fixture-one.md", "commit":COMMIT_A, "find_many":["alpha","alpha"]}, reader, lambda: True)
    duplicate = "UNEXPECTED_PASS"
except Refusal as exc:
    duplicate = str(exc)
assert duplicate == "DOCUMENT_REQUEST_INVALID" and not reader_calls

# Actual M04 STOP/running guard: revoked before read, no reader call.
try:
    document_result(grant, {"path":"fixture-one.md", "commit":COMMIT_A, "find_many":["alpha"]}, reader, lambda: False)
    revoked = "UNEXPECTED_PASS"
except Refusal as exc:
    revoked = str(exc)
assert revoked == "DOCUMENT_REVOKED" and not reader_calls

# Scope mismatch is rejected before the reader is invoked.
try:
    document_result(grant, {"path":"fixture-one.md", "commit":COMMIT_B, "find_many":["alpha"]}, reader, lambda: True)
    scope_mismatch = "UNEXPECTED_PASS"
except Refusal as exc:
    scope_mismatch = str(exc)
assert scope_mismatch == "DOCUMENT_REQUEST_SCOPE" and not reader_calls

# Revocation between searches aborts the producer after the first query.
mid_calls = []
mid_checks = iter([True, True, True, False])
def mid_reader(g, p):
    mid_calls.append(p)
    return pinned_document_from_bytes(g, p, blob, one_data)
try:
    document_result(grant, {"path":"fixture-one.md", "commit":COMMIT_A, "find_many":["alpha","bravo"]}, mid_reader, lambda: next(mid_checks))
    mid_revoked = "UNEXPECTED_PASS"
except Refusal as exc:
    mid_revoked = str(exc)
assert mid_revoked == "DOCUMENT_REVOKED" and len(mid_calls) == 1

# Exact M04 projection guard rejects unknown producer extensions and altered source identity.
guard_reader_calls = len(reader_calls)
row = document_result(grant, {"path":"fixture-one.md", "commit":COMMIT_A, "find_many":["alpha","bravo"]}, reader, lambda: True)
unknown = dict(row)
unknown["evaluator_only_extension"] = "UNTRUSTED_SENTINEL"
try:
    _checked_projection(grant, {"path":"fixture-one.md", "commit":COMMIT_A, "find_many":["alpha","bravo"]}, unknown)
    unknown_guard = "UNEXPECTED_PASS"
except Refusal as exc:
    unknown_guard = str(exc)
assert unknown_guard == "DOCUMENT_PROJECTION_INVALID"
altered = dict(row)
altered["source_blob"] = "0" * 40
try:
    _checked_projection(grant, {"path":"fixture-one.md", "commit":COMMIT_A, "find_many":["alpha","bravo"]}, altered)
    identity_guard = "UNEXPECTED_PASS"
except Refusal as exc:
    identity_guard = str(exc)
assert identity_guard == "DOCUMENT_PROJECTION_INVALID"

(OUT / "m04-producer-run.json").write_text(json.dumps({
    "source_blobs": {
        "m04_hermes_document.py": "e77afaed5b0722eb708af82a577d1851cda19d8b",
        "m04_memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
        "m04_core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
        "m04_model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
        "m05_parser.ts": "3731b4306767f8c4592f65c8c0a6f54d77aedb56",
        "m05_core.ts": "3199bb1029367c2a2d446aaf3c827e304f358c06"
    },
    "producer": "document_result + _checked_projection from exact main source",
    "reader": "synthetic PinnedDocument created by exact pinned_document_from_bytes; no Git/network/project access",
    "one_segment": {"bytes": len(one_data), "blob": git_blob(one_data), "source_sha256": hashlib.sha256(one_data).hexdigest(), "segments": one["segment_count"], "queries": [x["query"] for x in one["searches"]]},
    "two_segment": {"bytes": len(two_data), "blob": git_blob(two_data), "source_sha256": hashlib.sha256(two_data).hexdigest(), "segments": two["segment_count"], "queries": [x["query"] for x in two["searches"]], "cross_page_pages": two["searches"][0]["matches"][0]["pages"]},
    "guards": {"duplicate_queries": duplicate, "revoked_before_read": revoked, "scope_mismatch": scope_mismatch, "revoked_between_queries": mid_revoked, "unknown_extension": unknown_guard, "altered_source_identity": identity_guard, "reader_calls_after_guards": guard_reader_calls, "reader_calls_during_revocation": len(mid_calls)}
}, ensure_ascii=False, indent=2) + "\n")
print("M04 producer source-slice execution PASS")
print("one_segment", len(one_data), one["segment_count"], [x["query"] for x in one["searches"]])
print("two_segment", len(two_data), two["segment_count"], [x["query"] for x in two["searches"]], "cross_page", two["searches"][0]["matches"][0]["pages"])
print("guards", duplicate, revoked, scope_mismatch, mid_revoked, unknown_guard, identity_guard, "reader_calls_after_pre-read_guards", guard_reader_calls, "reader_calls_for_projection_guard", len(reader_calls), "mid_calls", len(mid_calls))
