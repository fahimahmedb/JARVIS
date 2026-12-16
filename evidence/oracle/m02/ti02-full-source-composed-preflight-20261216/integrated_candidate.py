#!/usr/bin/env python3
"""Evidence-only TI02 composition using the exact full source check_pair()."""
import importlib.util
import math
from pathlib import Path

SOURCE_COMMIT = "e9fa950ed6deedc376162b08376468345c5f4ff1"
SOURCE_BLOB = "5747a1a26a902e3fed55b94579002261f622943b"
COMPOSED_PREFLIGHT_COMMIT = "e7424cacd3715e98a570dcb8234a8b9e4aacae44"
INDEPENDENT_REVIEW_COMMIT = "fd9354783956e9e46a79873338ec7098fbaf28d2"

ROOT = Path(__file__).resolve().parents[4]
SOURCE_PATH = ROOT / "evidence/oracle/m02/ti02-full-cost-ledger-contract-20261216/challenge.py"
_spec = importlib.util.spec_from_file_location("ti02_full_cost_ledger_source", SOURCE_PATH)
if _spec is None or _spec.loader is None:
    raise RuntimeError(f"cannot load pinned TI02 source: {SOURCE_PATH}")
source = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(source)

VALID_VERDICTS = {"PASS", "FAIL", "UNKNOWN"}
VALID_ORACLES = {"deterministic_test", "blind_human", "primary_source"}


def composed_preflight(run):
    if not isinstance(run, dict):
        return "UNKNOWN_RUN_SHAPE"
    budget = run.get("budget")
    if not isinstance(budget, dict):
        return "UNKNOWN_BUDGET_CAP"
    cost = budget.get("external_cost_eur")
    if type(cost) not in (int, float):
        return "UNKNOWN_BUDGET_CAP"
    if isinstance(cost, float) and not math.isfinite(cost):
        return "UNKNOWN_BUDGET_CAP"
    if cost != 0.0:
        return "BLOCK_NONZERO_EXTERNAL_COST"
    quality = run.get("quality")
    if not isinstance(quality, dict):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    verdict = quality.get("verdict")
    oracle_kind = quality.get("oracle_kind")
    if not isinstance(verdict, str) or not isinstance(oracle_kind, str):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    if verdict not in VALID_VERDICTS or oracle_kind not in VALID_ORACLES:
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    return "PASS_PREFLIGHT"


def check_pair_with_composed_preflight(pair):
    if not isinstance(pair, dict) or set(pair) != {"baseline", "candidate"}:
        return "UNKNOWN_PAIR_SHAPE"
    for run in (pair["baseline"], pair["candidate"]):
        result = composed_preflight(run)
        if result != "PASS_PREFLIGHT":
            return result
    # Critical distinction: delegate to the exact full-source check_pair(), not
    # the reduced source_check_pair() fragment from the earlier candidate.
    return source.check_pair(pair)
