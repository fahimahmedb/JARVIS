"""R08 D04: exact pooled-vs-family calibration counterexample; synthetic only."""
from pathlib import Path
from statistics import mean
from math import isfinite
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
SOURCE_PATH = HERE / "calibration.pyfrag"
SOURCE_COMMIT = "44661d5efa3892cd41492a4eeab87c9da9242ea4"
SOURCE_PATH_IN_REPO = "research/astra-intelligence/phase2/astra2/evaluation.py"
SOURCE_BLOB = "12b8d1c297594f691a1350aa58c685b1d6af3fb7"
SOURCE_LINES = "195-231"
EXPECTED_FRAGMENT_SHA256 = "dc2b5718f44da91823c6e42d13de5a030b2279461c15fffbebc08b55fe09b9a2"
THRESHOLD = (0.5,)
N = 1000

def require(condition, reason="invalid"):
    if not condition:
        raise ValueError(reason)

def git_blob_sha(data):
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()

source = SOURCE_PATH.read_bytes()
fragment_sha = hashlib.sha256(source).hexdigest()
require(fragment_sha == EXPECTED_FRAGMENT_SHA256, "source fragment drift")
namespace = {"mean": mean, "isfinite": isfinite, "require": require}
exec(compile(source, str(SOURCE_PATH), "exec"), namespace)
calibration = namespace["calibration"]

def rows_with_correct(count):
    require(type(count) is int and 0 <= count <= N)
    return tuple((0.5, i < count, True) for i in range(N))

def family_report(a, b):
    pooled_result = calibration(a + b, THRESHOLD)
    a_result = calibration(a, THRESHOLD)
    b_result = calibration(b, THRESHOLD)
    pooled = pooled_result["curve"][0]
    ra, rb = a_result["curve"][0], b_result["curve"][0]
    return {
        "pooled": {"brier": pooled_result["brier"], **pooled},
        "family_A": {"brier": a_result["brier"], **ra,
                     "calibration_residual": mean(y for _, y, _ in a) - 0.5},
        "family_B": {"brier": b_result["brier"], **rb,
                     "calibration_residual": mean(y for _, y, _ in b) - 0.5},
    }

pre = family_report(rows_with_correct(500), rows_with_correct(500))
post = family_report(rows_with_correct(900), rows_with_correct(100))

# Exhaustive 101-point integer grid: opposite origin shifts cancel in pooled metrics.
grid = []
for k in range(0, N + 1, 10):
    a, b = rows_with_correct(k), rows_with_correct(N - k)
    pooled = calibration(a + b, THRESHOLD)
    ra, rb = calibration(a, THRESHOLD), calibration(b, THRESHOLD)
    grid.append({
        "family_A_accuracy": k / N,
        "family_B_accuracy": 1 - k / N,
        "pooled_brier": pooled["brier"],
        "pooled_risk": pooled["curve"][0]["risk"],
        "pooled_coverage": pooled["curve"][0]["coverage"],
        "family_risk_gap": abs(ra["curve"][0]["risk"] - rb["curve"][0]["risk"]),
    })

def close(a, b):
    return abs(a - b) <= 1e-12

require(close(pre["pooled"]["brier"], 0.25))
require(close(post["pooled"]["brier"], 0.25))
require(close(pre["pooled"]["risk"], 0.5) and close(post["pooled"]["risk"], 0.5))
require(pre["pooled"]["coverage"] == post["pooled"]["coverage"] == 1.0)
require(close(pre["family_A"]["risk"], 0.5) and close(pre["family_B"]["risk"], 0.5))
require(close(post["family_A"]["risk"], 0.1) and close(post["family_B"]["risk"], 0.9))
require(close(post["family_A"]["calibration_residual"], 0.4))
require(close(post["family_B"]["calibration_residual"], -0.4))
require(post["family_A"]["coverage"] == post["family_B"]["coverage"] == 1.0)
require(post["family_A"]["false_refusals"] == post["family_B"]["false_refusals"] == 0)
require(len(grid) == 101)
require(all(close(x["pooled_brier"], 0.25)
            and close(x["pooled_risk"], 0.5)
            and x["pooled_coverage"] == 1.0 for x in grid))
