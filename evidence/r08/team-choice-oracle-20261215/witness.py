"""R08 G01: exhaustive collective-team dominance oracle; test doubles only."""
from pathlib import Path
from dataclasses import dataclass
from itertools import product
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
SOURCE_PATH = HERE / "team_choice.pyfrag"
SOURCE_COMMIT = "44661d5efa3892cd41492a4eeab87c9da9242ea4"
SOURCE_PATH_IN_REPO = "research/astra-intelligence/phase3/astra3/team.py"
SOURCE_BLOB = "e473156d8d909c3ccc307eb9da928b2ab7ab143e"
SOURCE_LINES = "10-105"
EXPECTED_FRAGMENT_SHA256 = "c6ef441f36b0e589d9c36a00ae862d1d85970fac0f2f879f3dc432fe532c5648"
EFFORT_STATUS = "CONSIDER"

def require(condition, reason="invalid"):
    if not condition:
        raise ValueError(reason)

def label(value):
    return type(value) is str and 0 < len(value) <= 256 and bool(value.strip())

def natural(value):
    return type(value) is int and 0 <= value <= 10**9

def git_blob_sha(data):
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()

@dataclass(frozen=True)
class Bid:
    producer: str
    method: str
    quality_floor: int
    cost: tuple
    qualified: bool

def effort(*args, **kwargs):
    return {"status": EFFORT_STATUS, "lower": 0.25}

def assign(work, pool, *, envelope, reserve, handoff, capacities, reviewer):
    """Test double: enumerate every producer assignment, no resource accounting."""
    tasks = tuple(sorted(work))
    options = []
    for combination in product(*(pool[task] for task in tasks)):
        plan = tuple((task, bid.producer, bid.method)
                     for task, bid in zip(tasks, combination))
        quality = tuple(bid.quality_floor for bid in combination)
        options.append((plan, (1, 1, 1), quality))
    return {"status": "DEV_ADVICE", "options": options}

source = SOURCE_PATH.read_bytes()
fragment_sha = hashlib.sha256(source).hexdigest()
require(fragment_sha == EXPECTED_FRAGMENT_SHA256, "team source fragment drift")
namespace = {
    "dataclass": dataclass,
    "Bid": Bid,
    "assign": assign,
    "effort": effort,
    "label": label,
    "natural": natural,
    "require": require,
}
exec(compile(source, str(SOURCE_PATH), "exec"), namespace)
Evidence = namespace["Evidence"]
choose = namespace["choose"]

def args_for(scores, producers=("A", "B")):
    tasks = ("t1", "t2")
    work = {task: (f"deliver-{task}", ()) for task in tasks}
    bids = {}
    for i, task in enumerate(tasks):
        bids[task] = tuple(
            Bid(p, f"method-{p}", scores[p][i], (1, 1, 1), True)
            for p in producers
        )
    lineage = {p: frozenset({f"origin-{p}"}) for p in producers}
    lineage["R"] = frozenset({"origin-R"})
    return {
        "work": work,
        "bids": bids,
        "envelope": (9, 9, 9),
        "reserve": (0, 0, 0),
        "handoff": (0, 0, 0),
        "capacities": {p: 2 for p in producers},
        "reviewer": ("R", "review", (1, 1, 1)),
        "lineage": lineage,
        "evidence": Evidence((), "target", "frozen-policy", 0.1, 0.05, True, True),
        "running": True,
        "current": True,
    }

def strictly_dominates_every(team_quality, solo_qualities):
    # Independent oracle: check each solo separately, not via a coordinatewise max.
    for solo in solo_qualities:
        if not all(t >= s for t, s in zip(team_quality, solo)):
            return False
        if not any(t > s for t, s in zip(team_quality, solo)):
            return False
    return True

def expected_mixed(scores, producers):
    solos = [scores[p] for p in producers]
    plans = []
    for first in producers:
        for second in producers:
            if first == second:
                continue
            quality = (scores[first][0], scores[second][1])
            if strictly_dominates_every(quality, solos):
                plans.append((quality, (first, second)))
    return plans

