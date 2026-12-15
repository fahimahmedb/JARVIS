"""Full document_result composition reproducer: current M04 baseline vs R09 candidate.

STOP note: one str.find is not preemptible and may scan a single line up to
MAX_BYTES before the next poll; this is not a 64 KiB intra-line guarantee.
"""
import hashlib
import json
import platform
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import jarvis.memory as memory
import jarvis.hermes_document as bridge

EXPECTED_MEMORY_BLOB = "74fe8113f3512d58450d3342d33ed8cdaebd8d56"
EXPECTED_BRIDGE_BLOB = "e77afaed5b0722eb708af82a577d1851cda19d8b"
CANDIDATE = Path(__file__).with_name("candidate.py")


def git_blob_sha(path):
    data = Path(path).read_bytes()
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def install_candidate():
    exec(compile(CANDIDATE.read_text(encoding="utf-8"), str(CANDIDATE), "exec"),
         memory.__dict__)


def document_result_candidate(grant, args, reader, is_running):
    """Verbatim document_result structure; only the 3-4 query branch is changed."""
    path = bridge._request(grant, args)
    if is_running() is not True:
        raise memory.Refusal("DOCUMENT_REVOKED")
    doc = reader(grant, path)
    if (type(doc) is not memory.PinnedDocument
            or (doc.project, doc.commit, doc.path, doc.blob)
            != (grant.project, grant.commit, path, dict(grant.sources)[path])):
        raise memory.Refusal("DOCUMENT_IDENTITY")
    pages = [memory.document_page(doc, i)
             for i in range(max(1, len(doc.segments)))]
    verified = memory.verify_document_pages(grant, path, pages)
    if any(a.end - a.start + len(b.text[0].encode("utf-8"))
           <= memory.DOCUMENT_SEGMENT_BYTES
           for a, b in zip(verified.segments, verified.segments[1:])):
        verified = memory.pinned_document_from_bytes(
            grant, path, verified.blob,
            b"".join(seg.text.encode("utf-8") for seg in verified.segments))
    if is_running() is not True:
        raise memory.Refusal("DOCUMENT_REVOKED")
    if "index" in args:
        result = memory.document_page(verified, args["index"])
    else:
        result = {
            "commit": verified.commit,
            "path": path,
            "source_blob": verified.blob,
            "source_sha256": verified.sha256,
            "source_bytes": verified.size,
            "segment_count": len(verified.segments),
            "controller_coverage": "COMPLETE_VERIFIED",
            "model_coverage": "EXCERPTS_ONLY",
            "search_semantics": "CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE",
        }
        if "find" in args:
            result["search"] = memory.document_matches(verified, args["find"], 3)
        else:
            if len(args["find_many"]) >= 3:
                result["searches"] = memory.document_matches_many(
                    verified, args["find_many"], is_running, 3)
            else:
                result["searches"] = []
                for query in args["find_many"]:
                    if is_running() is not True:
                        raise memory.Refusal("DOCUMENT_REVOKED")
                    result["searches"].append(
                        memory.document_matches(verified, query, 3))
    if is_running() is not True:
        raise memory.Refusal("DOCUMENT_REVOKED")
    return result


def make_profile(target_bytes, unicode=False):
    rng = random.Random(9000 + target_bytes + (1 if unicode else 0))
    tokens = ["alpha", "beta", "gamma", "delta",
              "epsilon", "theta", "lambda", "omega"]
    if unicode:
        tokens += ["éclair", "😀", "漢字", "e\u0301"]
    lines = []
    size = 0
    while size < target_bytes:
        marker = rng.randrange(8)
        line = " ".join(rng.choice(tokens) for _ in range(10))
        if marker == 0:
            line += " ALPHA"
        elif marker == 1:
            line += " BETA"
        elif marker == 2:
            line += " GAMMA"
        elif marker == 3:
            line += " DELTA"
        if unicode:
            line += " " + rng.choice(["é", "😀", "漢字"])
        lines.append(line)
        size += len(line.encode("utf-8")) + 1
    return "\n".join(lines)


def make_fixture(text):
    data = text.encode("utf-8")
    oid = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    grant = memory.DocumentGrant("fixture", "1" * 40, (("fixture.md", oid),))
    doc = memory.pinned_document_from_bytes(grant, "fixture.md", oid, data)
    return grant, doc


