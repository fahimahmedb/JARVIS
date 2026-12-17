"""Reviewable evidence cards for one already authorized offline dossier.

A policy pins source roles and line anchors selected before execution. An output
classifies the kind of literal support, not the truth of any claim. Neither a
successful check nor a SHA-256 authorizes a task or proves a live deployment.
"""
from __future__ import annotations

import argparse
import sys

from .core import Refusal, canonical, digest
from .m03_manual_handoff import bind
from .m04_dossier import inspect_dossier, parse_dossier
from .m04_plan import _read_plan
from .m06_literal_review import review
from .memory import HEX64, valid_document_query
from .model import strict_json

SCHEMA = "JARVIS-M04-EVIDENCE-POLICY/1"
OUTPUT = "JARVIS-M04-EVIDENCE-CARDS/1"
KINDS = {"REQUIREMENT": "SPECIFICATION", "ARCHIVED_TEST": "TEST_LOG"}
ROLES = frozenset({"SPECIFICATION", "TEST_LOG", "DELIVERY_INDEX", "CONTEXT"})


def need(ok, code):
    if not ok:
        raise Refusal(code)


def parse_policy(raw, pin, plan):
    need(type(raw) is bytes and 0 < len(raw) <= 16384
         and type(pin) is str and HEX64.fullmatch(pin) and digest(raw) == pin, "POLICY_PIN")
    body = strict_json(raw.decode("utf-8"))
    need(type(body) is dict and body.keys() == {"schema", "plan_sha256", "roles", "cards"}
         and body["schema"] == SCHEMA and body["plan_sha256"] == plan.sha256, "POLICY_PLAN")
    roles, cards = body["roles"], body["cards"]
    paths = {p.path: p.sha256 for p in plan.pieces}
    need(type(roles) is dict and roles.keys() <= paths.keys()
         and all(type(r) is str and r in ROLES for r in roles.values())
         and type(cards) is list and 1 <= len(cards) <= 12, "POLICY_FIELDS")
    # Identical content cannot gain a more probative role through a second name.
    by_hash = {}
    for path, sha in paths.items():
        role = roles.get(path, "CONTEXT")
        need(by_hash.setdefault(sha, role) == role, "SOURCE_ROLE_CONFLICT")

    ids = set()
    for c in cards:
        need(type(c) is dict and c.keys() == {"id", "kind", "anchor"}, "CARD_FIELDS")
        key, kind, anchor = c["id"], c["kind"], c["anchor"]
        need(type(key) is str and 0 < len(key) <= 64
             and all(x.isascii() and (x.isalnum() or x in "_-") for x in key)
             and key not in ids and type(kind) is str
             and (kind in KINDS or kind == "LIVE_OPERATION"), "CARD_ID_OR_KIND")
        ids.add(key)
        if kind == "LIVE_OPERATION":
            need(anchor is None, "OFFLINE_CANNOT_PROVE_LIVE")
            continue
        need(type(anchor) is dict and anchor.keys() == {"path", "query", "line"}
             and type(anchor["path"]) is str and anchor["path"] in paths
             and valid_document_query(anchor["query"])
             and type(anchor["line"]) is int and anchor["line"] > 0, "CARD_ANCHOR")

    return roles, cards


def project_cards(handoff, literal_check, policy_sha256, roles, cards):
    """Called only on the two recomputations produced inside run()."""
    scope = ("project", "commit", "mode", "plan_sha256")
    need(all(handoff[k] == literal_check[k] for k in scope)
         and handoff["result_sha256"] == literal_check["source_receipt_sha256"]
         and literal_check["status"] == "LITERAL_FIELDS_RECOMPUTED"
         and literal_check["semantic_claim"] == "UNKNOWN", "REVIEW_BINDING_MISMATCH")
    findings = {f["query"]: f for f in handoff["findings"]}
    output, matching_logs = [], set()
    for card in cards:
        kind, anchor = card["kind"], card["anchor"]
        evidence = None
        if kind == "LIVE_OPERATION":
            status = "NOT_ESTABLISHED_BY_OFFLINE_EVIDENCE"
        else:
            path, q, line = (anchor[k] for k in ("path", "query", "line"))
            f = findings.get(q)
            if roles.get(path) != KINDS[kind]:
                status = "SOURCE_KIND_MISMATCH"
            elif f is None or path in f["not_requested_paths"]:
                status = "NOT_REQUESTED"
            elif path in f["absent_paths"]:
                status = "NO_LITERAL_MATCH"
            else:
                ref = next((r for r in f["references"] if r["path"] == path), None)
                need(ref is not None, "REVIEW_ANCHOR_INCONSISTENT")
                if line not in ref["lines_shown"]:
                    status = "LINE_NOT_RETAINED"
                else:
                    status = "LITERAL_ANCHOR_VERIFIED_SEMANTIC_REVIEW_NEEDED"
                    evidence = {**anchor, "blob": ref["blob"], "source_sha256": ref["source_sha256"]}
                    if kind == "ARCHIVED_TEST":
                        matching_logs.add(ref["source_sha256"])
        output.append(dict(id=card["id"], kind=kind, status=status, evidence=evidence))
    brief = dict(
        schema=OUTPUT, status="EVIDENCE_ROUTED",
        **{k: handoff[k] for k in scope}, source_receipt_sha256=handoff["result_sha256"],
        handoff_sha256=handoff["handoff_sha256"],
        literal_review_sha256=digest(canonical(literal_check).encode("utf-8")),
        policy_sha256=policy_sha256, cards=output,
        distinct_matching_log_contents=len(matching_logs),
        independent_test_executions="UNKNOWN", semantic_claim="UNKNOWN",
        live_activation="NOT_ESTABLISHED", task_finish="NOT_EXECUTED", model_used=False)
    return dict(brief, report_sha256=digest(canonical(brief).encode("utf-8")))


def run(plan_bytes, plan_pin, policy_bytes, policy_pin, *, root, mode):
    plan = parse_dossier(plan_bytes, expected_plan_sha256=plan_pin)
    roles, cards = parse_policy(policy_bytes, policy_pin, plan)
    receipt = inspect_dossier(plan_bytes, expected_plan_sha256=plan_pin, root=root, mode=mode)
    wire = canonical(receipt).encode("utf-8")
    binding = bind(plan_bytes, plan_pin, wire)
    literal = review(plan_bytes, plan_pin, wire, root=root, mode=mode)
    return project_cards(binding, literal, policy_pin, roles, cards)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--dossier", required=True)
    a.add_argument("--expected-plan-sha256", required=True)
    a.add_argument("--policy", required=True)
    a.add_argument("--expected-policy-sha256", required=True)
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument("--capture", help="already authorized offline capture")
    g.add_argument("--repo-root", help="already authorized local Git repository")
    args = a.parse_args(argv)
    historical = args.capture is not None
    try:
        out = run(_read_plan(args.dossier), args.expected_plan_sha256,
                  _read_plan(args.policy), args.expected_policy_sha256,
                  root=args.capture if historical else args.repo_root,
                  mode="HISTORICAL_CAPTURE_ONLY" if historical else "LOCAL_MAIN_ONLY")
    except (Refusal, ValueError, UnicodeError, KeyError, TypeError, OSError, RecursionError, EOFError):
        print("Input or review mismatch: no evidence cards issued.", file=sys.stderr)
        return 2
    print(canonical(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
