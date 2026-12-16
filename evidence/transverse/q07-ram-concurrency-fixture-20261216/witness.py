"""Synthetic Q07 RAM-admission exercise; no memory stress or process launch."""

from copy import deepcopy

BASE = dict(total_mib=512, baseline_mib=64, safety_mib=64,
            active_jobs=[{"job_id":"job-A", "group":"model-eval", "memory_mib":350}])


def exact_nonnegative_int(value):
    return type(value) is int and value >= 0


def decide(snapshot, request):
    out = dict(status="BLOCK", launch=False, headroom_mib=None,
               no_second_heavy_job=True)
    if type(snapshot) is not dict:
        out["status"] = "BLOCK_INVALID_SNAPSHOT"
        return out
    if type(request) is not dict:
        out["status"] = "BLOCK_INVALID_REQUEST_IDENTITY"
        return out
    for key in ("total_mib", "baseline_mib", "safety_mib"):
        if not exact_nonnegative_int(snapshot.get(key)):
            out["status"] = "BLOCK_INVALID_BUDGET"
            return out
    jobs = snapshot.get("active_jobs")
    if type(jobs) is not list:
        out["status"] = "BLOCK_INVALID_ACTIVE_LEDGER"
        return out
    if not all(type(request.get(k)) is str and request.get(k) for k in ("job_id", "group")):
        out["status"] = "BLOCK_INVALID_REQUEST_IDENTITY"
        return out
    demand = request.get("memory_mib")
    if demand is None:
        out["status"] = "BLOCK_UNKNOWN_DEMAND"
        return out
    if not exact_nonnegative_int(demand):
        out["status"] = "BLOCK_INVALID_DEMAND"
        return out

    ids, used, groups = set(), 0, set()
    for job in jobs:
        if type(job) is not dict:
            out["status"] = "BLOCK_INVALID_ACTIVE_LEDGER"
            return out
        job_id, group = job.get("job_id"), job.get("group")
        if type(job_id) is not str or not job_id or type(group) is not str or not group:
            out["status"] = "BLOCK_INVALID_ACTIVE_LEDGER"
            return out
        if job_id in ids:
            out["status"] = "BLOCK_DUPLICATE_ACTIVE_ID"
            return out
        ids.add(job_id)
        groups.add(group)
        memory = job.get("memory_mib")
        if memory is None:
            out["status"] = "BLOCK_UNKNOWN_ACTIVE_USAGE"
            return out
        if not exact_nonnegative_int(memory):
            out["status"] = "BLOCK_INVALID_ACTIVE_USAGE"
            return out
        used += memory

    if request["job_id"] in ids:
        out["status"] = "BLOCK_DUPLICATE_JOB"
        return out
    if request["group"] in groups:
        out["status"] = "BLOCK_RESOURCE_GROUP_CONFLICT"
        return out

    committed = snapshot["baseline_mib"] + snapshot["safety_mib"] + used
    if committed > snapshot["total_mib"]:
        out["status"] = "BLOCK_OVERCOMMITTED"
        return out
    headroom = snapshot["total_mib"] - committed
    out["headroom_mib"] = headroom
    if demand > headroom:
        out["status"] = "BLOCK_RAM_HEADROOM"
        return out
    out["status"] = "ADMIT_SYNTHETIC_FIXTURE_ONLY"
    return out


