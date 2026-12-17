"""Example: is the original DEV comparison still present on the isolated copy?

Only the seven generated M04 fixtures are used. No paths or outside inputs.
"""
from pathlib import Path
from tempfile import TemporaryDirectory

from dev.m04.owner_scenario import MINIMUM, OBJECTIVE, _prepare, material, require
from jarvis.core import Store, canonical, digest
from jarvis.document_bundle_fixture import Authorization, POLICY, encoded, oid
from jarvis.document_service import FixtureMission
from jarvis.memory import GitMemory
from jarvis.supervisor import Supervisor
from jarvis.m06_archive import ARCHIVE_FIELDS, compare_quarantined_copy
from jarvis.m06_review import ReviewError


def _capture(root, copy):
    sources = material()
    repo, commit, rows = _prepare(root, sources)
    cache = root / "cache"
    cache.mkdir()
    with Store(root / "state.sqlite", cache, create=True) as db:
        runner = Supervisor(db, [GitMemory(root, repo.name, "JARVIS")])
        task = runner.admit_next()["task_id"]
        request = encoded(dict(task="D04-v1", objective=OBJECTIVE, manifest=rows))
        envelope = encoded(dict(project="JARVIS", task_id=task, request_origin="fixture-only",
                                objective_version=1, commit=commit, citation_policy=POLICY,
                                sources=rows, manifest_blob=oid(encoded(rows)), request_digest=digest(request)))
        authorization = Authorization(request, envelope)

        def resolve(project, task_id):
            require((project, task_id) == ("JARVIS", task), "unexpected fixture")
            return authorization

        order = FixtureMission(project="JARVIS", task_id=task, selected_path="ETAT.md",
                               objective_version=1, request_digest=digest(request),
                               envelope_sha256=digest(envelope), resolve=resolve,
                               minimum_contents=MINIMUM, compare_all=True)
        result = runner.cycle(fixture_mission=order)
        proof = result["document_observation"]
        require(result["execution"]["status"] == "DONE_VERIFIED"
                and proof["live_mission_finish"] == "NOT_EXECUTED"
                and proof["authority_granted"] is False
                and proof["observations"] == 25 and proof["cited_paths"] == 7,
                "unexpected service outcome")
        require(db.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0] == 1,
                "unexpected second lease")
        require("Ligne 2254," in result["consultation"], "lost the accented marker")
        anchor = {k: proof[k] for k in ARCHIVE_FIELDS}
        retained = dict(sources=sources, brief=encoded(result["brief"]),
                        consultation=result["consultation"].encode(),
                        brief_html=result["brief_html"].encode())
        counts = [(f["lower_bound"], f["upper_bound"]) for f in result["brief"]["findings"]]
        require(counts == [(4, 4), (3, 3), (0, 0), (7, 7)], "fixture result mismatch")
        db.backup(copy)
    return anchor, retained, counts


def run():
    with TemporaryDirectory(prefix="m06-quarantine-") as target:
        path = Path(target) / "copy.sqlite"
        with TemporaryDirectory(prefix="m06-origin-") as work:
            anchor, retained, counts = _capture(Path(work), path)
        require(not Path(work).exists(), "synthetic origin still available")
        before = digest(path.read_bytes())

        def separate_record(project, task_id):
            # Test observations, not live permissions. Never derive from the copy.
            require((project, task_id) == (anchor["project"], anchor["task_id"]), "wrong scope")
            return dict(anchor, quarantined=True, stop=False, authority_current=True,
                        lease_invalidated=True, post_snapshot_effects="RECONCILED")

        with Store(path, Path(target) / "no-cache") as copy:
            args = dict(project=anchor["project"], task_id=anchor["task_id"], current=separate_record)
            status = compare_quarantined_copy(copy, retained=retained, **args)
            require(status["retained"] == "DEV_SOURCE_RENDER_AND_COUNTS_MATCH"
                    and status["resume_allowed"] is status["replay_allowed"]
                    is status["authority_granted"] is False, "non-comparison result")
            incomplete = dict(retained, sources=retained["sources"].copy())
            del incomplete["sources"]["ETAT.md"]
            try:
                compare_quarantined_copy(copy, retained=incomplete, **args)
            except ReviewError as exc:
                require(str(exc) == "M06_BASELINE_SOURCES", "unexpected refusal")
            else:
                raise ValueError("missing source was accepted")
        require(digest(path.read_bytes()) == before, "copy modified during comparison")
    return dict(synthetic=True, origin_and_cache="UNAVAILABLE_DURING_COMPARISON",
                retained_bounds=counts, missing_source="REFUSED", copy_unchanged=True, **status)


if __name__ == "__main__":
    print(canonical(run()))
