"""Reproduce the read-only continuation on the pinned published M03 DEV output.

Args: terminal.json and m03_document_cycle_dev.py from producer 372bf191.
Only the exact literal fixture constants are read from the producer source;
no producer code, Git operation, Store, runtime or network is started.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.core import read_fixture
from tools import m02_d04_next_observation as m02

PRODUCER = "372bf191360f171703d4cae08b22d6dcaf26e5cf"
REPORT_BLOB = "0a19c37da808e6dd78cb6485baf1d13abbbc8683"
REPORT_SHA256 = "2c3c0960e7eadf148be9187f9eb0bd24c5661aeb2c932c11bea6c6b0a82369be"
SOURCE_BLOB = "3f0a4f49e0b2bad81e23db338ed7f1e3cdda668d"
READER_BLOB = "74fe8113f3512d58450d3342d33ed8cdaebd8d56"


def blob(raw):
    return hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()


def require(test, label):
    if not test:
        raise ValueError(label)


def extract(raw):
    require(blob(raw) == SOURCE_BLOB, "M03_FIXTURE_SOURCE_CHANGED")
    statics = {}

    def literal(node):
        if isinstance(node, ast.Constant) and type(node.value) in (str, int, bytes):
            return node.value
        if isinstance(node, ast.Name):
            return statics[node.id]
        if isinstance(node, ast.Dict):
            return {literal(k): literal(v) for k, v in zip(node.keys, node.values, strict=True)}
        if isinstance(node, ast.BinOp):
            left, right = literal(node.left), literal(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
        raise ValueError("M03_NON_LITERAL_FIXTURE_SOURCE")

    for node in ast.parse(raw).body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target, = node.targets
        if (isinstance(target, ast.Tuple) and all(isinstance(k, ast.Name) for k in target.elts)
                and [k.id for k in target.elts] == ["A", "B", "C"]):
            statics.update(zip(("A", "B", "C"), map(literal, node.value.elts), strict=True))
        elif isinstance(target, ast.Name) and target.id == "SOURCES":
            return literal(node.value)
    raise ValueError("M03_FIXTURE_MISSING")


def demonstrate(report, producer_source, read_source):
    require(blob(report) == REPORT_BLOB and blob(read_source) == READER_BLOB,
            "M03_REPORT_OR_READER_SOURCE_CHANGED")
    files = extract(producer_source)
    plan = m02.advise(report, expected_report_sha256=REPORT_SHA256)
    require(plan["status"] == "D04_OFFLINE_ADVICE_ONLY", "M03_REPORT_NOT_CONSUMED")
    rows = {r["query"]: r for r in plan["literal_checks"]}
    remaining = [q for q, r in rows.items() if r["next_check"]]
    require(remaining == ["alpha"] and rows["proof"]["literal_verdict"] == "MET"
            and rows["gamma"]["not_requested_paths_already_represented"] == ["evidence/b.txt"]
            and rows["delta"]["not_requested_paths_already_represented"] == ["evidence/b.txt"],
            "M02_EXPECTED_ONE_USEFUL_CHECK")
    check = rows["alpha"]["next_check"]
    require(check["path"] == "brief.txt" and check["always_decisive"] is True, "M02_WRONG_NEXT_CHECK")
    source = files[check["path"]]
    require(blob(source) == check["blob"]
            and hashlib.sha256(source).hexdigest() == check["source_sha256"], "M03_SUPPLIED_BYTES_MISMATCH")
    observed = m02.observe_supplied(report, expected_report_sha256=REPORT_SHA256,
                                    query="alpha", fixture_bytes=source)
    require(observed["status"] == "D04_SYNTHETIC_LITERAL_OBSERVED"
            and observed["authority_granted"] is False
            and observed["semantic_claim"] == "UNKNOWN" and observed["task_finish"] == "NOT_EXECUTED",
            "M02_RESULT_WAS_NOT_ADVISORY")
    row = observed["local_observation"]
    require(row["matching_lines"] == 0 and row["new_min"] == row["new_max"] == 1
            and row["literal_verdict"] == "BELOW", "M02_WRONG_LITERAL_OBSERVATION")
    print("Producer", PRODUCER, "terminal blob", REPORT_BLOB)
    print(m02._text(plan))
    print("Supplied bytes", len(source), blob(source))
    print(json.dumps(row, sort_keys=True))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("terminal", type=Path)
    parser.add_argument("producer", type=Path)
    args = parser.parse_args()
    return demonstrate(read_fixture(args.terminal.parent, args.terminal.name),
                       read_fixture(args.producer.parent, args.producer.name),
                       (Path(__file__).resolve().parents[1] / "jarvis/memory.py").read_bytes())


if __name__ == "__main__":
    sys.exit(main())
