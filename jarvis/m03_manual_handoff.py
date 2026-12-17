"""Convert a manual M04 receipt into a literal-evidence handoff; no service or lease.

The plan pin is provided separately by the operator. Hashes identify bytes;
they do not authenticate a producer or establish the truth of a claim.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import Refusal, canonical, digest
from .m04_dossier import RECEIPT, REPOSITORY, LINES_PER_TERM, parse_dossier
from .m04_plan import MAX_BYTES
from .model import strict_json

SCHEMA = "JARVIS-M03-MANUAL-REVIEW-HANDOFF/1"
LIMIT = 512 * 1024


def need(value, reason):
    if not value:
        raise Refusal("M03_HANDOFF_" + reason)


def positive_int(n):
    return type(n) is int and n > 0


def bind(raw_plan, plan_pin, raw_receipt, *, expected_result_sha256=None):
    """Make an inert projection, not a task, proof of permission, or review."""
    plan = parse_dossier(raw_plan, expected_plan_sha256=plan_pin)
    need(type(raw_receipt) is bytes and 0 < len(raw_receipt) <= LIMIT, "SIZE")
    r = strict_json(raw_receipt.decode("utf-8"))
    need(type(r) is dict, "RECEIPT")
    got = r.get("result_sha256")
    body = {k: v for k, v in r.items() if k != "result_sha256"}
    need(digest(canonical(body).encode()) == got, "RESULT_DIGEST")
    if expected_result_sha256 is not None:
        need(expected_result_sha256 == got, "RESULT_PIN")
    need(r["schema"] == RECEIPT and r["status"] == "MANUAL_OFFLINE_DOSSIER_ONLY"
         and r["plan_sha256"] == plan.sha256 and r["commit"] == plan.grant.commit
         and r["mode"] == plan.mode and r["project"] == plan.grant.project
         and r["repository"] == REPOSITORY, "IDENTITY")
    need(r["authority_granted"] is False and r["mission_qualified"] is False
         and r["model_used"] is False and r["task_finish"] == "NOT_EXECUTED"
         and r["remote_freshness"] == "NOT_ESTABLISHED_BY_THIS_COMMAND", "SCOPE")
    manifest = [dict(path=p.path, blob_oid=p.blob_oid, sha256=p.sha256, queries=list(p.queries))
                for p in plan.pieces]
    candidate = r["question_candidate"]
    need(candidate == dict(schema="D04-CANDIDATE-NOT-AUTHORIZED/1", task="D04-v1",
                           objective=plan.objective, manifest=manifest, execution="NOT_STARTED"),
         "CANDIDATE")
    by_path = {p.path: p for p in plan.pieces}
    paths = list(by_path)
    need(r["primary_queries"] == list(plan.primary_queries), "PRIMARY")
    kept = r["retained_sources"]
    need(type(kept) is list and [s["path"] for s in kept] == paths, "SOURCES")
    for s, p in zip(kept, plan.pieces, strict=True):
        need(s["blob"] == p.blob_oid and s["sha256"] == p.sha256
             and s["coverage"] == "COMPLETE_VERIFIED", "SOURCE_PIN")

    c = r["comparison"]
    contents = {p.sha256 for p in plan.pieces}
    need(c["review"] == "NO_INDEPENDENT_REVIEW" and c["status"] == "LITERAL_SUPPORT_ONLY"
         and c["semantics"] == "CASE_SENSITIVE_LITERAL_WITHIN_LF_LINE"
         and c["semantic_claim"] == c["independence"] == "UNKNOWN"
         and c["current_authority"] == "NOT_ESTABLISHED" and c["authority_granted"] is False
         and c["task_finish"] == "NOT_EXECUTED" and c["project"] == r["project"]
         and c["commit"] == r["commit"] and c["mode"] == plan.mode, "COMPARISON")
    need(type(c["minimum_distinct_contents"]) is int and c["minimum_distinct_contents"] == plan.minimum_contents
         and type(c["paths"]) is int and c["paths"] == len(paths)
         and type(c["distinct_contents"]) is int and c["distinct_contents"] == len(contents), "EXTENT")
    terms = list(dict.fromkeys(q for p in plan.pieces for q in p.queries))
    findings = c["findings"]
    need(type(findings) is list and [f["query"] for f in findings] == terms, "TERMS")
    projected = []
    for q, f in zip(terms, findings, strict=True):
        asked = [p.path for p in plan.pieces if q in p.queries]
        pos, absent, unasked = (f[k] for k in ("matching_paths", "absent_paths", "not_requested_paths"))
        need(all(type(v) is list for v in (pos, absent, unasked))
             and pos == [p for p in asked if p in pos]
             and absent == [p for p in asked if p not in pos]
             and unasked == [p for p in paths if p not in asked], "PARTITION")
        refs = f["references"]
        need(type(refs) is list and [v["path"] for v in refs] == pos, "REF_PATHS")
        evidence = []
        counts = {by_path[path].sha256: 0 for path in absent}
        for v in refs:
            p = by_path[v["path"]]
            lines, n, omitted = v["lines_shown"], v["matching_lines"], v["lines_omitted"]
            need(v["blob"] == p.blob_oid and v["source_sha256"] == p.sha256, "REF_PIN")
            need(positive_int(n) and type(lines) is list and all(positive_int(i) for i in lines)
                 and lines == sorted(set(lines)) and len(lines) == min(n, LINES_PER_TERM)
                 and type(omitted) is int and omitted == n - len(lines), "LF")
            need(counts.setdefault(p.sha256, n) == n, "CONTENT_COUNTS")
            evidence.append(dict(path=p.path, blob=p.blob_oid, source_sha256=p.sha256,
                                 matching_lines=n, lines_shown=lines, lines_omitted=omitted))
        low = sum(n > 0 for n in counts.values())
        high = low + len(contents - counts.keys())
        need(type(f["lower_bound"]) is int and type(f["upper_bound"]) is int
             and (f["lower_bound"], f["upper_bound"]) == (low, high), "BOUNDS")
        projected.append(dict(query=q, references=evidence, absent_paths=absent,
                              not_requested_paths=unasked, lower_bound=low, upper_bound=high))
    out = dict(schema=SCHEMA, project=r["project"], repository=REPOSITORY, commit=r["commit"],
               mode=plan.mode, plan_sha256=plan.sha256, result_sha256=got,
               primary_queries=list(plan.primary_queries), minimum_distinct_contents=plan.minimum_contents,
               sources=manifest, findings=projected, semantics=c["semantics"],
               semantic_claim="UNKNOWN", review="PENDING_INDEPENDENT_CHECK",
               remote_freshness=r["remote_freshness"], authority_granted=False,
               mission_qualified=False, task_finish="NOT_EXECUTED")
    return dict(out, handoff_sha256=digest(canonical(out).encode()))


def read_limited(file, limit):
    with Path(file).open("rb") as fp:
        value = fp.read(limit + 1)
    need(0 < len(value) <= limit, "SIZE")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--expected-plan-sha256", required=True)
    parser.add_argument("--receipt", required=True)
    parser.add_argument("--expected-result-sha256")
    args = parser.parse_args(argv)
    try:
        packet = bind(read_limited(args.plan, MAX_BYTES), args.expected_plan_sha256,
                      read_limited(args.receipt, LIMIT), expected_result_sha256=args.expected_result_sha256)
    except (Refusal, ValueError, UnicodeError, KeyError, TypeError, OSError, RecursionError):
        print("Input rejected: no review handoff issued.", file=sys.stderr)
        return 2
    print(canonical(packet))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
