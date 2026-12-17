"""Run a pinned M04 documentary read, bind its receipt, then check it independently.

Offline only. An operator must already be authorized to read the selected
files locally. No queue, network, model, lease, or third-party notification.
The output contains only counts and digests, not extracts, queries or paths.
"""
from __future__ import annotations

import argparse
import sys
from .core import Refusal, canonical, digest
from .m04_dossier import inspect_dossier
from .m04_plan import _read_plan
from .m03_manual_handoff import bind, need
from .m06_literal_review import review


def run(plan_bytes, pin, *, root, mode):
    receipt = inspect_dossier(plan_bytes, expected_plan_sha256=pin, root=root, mode=mode)
    wire = canonical(receipt).encode("utf-8")
    handoff = bind(plan_bytes, pin, wire)
    check = review(plan_bytes, pin, wire, root=root, mode=mode)
    need(handoff["result_sha256"] == check["source_receipt_sha256"]
         and handoff["plan_sha256"] == check["plan_sha256"] == pin
         and (handoff["project"], handoff["commit"], handoff["mode"]) ==
             (check["project"], check["commit"], check["mode"])
         and check["status"] == "LITERAL_FIELDS_RECOMPUTED", "CROSS_REVIEW")
    report = dict(schema="JARVIS-M03-MANUAL-READ-AND-REVIEW/1",
                  status="LITERAL_FIELDS_RECOMPUTED", mode=mode,
                  project=check["project"], commit=check["commit"], plan_sha256=pin,
                  source_receipt_sha256=check["source_receipt_sha256"],
                  handoff_sha256=handoff["handoff_sha256"],
                  literal_review_sha256=digest(canonical(check).encode("utf-8")),
                  counts={k:check[k] for k in ("paths","distinct_contents","queries","references",
                                                "displayed_coordinates","bytes")},
                  semantic_claim="UNKNOWN", independent_authorship="UNKNOWN",
                  summary_fr_reviewed=False, profile_screen_reviewed=False,
                  remote_freshness="NOT_ESTABLISHED_BY_THIS_COMMAND",
                  authority_granted=False, mission_qualified=False,
                  task_finish="NOT_EXECUTED", model_used=False)
    return dict(report, report_sha256=digest(canonical(report).encode("utf-8")))


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--plan", required=True)
    a.add_argument("--expected-plan-sha256", required=True)
    mode = a.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", help="already authorized offline capture")
    mode.add_argument("--repo-root", help="already authorized local Git repository")
    args = a.parse_args(argv)
    historical = args.capture is not None
    try:
        out = run(_read_plan(args.plan), args.expected_plan_sha256,
                  root=args.capture if historical else args.repo_root,
                  mode="HISTORICAL_CAPTURE_ONLY" if historical else "LOCAL_MAIN_ONLY")
    except (Refusal, ValueError, UnicodeError, KeyError, TypeError, OSError, RecursionError, EOFError):
        print("Input or review mismatch: no completion report issued.", file=sys.stderr)
        return 2
    print(canonical(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