def main():
    counts = {"KEEP_SOLO": 0, "CONSIDER_TEAM": 0, "PREFERENCE_REQUIRED": 0}
    checked = 0
    for qa in product(range(3), repeat=2):
        for qb in product(range(3), repeat=2):
            scores = {"A": qa, "B": qb}
            expected = expected_mixed(scores, ("A", "B"))
            out = choose(**args_for(scores))
            expected_status = ("KEEP_SOLO" if not expected else
                               "CONSIDER_TEAM" if len(expected) == 1 else
                               "PREFERENCE_REQUIRED")
            require(out["status"] == expected_status,
                    f"oracle mismatch scores={scores} expected={expected} out={out}")
            require(out["execution_authorized"] is False)
            if not expected:
                require(out["solo_upper"] == tuple(max(x[i] for x in (qa, qb)) for i in range(2)))
            elif len(expected) == 1:
                require(out["quality"] == expected[0][0])
                require(tuple(x[1] for x in out["team"]) == expected[0][1])
            else:
                actual = [(tuple(x[0]), tuple(row[2][1] for row in x[2])) for x in out["options"]]
                require(sorted(actual) == sorted(expected))
            counts[expected_status] += 1
            checked += 1

    # Multiple non-dominated team plans must request a preference, never pick arbitrarily.
    multi = {"A": (2, 0), "B": (0, 2), "C": (2, 1), "D": (1, 2)}
    expected = expected_mixed(multi, tuple(multi))
    out = choose(**args_for(multi, tuple(multi)))
    require(len(expected) == 4 and out["status"] == "PREFERENCE_REQUIRED")
    require(len(out["options"]) == 4)
    require(out["execution_authorized"] is False)

    # A reviewer sharing all candidate evidence is not independent.
    no_reviewer = args_for({"A": (2, 0), "B": (0, 2)})
    no_reviewer["lineage"]["R"] = frozenset({"origin-A", "origin-B"})
    require(choose(**no_reviewer)["status"] == "NO_INDEPENDENT_REVIEW")

    # Producer aliases cannot create independent team capacity.
    alias = args_for({"A": (2, 0), "B": (0, 2)})
    alias["lineage"]["B"] = frozenset({"origin-A"})
    require(choose(**alias)["status"] == "RECONCILE_ORIGINS")

    # If no solo producer can cover every task, collective superiority is unknown.
    no_solo = args_for({"A": (2, 0), "B": (0, 2)})
    no_solo["bids"] = {
        "t1": (Bid("A", "method-A", 2, (1, 1, 1), True),),
        "t2": (Bid("B", "method-B", 2, (1, 1, 1), True),),
    }
    require(choose(**no_solo)["status"] == "NO_SOLO_COMPARISON")

    # Missing or adverse held-out support never promotes a strong-looking team.
    no_evidence = args_for({"A": (2, 0), "B": (0, 2)})
    no_evidence["evidence"] = None
    require(choose(**no_evidence)["status"] == "KEEP_SOLO")
    global EFFORT_STATUS
    EFFORT_STATUS = "BLOCK"
    blocked_evidence = choose(**args_for({"A": (2, 0), "B": (0, 2)}))
    require(blocked_evidence["status"] == "KEEP_SOLO" and blocked_evidence["reason"] == "BLOCK")
    EFFORT_STATUS = "CONSIDER"

    stop = args_for({"A": (2, 0), "B": (0, 2)})
    stop["running"] = False
    require(choose(**stop)["status"] == "STOP")
    stale = args_for({"A": (2, 0), "B": (0, 2)})
    stale["current"] = False
    require(choose(**stale)["status"] == "UNKNOWN")

    return {
        "status": "PASS_SCOPE_G01_COLLECTIVE_DOMINANCE_ORACLE",
        "execution_authorized": False,
        "promotion": False,
        "source": {
            "commit": SOURCE_COMMIT,
            "path": SOURCE_PATH_IN_REPO,
            "blob": SOURCE_BLOB,
            "lines": SOURCE_LINES,
            "fragment_sha256": fragment_sha,
            "fragment_git_blob": git_blob_sha(source),
        },
        "exhaustive": {
            "solo_vector_domain": [0, 1, 2],
            "two_producers_two_tasks": checked,
            "status_counts": counts,
            "oracle": "per-solo strict coordinatewise dominance",
        },
        "guards": {
            "count": 8,
            "multiple_strong_teams_preference_required": len(expected),
            "reviewer_origin_overlap": "NO_INDEPENDENT_REVIEW",
            "producer_origin_alias": "RECONCILE_ORIGINS",
            "no_complete_solo": "NO_SOLO_COMPARISON",
            "missing_holdout": "KEEP_SOLO",
            "adverse_holdout": "KEEP_SOLO",
            "stop": "STOP",
            "stale_state": "UNKNOWN",
        },
        "scope": "exact choose/_known source; assign and effort are explicit test doubles; no resource-cost or holdout calibration qualification",
    }

if __name__ == "__main__":
    result = main()
    print(json.dumps(result, indent=2, sort_keys=True))
    print("WITNESS_GIT_BLOB=" + git_blob_sha(Path(__file__).read_bytes()))
    print("PROCESS_EXIT=0")
