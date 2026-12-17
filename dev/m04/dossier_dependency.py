"""Offline integration check: a dossier enables work only through reviewed evidence.

Each case authorizes a fresh synthetic catalog before its single local batch.
It does not read a real project, reuse an earlier task or apply an Astra advice.
"""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from jarvis.core import Store, canonical, digest
from jarvis.document_batch_fixture import FixtureBatch
from jarvis.document_bundle_fixture import Authorization, POLICY, encoded, oid
from jarvis.document_findings_policy import RequiresFinding
from jarvis.document_service import FixtureMission
from jarvis.memory import GitMemory
from jarvis.supervisor import Supervisor, task_id

from .owner_scenario import _run_git, require
from .run_dossier import DENY, MINIMUM, PATHS, SFD, request

CHILD = ("conclusion-fixture.txt", "reception-fixture.txt")
PROOF = "preuve utile"


def _prepare(root, *, counterfactual=False):
    baseline = root / "original-plan"
    baseline.mkdir()
    original, raw, plan, _ = request(baseline, counterfactual=counterfactual)
    # Prepare two tasks in the synthetic manifest, before either case.
    # The child has its own documents, not the parent's source access.
    second = {}
    for i, p in enumerate(CHILD, 1):
        content = f"Document synthétique {i} : une {PROOF} prévue pour le dossier suivant.\n".encode()
        (original / p).write_bytes(content)
        second[p] = content
    specs = []
    for priority, path, content in ((80, "ETAT.md", raw["ETAT.md"]),
                                    (90, CHILD[0], second[CHILD[0]])):
        d = digest(content)
        specs.append(dict(op="sha256", name=path, expected=d, source_sha=d,
                          label="preplanned synthetic document task", priority=priority,
                          capability="local"))
    (original / "jarvis.json").write_bytes(encoded(dict(project="JARVIS", tasks=specs)))
    _run_git(original, "add", "-A")
    _run_git(original, "commit", "-qm", "add independently planned synthetic dossier")
    memory = GitMemory(baseline, original.name, "JARVIS")
    # Use the same exact Git revision for both plans; the source objects from
    # the previous fixture have not changed. Only their preapproved scope differs.
    source = plan["sources"]
    target = [dict(path=p, blob_oid=oid(raw), sha256=digest(raw), queries=[PROOF])
              for p, raw in second.items()]
    return memory, specs, source, target


def _attempt(root, memory, specs, first_sources, second_sources, *, expanded):
    root.mkdir()
    cache = root / "cache"
    cache.mkdir()
    commit = memory.head()
    orders, known = [], {}

    def resolve(project, ident):
        return known.get((project, ident))

    for spec, selection, threshold in zip(specs, (first_sources, second_sources), (MINIMUM, 2), strict=True):
        ident = task_id("JARVIS", spec)
        rows = [dict(row, queries=list(row["queries"])) for row in selection]
        if expanded and threshold == MINIMUM:
            annex, = [r for r in rows if r["path"] == SFD]
            require(DENY not in annex["queries"], "test was already expanded")
            annex["queries"].append(DENY)
        contract = encoded(dict(task="D04-v1", objective=spec["label"], manifest=rows))
        envelope = encoded(dict(project="JARVIS", task_id=ident, request_origin="fixture-only",
                                objective_version=1, commit=commit, citation_policy=POLICY,
                                sources=rows, manifest_blob=oid(encoded(rows)), request_digest=digest(contract)))
        known["JARVIS", ident] = Authorization(contract, envelope)
        orders.append(FixtureMission(project="JARVIS", task_id=ident, selected_path=spec["name"],
                                     objective_version=1, request_digest=digest(contract),
                                     envelope_sha256=digest(envelope), resolve=resolve,
                                     minimum_contents=threshold, compare_all=True))
    parent, child = orders
    with Store(root / "ledger.sqlite", cache, create=True) as db:
        supervisor = Supervisor(db, [memory])
        batch = FixtureBatch(supervisor, (child, parent), requirements=(
            RequiresFinding(parent.task_id, child.task_id, DENY),))
        result = batch.advance()
        n = db.status()["event_count"]
        retry = batch.advance()
        require(not retry["steps"] and db.status()["event_count"] == n, "replayed terminal fixture")
        steps = result["steps"]
        histories = [[r[0] for r in db.db.execute(
            "SELECT kind FROM events WHERE task_id=? ORDER BY seq", (order.task_id,))]
            for order in orders]
    require(steps[0]["task_id"] == parent.task_id and steps[0]["status"] == "DONE_VERIFIED"
            and steps[0]["observations"] == 54 and steps[0]["cited_paths"] == 7
            and result["authority_granted"] is False
            and result["live_mission_finish"] == "NOT_EXECUTED", "wrong parent evidence")
    return dict(commit=commit, parent_digest=parent.request_digest, parent_attempt=steps[0]["attempt_id"],
                parent_task=parent.task_id, child_task=child.task_id,
                boundaries=[result["boundary"], result["withheld_by_dependency"].get(child.task_id)],
                parent_leases=histories[0].count("LEASED"), child_events=histories[1],
                priorities=[s["priority"] for s in steps], second_pass_effects=0,
                authority_granted=False)


def run():
    with TemporaryDirectory(prefix="m04-dependent-dev-") as temp:
        root = Path(temp).resolve()
        positive = root / "affirmed"
        negative = root / "counterfactual"
        positive.mkdir()
        negative.mkdir()
        a = _prepare(positive)
        b = _prepare(negative, counterfactual=True)
        sparse = _attempt(root / "sparse", *a, expanded=False)
        complete = _attempt(root / "complete", *a, expanded=True)
        absent = _attempt(root / "absent", *b, expanded=True)
        require(sparse["commit"] == complete["commit"]
                and sparse["parent_task"] == complete["parent_task"]
                and sparse["parent_digest"] != complete["parent_digest"]
                and sparse["parent_attempt"] != complete["parent_attempt"],
                "scope revision reused an earlier proof")
        require(sparse["boundaries"] == ["DEPENDENCY_NOT_MET", "PREREQUISITE_UNKNOWN"]
                and sparse["priorities"] == [80] and not sparse["child_events"],
                "unknown parent opened a dependent task")
        require(complete["boundaries"] == ["NO_REMAINING_FIXTURE_ORDER", None]
                and complete["priorities"] == [80, 90]
                and complete["child_events"].count("SUBMITTED") == 1
                and complete["child_events"].count("LEASED") == 1
                and complete["child_events"][-1] == "DONE_VERIFIED", "reviewed parent not consumed")
        require(absent["boundaries"] == ["DEPENDENCY_NOT_MET", "PREREQUISITE_BELOW"]
                and absent["priorities"] == [80] and not absent["child_events"],
                "negative parent opened a dependent task")
        return {"unknown": sparse, "reviewed_present": complete, "reviewed_absent": absent,
                "fresh_store_each_case": True, "old_task_reused": False, "real_service": False}


if __name__ == "__main__":
    print(canonical(run()))