def measure_pair(grant, doc, queries, pairs=80):
    args = {"path": "fixture.md", "commit": grant.commit, "find_many": queries}
    reader = lambda _grant, _path: doc
    is_running = lambda: True
    baseline_values, candidate_values, paired_gains = [], [], []
    for i in range(pairs):
        if i % 2 == 0:
            start = time.perf_counter_ns()
            bridge.document_result(grant, args, reader, is_running)
            baseline_ms = (time.perf_counter_ns() - start) / 1e6
            start = time.perf_counter_ns()
            document_result_candidate(grant, args, reader, is_running)
            candidate_ms = (time.perf_counter_ns() - start) / 1e6
        else:
            start = time.perf_counter_ns()
            document_result_candidate(grant, args, reader, is_running)
            candidate_ms = (time.perf_counter_ns() - start) / 1e6
            start = time.perf_counter_ns()
            bridge.document_result(grant, args, reader, is_running)
            baseline_ms = (time.perf_counter_ns() - start) / 1e6
        baseline_values.append(baseline_ms)
        candidate_values.append(candidate_ms)
        paired_gains.append((baseline_ms - candidate_ms) / baseline_ms * 100)
    bmed = statistics.median(baseline_values)
    cmed = statistics.median(candidate_values)
    return {
        "baseline_median_ms": round(bmed, 6),
        "candidate_median_ms": round(cmed, 6),
        "median_gain_pct": round((bmed - cmed) / bmed * 100, 2),
        "median_paired_gain_pct": round(statistics.median(paired_gains), 2),
        "paired_wins": sum(c < b for b, c in zip(baseline_values, candidate_values)),
        "pairs": pairs,
        "baseline_p95_ms": round(sorted(baseline_values)[int(.95 * (pairs - 1))], 6),
        "candidate_p95_ms": round(sorted(candidate_values)[int(.95 * (pairs - 1))], 6),
    }


def stop_adversary(text, queries):
    grant, doc = make_fixture(text)
    args = {"path": "fixture.md", "commit": grant.commit, "find_many": queries}
    reader = lambda _grant, _path: doc
    outcomes = {}
    for label, fn in (("baseline", bridge.document_result),
                      ("candidate", document_result_candidate)):
        calls = {"count": 0}
        def running():
            calls["count"] += 1
            return calls["count"] < 4
        try:
            fn(grant, args, reader, running)
            raise AssertionError("STOP_NOT_ENFORCED")
        except memory.Refusal as exc:
            if str(exc) != "DOCUMENT_REVOKED":
                raise
        outcomes[label] = calls["count"]
    return outcomes


def main():
    memory_blob = git_blob_sha(ROOT / "jarvis" / "memory.py")
    bridge_blob = git_blob_sha(ROOT / "jarvis" / "hermes_document.py")
    if memory_blob != EXPECTED_MEMORY_BLOB or bridge_blob != EXPECTED_BRIDGE_BLOB:
        raise SystemExit("SOURCE_PIN_MISMATCH")
    install_candidate()
    output = {
        "python": platform.python_version(),
        "memory_blob": memory_blob,
        "bridge_blob": bridge_blob,
        "full_document_result_equivalence": [],
        "stop_adversaries": {},
        "one_two_query_fallback": "PASS",
        "profiles": {},
    }
    profiles = (
        ("64k_ascii", 64 * 1024, False),
        ("256k_ascii", 256 * 1024, False),
        ("1m_ascii", 1024 * 1024 - 1024, False),
        ("256k_unicode", 256 * 1024, True),
        ("1m_unicode", 1024 * 1024 - 1024, True),
    )
    for label, size, unicode in profiles:
        text = make_profile(size, unicode)
        grant, doc = make_fixture(text)
        for count in (3, 4):
            queries = ["ALPHA", "BETA", "GAMMA", "DELTA"][:count]
            args = {"path": "fixture.md", "commit": grant.commit, "find_many": queries}
            reader = lambda _grant, _path: doc
            expected = bridge.document_result(grant, args, reader, lambda: True)
            actual = document_result_candidate(grant, args, reader, lambda: True)
            if actual != expected:
                raise SystemExit("DOCUMENT_RESULT_OUTPUT_MISMATCH")
            output["full_document_result_equivalence"].append(
                {"profile": label, "queries": count, "bytes": doc.size,
                 "segments": len(doc.segments), "status": "PASS"})
            output["profiles"][f"{label}_{count}q"] = {
                "bytes": doc.size, "segments": len(doc.segments),
                "lines": text.count("\n") + 1,
                **measure_pair(grant, doc, queries),
            }
    output["stop_adversaries"]["64k_multiline"] = stop_adversary(
        make_profile(64 * 1024, False), ["ALPHA", "BETA", "GAMMA", "DELTA"])
    output["stop_adversaries"]["1m_unicode"] = stop_adversary(
        make_profile(1024 * 1024 - 1024, True),
        ["ALPHA", "BETA", "GAMMA", "DELTA"])
    output["stop_adversaries"]["single_long_line"] = stop_adversary(
        " ".join(["ALPHA BETA GAMMA DELTA"] * 30000),
        ["ALPHA", "BETA", "GAMMA", "DELTA"])
    small_text = make_profile(256 * 1024, True)
    small_grant, small_doc = make_fixture(small_text)
    for count in (1, 2):
        args = {"path": "fixture.md", "commit": small_grant.commit,
                "find_many": ["ALPHA", "BETA"][:count]}
        reader = lambda _grant, _path: small_doc
        if bridge.document_result(small_grant, args, reader, lambda: True) != document_result_candidate(
                small_grant, args, reader, lambda: True):
            raise SystemExit("SMALL_QUERY_FALLBACK_MISMATCH")
    print(json.dumps(output, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
