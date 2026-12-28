"""Bind a synthetic inspect_plan observation to its pinned plan and mode.

The projection is a local DEV observation of an offline inspection result. It
never converts a local or historical read into a distant verification: any plan,
mode, freshness, authority or review discrepancy raises an explicit Refusal
instead of a silent downgrade. No network, model or grant route exists here.
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from jarvis.core import Refusal, canonical, digest
from jarvis.github_document import MAX_RESPONSE_BYTES
from jarvis.m04_comparison import compare_fr
from jarvis.m04_plan import MAX_BYTES, MODES, RECEIPT, parse_plan
from jarvis.memory import HEX64
from jarvis.model import strict_json
from jarvis.owner_document import REPOSITORY

SCHEMA = "JARVIS-M04-OBSERVATION-PROJECTION/1"
NOT_ESTABLISHED = "NOT_ESTABLISHED_BY_THIS_COMMAND"
PROVENANCE = {
    "LOCAL_MAIN_ONLY": "LOCAL_GIT_MEMORY_MAIN_ONLY",
    "HISTORICAL_CAPTURE_ONLY": "HISTORICAL_CAPTURE_READER_ONLY",
}
OBSERVED_KEYS = frozenset({
    "schema", "status", "scope", "repository", "project", "commit", "mode",
    "objective", "plan_sha256", "total_bytes", "remote_freshness",
    "comparison", "summary_fr", "authority_granted", "mission_qualified",
    "task_finish", "model_used", "sources", "result_sha256",
})
SOURCE_KEYS = frozenset({"path", "blob", "sha256", "bytes", "segments", "coverage"})
PROJECTION_KEYS = frozenset({
    "schema", "status", "mode", "provenance", "verification_scope",
    "distant_verification", "plan_sha256", "project", "commit", "objective",
    "observed_result_sha256", "authority_granted", "mission_qualified",
    "task_finish", "model_used", "projection_sha256",
})


def _check_sources(sources, plan):
    pinned = set(plan.grant.sources)
    if type(sources) is not list or len(sources) != len(pinned):
        raise Refusal("M04_PROJECTION_SOURCE_MISMATCH")
    seen = set()
    for row in sources:
        if (type(row) is not dict or set(row) != SOURCE_KEYS
                or type(row["path"]) is not str or type(row["blob"]) is not str
                or row["coverage"] != "COMPLETE_VERIFIED"
                or type(row["bytes"]) is not int or row["bytes"] < 0
                or type(row["segments"]) is not int or row["segments"] < 0
                or not isinstance(row["sha256"], str) or not HEX64.fullmatch(row["sha256"])
                or (row["path"], row["blob"]) not in pinned
                or (row["path"], row["blob"]) in seen):
            raise Refusal("M04_PROJECTION_SOURCE_MISMATCH")
        seen.add((row["path"], row["blob"]))
    if seen != pinned:
        raise Refusal("M04_PROJECTION_SOURCE_MISMATCH")


def _queries_bound(findings, queries):
    return (type(findings) is list and len(findings) == len(queries)
            and all(type(item) is dict and item.get("query") == query
                    for item, query in zip(findings, queries)))


def project_observation(plan_raw, *, expected_plan_sha256, mode, observed):
    """Project one inspect_plan result, bound to the pinned plan and declared mode.

    Each discrepancy is explicit; nothing observed here is a qualification or a
    distant verification of the local or historical inspection.
    """
    if type(mode) is not str or not mode:
        raise Refusal("M04_PROJECTION_MODE_MISSING")
    if mode not in MODES:
        raise Refusal("M04_PROJECTION_MODE_UNKNOWN")
    plan = parse_plan(plan_raw, expected_plan_sha256=expected_plan_sha256)
    if plan.mode != mode:
        raise Refusal("M04_PROJECTION_MODE_PLAN_MISMATCH")
    if type(observed) is not dict:
        raise Refusal("M04_PROJECTION_OBSERVED_INVALID")
    if set(observed) != OBSERVED_KEYS:
        raise Refusal("M04_PROJECTION_OBSERVED_SHAPE")
    if (observed["schema"] != RECEIPT
            or observed["status"] != "MANUAL_OFFLINE_COMPARISON_ONLY"
            or observed["scope"] != "NOT_A_RUNTIME_GRANT"
            or observed["repository"] != REPOSITORY
            or type(observed["total_bytes"]) is not int
            or observed["total_bytes"] < 0):
        raise Refusal("M04_PROJECTION_OBSERVED_IDENTITY")
    body = {key: observed[key] for key in OBSERVED_KEYS if key != "result_sha256"}
    try:
        sealed = digest(canonical(body).encode("utf-8"))
    except (TypeError, ValueError, RecursionError):
        sealed = None
    if type(observed["result_sha256"]) is not str or observed["result_sha256"] != sealed:
        raise Refusal("M04_PROJECTION_RESULT_DIGEST_MISMATCH")
    if observed["mode"] != mode:
        raise Refusal("M04_PROJECTION_OBSERVED_MODE_MISMATCH")
    if (observed["plan_sha256"] != plan.sha256
            or observed["objective"] != plan.objective
            or observed["project"] != plan.grant.project
            or observed["commit"] != plan.grant.commit):
        raise Refusal("M04_PROJECTION_PLAN_MISMATCH")
    _check_sources(observed["sources"], plan)
    brief = observed["comparison"]
    if (type(brief) is not dict
            or brief.get("mode") != mode
            or brief.get("project") != plan.grant.project
            or brief.get("commit") != plan.grant.commit
            or brief.get("minimum_distinct_contents") != plan.minimum_contents
            or not _queries_bound(brief.get("findings"), plan.queries)):
        raise Refusal("M04_PROJECTION_BRIEF_MISMATCH")
    if (observed["authority_granted"] is not False
            or observed["mission_qualified"] is not False
            or observed["task_finish"] != "NOT_EXECUTED"
            or observed["model_used"] is not False):
        raise Refusal("M04_PROJECTION_AUTHORITY_CLAIM_REFUSED")
    if observed["remote_freshness"] != NOT_ESTABLISHED:
        raise Refusal("M04_PROJECTION_REMOTE_CLAIM_REFUSED")
    if (brief.get("review") != "NO_INDEPENDENT_REVIEW"
            or brief.get("independence") != "UNKNOWN"
            or brief.get("semantic_claim") != "UNKNOWN"
            or brief.get("current_authority") != "NOT_ESTABLISHED"
            or brief.get("task_finish") != "NOT_EXECUTED"
            or brief.get("authority_granted") is not False):
        raise Refusal("M04_PROJECTION_REVIEW_CLAIM_REFUSED")
    try:
        summary = compare_fr(brief)
    except (Refusal, KeyError, TypeError, ValueError):
        raise Refusal("M04_PROJECTION_SUMMARY_UNREPRODUCIBLE") from None
    if observed["summary_fr"] != summary:
        raise Refusal("M04_PROJECTION_SUMMARY_UNREPRODUCIBLE")
    projection = {
        "schema": SCHEMA,
        "status": "PROJECTED",
        "mode": mode,
        "provenance": PROVENANCE[mode],
        "verification_scope": "LOCAL_INSPECTION_ONLY",
        "distant_verification": "NOT_ESTABLISHED",
        "plan_sha256": plan.sha256,
        "project": plan.grant.project,
        "commit": plan.grant.commit,
        "objective": plan.objective,
        "observed_result_sha256": observed["result_sha256"],
        "authority_granted": False,
        "mission_qualified": False,
        "task_finish": "NOT_EXECUTED",
        "model_used": False,
    }
    return dict(projection, projection_sha256=digest(canonical(projection).encode("utf-8")))


def _read(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise Refusal("M04_PROJECTION_INPUT_FILE")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise Refusal("M04_PROJECTION_INPUT_FILE")
    return data


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, '{"status":"BLOCK","reason":"M04_PROJECTION_ARGUMENTS_INVALID"}\n')


def main(argv=None):
    parser = _Parser(description=__doc__)
    parser.add_argument("--plan", required=True, help="frozen plan JSON file")
    parser.add_argument("--expected-plan-sha256", required=True, help="separately verified pin")
    parser.add_argument("--observed", required=True, help="inspect_plan result JSON file")
    parser.add_argument("--mode", required=True, help="declared inspection mode")
    args = parser.parse_args(argv)
    try:
        plan_raw = _read(args.plan, MAX_BYTES)
        observed = strict_json(_read(args.observed, MAX_RESPONSE_BYTES))
        result = project_observation(plan_raw, expected_plan_sha256=args.expected_plan_sha256,
                                     mode=args.mode, observed=observed)
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except (Refusal, ValueError, TypeError, OSError, RecursionError, EOFError, KeyboardInterrupt):
        print('{"status":"BLOCK","reason":"M04_PROJECTION_REFUSED"}', file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
