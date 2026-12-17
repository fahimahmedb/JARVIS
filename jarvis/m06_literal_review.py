"""Verify the literal observations in one offline M04 dossier, not its prose or authority.

python -m jarvis.m06_literal_review --dossier PLAN --expected-plan-sha256 PIN \
    --receipt M04_JSON --capture AUTHORIZED_HISTORICAL_COPY

Use --repo-root instead for LOCAL_MAIN_ONLY. PIN must come from outside the
submitted receipt. Reuse an already authorized local source, never fetch.
Prints only counts/digests, not documents, queries, excerpts or filenames.
"""
from __future__ import annotations

import argparse
from collections import deque
import hashlib
import json
import os
import stat
import sys

from .core import Refusal, canonical, digest
from .m04_dossier import MAX_TOTAL_BYTES, RECEIPT, _read, parse_dossier
from .m04_plan import _read_plan
from .model import strict_json
from .owner_document import REPOSITORY

MAX_RECEIPT_BYTES = 2 * 1024 * 1024


def _require(ok):
    if not ok:
        raise Refusal("M06_LITERAL_REVIEW_MISMATCH")


def _same(actual, expected):
    # JSON integers and booleans are distinct (unlike 1 and True in Python).
    _require(canonical(actual) == canonical(expected))


def _fields(actual, **expected):
    _require(type(actual) is dict and expected.keys() <= actual.keys())
    _same({k: actual[k] for k in expected}, expected)


def _observe(raw, queries):
    # Match the documented LF-only, case-sensitive rule. Keep the LAST three
    # matching line numbers; count a line once even if the term appears twice.
    counts = {q: 0 for q in queries}
    last = {q: deque(maxlen=3) for q in queries}
    for line_no, line in enumerate(raw.decode("utf-8").split("\n"), 1):
        for q in queries:
            if q in line:
                last[q].append(line_no)
                counts[q] += 1
    return {q: (counts[q], list(last[q])) for q in queries}