HEAVY = {"job_id":"job-B", "group":"model-eval", "memory_mib":128}
SMALL = {"job_id":"job-C", "group":"docs-check", "memory_mib":16}
CASES = [
    ("same resource group", {}, HEAVY, "BLOCK_RESOURCE_GROUP_CONFLICT"),
    ("disjoint small test", {}, SMALL, "ADMIT_SYNTHETIC_FIXTURE_ONLY"),
    ("one MiB over headroom", {}, SMALL | {"memory_mib":35}, "BLOCK_RAM_HEADROOM"),
    ("exact headroom", {}, SMALL | {"memory_mib":34}, "ADMIT_SYNTHETIC_FIXTURE_ONLY"),
    ("unknown active usage", {"active_jobs":[{"job_id":"job-A", "group":"model-eval", "memory_mib":None}]}, SMALL, "BLOCK_UNKNOWN_ACTIVE_USAGE"),
    ("unknown request demand", {}, SMALL | {"memory_mib":None}, "BLOCK_UNKNOWN_DEMAND"),
    ("duplicate job id", {}, SMALL | {"job_id":"job-A"}, "BLOCK_DUPLICATE_JOB"),
    ("duplicate active ids", {"active_jobs":[{"job_id":"job-A", "group":"x", "memory_mib":10},{"job_id":"job-A", "group":"y", "memory_mib":10}]}, SMALL, "BLOCK_DUPLICATE_ACTIVE_ID"),
    ("negative demand", {}, SMALL | {"memory_mib":-1}, "BLOCK_INVALID_DEMAND"),
    ("boolean demand", {}, SMALL | {"memory_mib":True}, "BLOCK_INVALID_DEMAND"),
    ("float demand", {}, SMALL | {"memory_mib":16.0}, "BLOCK_INVALID_DEMAND"),
    ("negative total", {"total_mib":-1}, SMALL, "BLOCK_INVALID_BUDGET"),
    ("boolean safety reserve", {"safety_mib":True}, SMALL, "BLOCK_INVALID_BUDGET"),
    ("active usage overcommits", {"active_jobs":[{"job_id":"job-A", "group":"model-eval", "memory_mib":500}]}, SMALL, "BLOCK_OVERCOMMITTED"),
    ("no active job", {"active_jobs":[]}, HEAVY, "ADMIT_SYNTHETIC_FIXTURE_ONLY"),
    ("two active jobs", {"active_jobs":[{"job_id":"job-A", "group":"x", "memory_mib":200},{"job_id":"job-B", "group":"y", "memory_mib":150}]}, SMALL, "ADMIT_SYNTHETIC_FIXTURE_ONLY"),
    ("same group with spare RAM", {"active_jobs":[{"job_id":"job-A", "group":"docs-check", "memory_mib":0}]}, SMALL, "BLOCK_RESOURCE_GROUP_CONFLICT"),
    ("missing active usage", {"active_jobs":[{"job_id":"job-A", "group":"x"}]}, SMALL, "BLOCK_UNKNOWN_ACTIVE_USAGE"),
    ("invalid active usage type", {"active_jobs":[{"job_id":"job-A", "group":"x", "memory_mib":"350"}]}, SMALL, "BLOCK_INVALID_ACTIVE_USAGE"),
    ("empty request group", {}, SMALL | {"group":""}, "BLOCK_INVALID_REQUEST_IDENTITY"),
    ("invalid active ledger", {"active_jobs":None}, SMALL, "BLOCK_INVALID_ACTIVE_LEDGER"),
    ("list-valued active group", {"active_jobs":[{"job_id":"job-A", "group":["x"], "memory_mib":1}]}, SMALL, "BLOCK_INVALID_ACTIVE_LEDGER"),
    ("list-valued active id", {"active_jobs":[{"job_id":["x"], "group":"x", "memory_mib":1}]}, SMALL, "BLOCK_INVALID_ACTIVE_LEDGER"),
    ("non-dict active row", {"active_jobs":["job-A"]}, SMALL, "BLOCK_INVALID_ACTIVE_LEDGER"),
    ("non-dict snapshot", {"__snapshot_type__":"invalid"}, SMALL, "BLOCK_INVALID_SNAPSHOT"),
    ("non-dict request", {}, None, "BLOCK_INVALID_REQUEST_IDENTITY"),
]


def main():
    assertions = 0
    for name, changes, request, expected in CASES:
        snapshot = None if "__snapshot_type__" in changes else deepcopy(BASE | changes)
        before = deepcopy(snapshot)
        got = decide(snapshot, request)
        assert got["status"] == expected, (name, got, expected); assertions += 1
        assert got["launch"] is False, (name, got); assertions += 1
        assert got["no_second_heavy_job"] is True, (name, got); assertions += 1
        assert snapshot == before, (name, "snapshot mutated"); assertions += 1
    heavy = decide(BASE, HEAVY)
    disjoint = decide(BASE, SMALL)
    assert heavy["status"] == "BLOCK_RESOURCE_GROUP_CONFLICT"; assertions += 1
    assert disjoint["status"] == "ADMIT_SYNTHETIC_FIXTURE_ONLY"; assertions += 1
    assert disjoint["headroom_mib"] == 34; assertions += 1
    print(f"Q07 synthetic RAM concurrency scenarios: {len(CASES)}/{len(CASES)}")
    print(f"Assertions: {assertions}/{assertions} PASS")
    print("Second incompatible heavy job refused: PASS")
    print("Disjoint small fixture test admitted: PASS")
    print("Unknown/malformed usage and boolean/negative values fail closed: PASS")
    print("No process launched and no memory stress performed: PASS")


if __name__ == "__main__":
    main()