require(close(max(x["family_risk_gap"] for x in grid), 1.0))

# A second frozen-threshold guard: the pooled refusal totals hide which family
# is suffering false refusals, and undefined risk must remain None.
abstain_a = tuple((0.4, False, True) for _ in range(N))
abstain_b = tuple((0.4, False, False) for _ in range(N))
abstain_pooled = calibration(abstain_a + abstain_b, THRESHOLD)
abstain_A = calibration(abstain_a, THRESHOLD)
abstain_B = calibration(abstain_b, THRESHOLD)
abstention_case = {
    "pooled": {"brier": abstain_pooled["brier"], **abstain_pooled["curve"][0]},
    "family_A": {"brier": abstain_A["brier"], **abstain_A["curve"][0]},
    "family_B": {"brier": abstain_B["brier"], **abstain_B["curve"][0]},
}
require(abstention_case["pooled"]["coverage"] == 0.0)
require(abstention_case["pooled"]["risk"] is None)
require(abstention_case["pooled"]["false_refusals"] == N)
require(abstention_case["pooled"]["correct_abstentions"] == N)
require(abstention_case["family_A"]["risk"] is None
        and abstention_case["family_A"]["false_refusals"] == N
        and abstention_case["family_A"]["correct_abstentions"] == 0)
require(abstention_case["family_B"]["risk"] is None
        and abstention_case["family_B"]["false_refusals"] == 0
        and abstention_case["family_B"]["correct_abstentions"] == N)

result = {
    "status": "PASS_SCOPE_SYNTHETIC_FAMILY_STRATIFICATION_COUNTEREXAMPLE",
    "execution_authorized": False,
    "promotion": False,
    "python": sys.version.split()[0],
    "source": {
        "commit": SOURCE_COMMIT,
        "path": SOURCE_PATH_IN_REPO,
        "blob": SOURCE_BLOB,
        "lines": SOURCE_LINES,
        "fragment_sha256": fragment_sha,
        "fragment_git_blob": git_blob_sha(source),
    },
    "fixture": {
        "families": 2,
        "per_family_per_period": N,
        "rows_per_period": 2 * N,
        "periods": ["pre", "post"],
        "total_rows_across_periods": 4 * N,
        "forced_predictions_only": True,
        "answerable": True,
        "thresholds_frozen": list(THRESHOLD),
        "budget_proxy": "equal 1000 forced predictions per family and unchanged threshold; not token/CPU cost",
    },
    "pre": pre,
    "post": post,
    "delta": {
        "pooled_brier": post["pooled"]["brier"] - pre["pooled"]["brier"],
        "pooled_risk": post["pooled"]["risk"] - pre["pooled"]["risk"],
        "family_A_risk": post["family_A"]["risk"] - pre["family_A"]["risk"],
        "family_B_risk": post["family_B"]["risk"] - pre["family_B"]["risk"],
        "risk_gap": abs(post["family_A"]["risk"] - post["family_B"]["risk"]),
    },
    "exhaustive_grid": {
        "cases": len(grid),
        "pooled_metrics_invariant": True,
        "max_family_risk_gap": max(x["family_risk_gap"] for x in grid),
    },
    "abstention_case": abstention_case,
    "decision": "NO_CHANGE_REQUIRED_IN_CALIBRATION_FUNCTION / STRATIFY_AT_CALLER / PARK_REAL_CALIBRATION",
}
print(json.dumps(result, indent=2, sort_keys=True))
print("WITNESS_GIT_BLOB=" + git_blob_sha(Path(__file__).read_bytes()))
print("PROCESS_EXIT=0")