def review(plan_raw, expected_plan_sha256, receipt_raw, *, root, mode):
    plan = parse_dossier(plan_raw, expected_plan_sha256=expected_plan_sha256)
    _require(plan.mode == mode and type(receipt_raw) is bytes
             and 0 < len(receipt_raw) <= MAX_RECEIPT_BYTES)
    receipt = strict_json(receipt_raw.decode("utf-8"))
    _require(type(receipt) is dict)
    supplied = receipt.get("result_sha256")
    body = {k: v for k, v in receipt.items() if k != "result_sha256"}
    _same(supplied, digest(canonical(body).encode("utf-8")))
    g = plan.grant
    _fields(body, schema=RECEIPT, repository=REPOSITORY, project=g.project,
            commit=g.commit, mode=mode, plan_sha256=expected_plan_sha256,
            primary_queries=list(plan.primary_queries), status="MANUAL_OFFLINE_DOSSIER_ONLY",
            authority_granted=False, mission_qualified=False, model_used=False,
            task_finish="NOT_EXECUTED", remote_freshness="NOT_ESTABLISHED_BY_THIS_COMMAND")
    _fields(body.get("question_candidate"), schema="D04-CANDIDATE-NOT-AUTHORIZED/1",
            task="D04-v1", execution="NOT_STARTED", objective=plan.objective,
            manifest=[dict(path=p.path, blob_oid=p.blob_oid, sha256=p.sha256,
                           queries=list(p.queries)) for p in plan.pieces])
    rows = body.get("retained_sources")
    _require(type(rows) is list and len(rows) == len(plan.pieces))
    reader = _read(plan, root)
    _same(reader.head(), g.commit)
    total = 0
    observed = {}
    groups = {p.sha256 for p in plan.pieces}
    for p, row in zip(plan.pieces, rows):
        doc = reader.read_document(g, p.path)
        raw = "".join(s.text for s in doc.segments).encode("utf-8")
        total += len(raw)
        _require(len(raw) <= 1024 * 1024 and total <= MAX_TOTAL_BYTES)
        _require(digest(raw) == p.sha256 and
                 hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\x00" + raw).hexdigest() == p.blob_oid)
        _fields(row, path=p.path, blob=p.blob_oid, sha256=p.sha256,
                bytes=len(raw), coverage="COMPLETE_VERIFIED", segments=max(1,len(doc.segments)))
        observed[p.path] = _observe(raw, p.queries)
    _same(reader.head(), g.commit)
    _same(body.get("total_bytes"), total)
    brief = body.get("comparison")
    _fields(brief, status="LITERAL_SUPPORT_ONLY", project=g.project, commit=g.commit,
            mode=mode, minimum_distinct_contents=plan.minimum_contents,
            paths=len(rows), distinct_contents=len(groups),
            semantics="CASE_SENSITIVE_LITERAL_WITHIN_LF_LINE",
            review="NO_INDEPENDENT_REVIEW", independence="UNKNOWN", semantic_claim="UNKNOWN",
            current_authority="NOT_ESTABLISHED", task_finish="NOT_EXECUTED", authority_granted=False)
    queries = list(dict.fromkeys(q for p in plan.pieces for q in p.queries))
    findings = brief.get("findings")
    _require(type(findings) is list and len(findings) == len(queries))
    ref_count = 0
    n_coordinates = 0
    for q, f in zip(queries, findings):
        positives, negatives, unasked, refs = [], [], [], []
        measured, positive_hashes = set(), set()
        for p in plan.pieces:
            if q not in observed[p.path]:
                unasked.append(p.path)
                continue
            measured.add(p.sha256)
            n, shown = observed[p.path][q]
            if n == 0:
                negatives.append(p.path)
            else:
                positive_hashes.add(p.sha256)
                positives.append(p.path)
                refs.append(dict(path=p.path, blob=p.blob_oid, source_sha256=p.sha256,
                                 matching_lines=n, lines_shown=shown, lines_omitted=n-len(shown)))
                n_coordinates += len(shown)
        low = len(positive_hashes)
        high = low + len(groups - measured)
        if low >= plan.minimum_contents:
            verdict, next_check = "MET", "READ_CONTEXT_BEFORE_SEMANTIC_USE"
        elif high < plan.minimum_contents:
            verdict, next_check = "BELOW", "DO_NOT_TREAT_AS_SUFFICIENT_SUPPORT"
        else:
            verdict, next_check = "UNKNOWN", "MISSING_DISTINCT_CONTENT_CHECKS"
        _fields(f, query=q, matching_paths=positives, absent_paths=negatives,
                not_requested_paths=unasked, references=refs, lower_bound=low,
                upper_bound=high, verdict=verdict, next_check=next_check)
        ref_count += len(refs)
    # Scope is deliberately narrower than the input: never endorse arbitrary
    # embedded prose, a proposed task or an attestation of real model activity.
    return dict(schema="JARVIS-M06-LITERAL-REVIEW/1",
                status="LITERAL_FIELDS_RECOMPUTED", project=g.project,
                commit=g.commit, mode=mode, plan_sha256=expected_plan_sha256,
                source_receipt_sha256=supplied, paths=len(rows),
                distinct_contents=len(groups), queries=len(queries), references=ref_count,
                displayed_coordinates=n_coordinates, bytes=total,
                semantic_claim="UNKNOWN", independent_authorship="UNKNOWN",
                summary_fr_reviewed=False, profile_screen_reviewed=False,
                current_authority="NOT_ESTABLISHED", task_finish="NOT_EXECUTED",
                model_used=False, authority_granted=False, mission_qualified=False)


def _read_receipt(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        s = os.fstat(stream.fileno())
        _require(stat.S_ISREG(s.st_mode) and 0 < s.st_size <= MAX_RECEIPT_BYTES)
        return stream.read(MAX_RECEIPT_BYTES + 1)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--dossier", required=True)
    a.add_argument("--expected-plan-sha256", required=True)
    a.add_argument("--receipt", required=True)
    group = a.add_mutually_exclusive_group(required=True)
    group.add_argument("--capture")
    group.add_argument("--repo-root")
    args = a.parse_args(argv)
    try:
        archived = args.capture is not None
        result = review(_read_plan(args.dossier), args.expected_plan_sha256,
                        _read_receipt(args.receipt), root=args.capture if archived else args.repo_root,
                        mode="HISTORICAL_CAPTURE_ONLY" if archived else "LOCAL_MAIN_ONLY")
        print(json.dumps(result, sort_keys=True))
    except (Refusal, ValueError, TypeError, OSError, KeyError, RecursionError, EOFError):
        print('{"status":"UNVERIFIED","reason":"INPUT_OR_LITERAL_MISMATCH"}', file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
