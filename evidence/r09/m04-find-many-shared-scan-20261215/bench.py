"""Reproduce the R09 local FIND_MANY comparison on the exact pinned M04 source."""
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

CANDIDATE = Path(__file__).with_name("candidate.py")
exec(compile(CANDIDATE.read_text(encoding="utf-8"), str(CANDIDATE), "exec"),
     memory.__dict__)
document_matches_many = memory.document_matches_many

EXPECTED_MEMORY_BLOB = "74fe8113f3512d58450d3342d33ed8cdaebd8d56"
EXPECTED_BRIDGE_BLOB = "e77afaed5b0722eb708af82a577d1851cda19d8b"


def git_blob_sha(path):
    data = Path(path).read_bytes()
    header = b"blob " + str(len(data)).encode() + b"\0"
    return hashlib.sha1(header + data).hexdigest()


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


def make_doc(text):
    data = text.encode("utf-8")
    oid = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    grant = memory.DocumentGrant("fixture", "1" * 40, (("fixture.md", oid),))
    return memory.pinned_document_from_bytes(grant, "fixture.md", oid, data)


def baseline_many(doc, queries):
    out = []
    for query in queries:
        if True is not True:
            raise RuntimeError("unreachable")
        out.append(memory.document_matches(doc, query, 3))
    return out


def guarded_baseline_many(doc, queries):
    out = []
    for query in queries:
        if (lambda: True)() is not True:
            raise RuntimeError("unreachable")
        out.append(memory.document_matches(doc, query, 3))
    return out


def measure_pair(doc, queries, pairs=120):
    baseline_values, candidate_values, paired_gains = [], [], []
    for i in range(pairs):
        if i % 2 == 0:
            start = time.perf_counter_ns()
            guarded_baseline_many(doc, queries)
            baseline_ms = (time.perf_counter_ns() - start) / 1e6
            start = time.perf_counter_ns()
            document_matches_many(doc, queries, lambda: True, 3)
            candidate_ms = (time.perf_counter_ns() - start) / 1e6
        else:
            start = time.perf_counter_ns()
            document_matches_many(doc, queries, lambda: True, 3)
            candidate_ms = (time.perf_counter_ns() - start) / 1e6
            start = time.perf_counter_ns()
            guarded_baseline_many(doc, queries)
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


def main():
    memory_blob = git_blob_sha(ROOT / "jarvis" / "memory.py")
    bridge_blob = git_blob_sha(ROOT / "jarvis" / "hermes_document.py")
    if memory_blob != EXPECTED_MEMORY_BLOB or bridge_blob != EXPECTED_BRIDGE_BLOB:
        raise SystemExit("SOURCE_PIN_MISMATCH")
    output = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "memory_blob": memory_blob,
        "bridge_blob": bridge_blob,
        "profiles": {},
    }
    for label, size, unicode in (
        ("64k_ascii", 64 * 1024, False),
        ("256k_ascii", 256 * 1024, False),
        ("1m_ascii", 1024 * 1024 - 1024, False),
        ("256k_unicode", 256 * 1024, True),
        ("1m_unicode", 1024 * 1024 - 1024, True),
    ):
        text = make_profile(size, unicode)
        doc = make_doc(text)
        for count in (3, 4):
            queries = ["ALPHA", "BETA", "GAMMA", "DELTA"][:count]
            expected = [memory.document_matches(doc, q, 3) for q in queries]
            actual = document_matches_many(doc, queries, lambda: True, 3)
            if actual != expected:
                raise SystemExit("OUTPUT_MISMATCH")
            output["profiles"][f"{label}_{count}q"] = {
                "bytes": len(text.encode("utf-8")),
                "segments": len(doc.segments),
                "lines": text.count("\n") + 1,
                **measure_pair(doc, queries),
            }
    print(json.dumps(output, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
