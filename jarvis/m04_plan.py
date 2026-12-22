"""Run a frozen, manual comparison on a trusted local JARVIS copy.

An expected SHA-256 prevents changes to this request. It does not grant data
access, authenticate a principal, or make a historical capture current.
This module has no live GitHub, model, supervisor or task-management route.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import stat
import sys
from dataclasses import dataclass

from .core import Refusal, canonical, digest
from .m04_comparison import check_pair, compare_fr
from .m04_findings import owner_brief
from .memory import DocumentGrant, GitMemory, HEX64
from .model import strict_json
from .owner_document import REPOSITORY, capture_reader, inspect_documents

PLAN = "JARVIS-M04-OFFLINE-PLAN/1"
RECEIPT = "JARVIS-M04-OFFLINE-RECEIPT/1"
MAX_BYTES = 16_384
MODES = {"LOCAL_MAIN_ONLY", "HISTORICAL_CAPTURE_ONLY"}
KEYS = {"schema", "repository", "mode", "commit", "objective", "sources",
        "queries", "minimum_contents", "max_lines"}


def _require(ok, reason="M04_PLAN_FORMAT"):
    if not ok:
        raise Refusal(reason)


@dataclass(frozen=True)
class Plan:
    grant: DocumentGrant
    mode: str
    objective: str
    queries: tuple[str, ...]
    minimum_contents: int
    max_lines: int
    sha256: str


def parse_plan(raw, *, expected_plan_sha256):
    """Check the separately held pin before parsing. No token, root or command."""
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES
             and type(expected_plan_sha256) is str and HEX64.fullmatch(expected_plan_sha256)
             and digest(raw) == expected_plan_sha256, "M04_PLAN_PIN")
    body = strict_json(raw.decode("utf-8"))
    _require(type(body) is dict and body.keys() == KEYS
             and body["schema"] == PLAN and body["repository"] == REPOSITORY
             and type(body["mode"]) is str and body["mode"] in MODES
             and type(body["objective"]) is str and 0 < len(body["objective"]) <= 512
             and body["objective"].isprintable() and body["objective"].strip()
             and type(body["sources"]) is list and 1 <= len(body["sources"]) <= 8
             and type(body["queries"]) is list and 2 <= len(body["queries"]) <= 4
             and all(type(q) is str for q in body["queries"])
             and type(body["minimum_contents"]) is int
             and 1 <= body["minimum_contents"] <= len(body["sources"])
             and type(body["max_lines"]) is int and 1 <= body["max_lines"] <= 20)
    check_pair(body["queries"])
    _require(all(type(s) is dict and s.keys() == {"path", "blob"}
                 and all(type(x) is str for x in s.values()) for s in body["sources"]))
    grant = DocumentGrant("JARVIS", body["commit"],
                          tuple((s["path"], s["blob"]) for s in body["sources"]))
    return Plan(grant, body["mode"], body["objective"], tuple(body["queries"]),
                body["minimum_contents"], body["max_lines"], expected_plan_sha256)


def inspect_plan(raw, *, expected_plan_sha256, root, mode):
    """Use only the explicit copy selected by the operator, not a plan path."""
    plan = parse_plan(raw, expected_plan_sha256=expected_plan_sha256)
    _require(plan.mode == mode, "M04_PLAN_MODE")
    if mode == "HISTORICAL_CAPTURE_ONLY":
        reader = capture_reader(root, plan.grant)
    else:
        directory = Path(root)
        _require(directory.is_dir() and not directory.is_symlink(), "M04_PLAN_LOCAL_ROOT")
        directory = directory.resolve()
        reader = GitMemory(directory.parent, directory.name, plan.grant.project)
    observations = inspect_documents(reader, plan.grant, mode=mode, queries=plan.queries,
                                     limit=plan.max_lines)
    brief = owner_brief(observations, minimum_contents=plan.minimum_contents)
    parsed = dict(schema=RECEIPT, status="MANUAL_OFFLINE_COMPARISON_ONLY",
                  scope="NOT_A_RUNTIME_GRANT", repository=REPOSITORY,
                  project=plan.grant.project, commit=plan.grant.commit, mode=mode,
                  objective=plan.objective, plan_sha256=plan.sha256, total_bytes=observations["total_bytes"],
                  remote_freshness=observations["remote_freshness"], comparison=brief,
                  summary_fr=compare_fr(brief), authority_granted=False,
                  mission_qualified=False, task_finish="NOT_EXECUTED", model_used=False)
    # No absolute path, credential, page, or document excerpt is serialized.
    keys = ("path", "blob", "sha256", "bytes", "segments", "coverage")
    parsed["sources"] = [{k: row[k] for k in keys} for row in observations["sources"]]
    return dict(parsed, result_sha256=digest(canonical(parsed).encode("utf-8")))


def _read_plan(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        _require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX_BYTES, "M04_PLAN_FILE")
        return stream.read(MAX_BYTES + 1)


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, '{"status":"BLOCK","reason":"M04_PLAN_ARGUMENTS_INVALID"}\n')


def main(argv=None):
    parser = _Parser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--repo-root", help="explicit local JARVIS copy, main ref only")
    source.add_argument("--capture", help="explicit trusted capture")
    parser.add_argument("--plan", required=True, help="frozen request JSON file")
    parser.add_argument("--expected-plan-sha256", required=True, help="separately verified expected SHA-256")
    parser.add_argument("--texte", action="store_true", help="print the concise French result")
    args = parser.parse_args(argv)
    try:
        mode = "HISTORICAL_CAPTURE_ONLY" if args.capture is not None else "LOCAL_MAIN_ONLY"
        root = args.capture if args.capture is not None else args.repo_root
        result = inspect_plan(_read_plan(args.plan), expected_plan_sha256=args.expected_plan_sha256,
                              root=root, mode=mode)
        if args.texte:
            print(result["summary_fr"])
            print("Demande :", result["plan_sha256"])
            print("Résultat :", result["result_sha256"])
        else:
            print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except (Refusal, ValueError, TypeError, OSError, RecursionError, EOFError, KeyboardInterrupt):
        print('{"status":"BLOCK","reason":"M04_PLAN_OFFLINE_INSPECTION_REFUSED"}', file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
