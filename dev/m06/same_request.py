"""M06 · DEV: two projects, identical path, bytes, label, query and revision plan.

This is a scoped receipt test, not a physical cache segregation claim.
"""
from pathlib import Path
from tempfile import TemporaryDirectory

from dev.m06.batch_anchors import STEP_FIELDS, retain_batch_anchor
from jarvis.core import Store, canonical, digest
from jarvis.document_batch_fixture import FixtureBatch
from jarvis.document_bundle_fixture import Authorization, POLICY, encoded, oid
from jarvis.document_service import FixtureMission
from jarvis.m06_archive import ARCHIVE_FIELDS, compare_quarantined_copy
from jarvis.m06_review import ReviewError
from jarvis.memory import GitMemory
from jarvis.model import strict_json
from jarvis.supervisor import Supervisor, task_id
from tools.m03_document_cycle_dev import git


PROJECTS = ("alpha", "beta")
DATA = {"notes.txt": b"yes explicit support\n", "annex.txt": b"yes other line\n"}
LABEL = "same documents and question"


def require(condition):
    if not condition:
        raise ValueError("M06_CROSS_PROJECT_FIXTURE")


def specimen(root, project, changed):
    repo = root / "repos" / project
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    rows = []
    data_set = DATA.copy()
    if changed and project == "beta":
        data_set["annex.txt"] = b"no other line\n"
    for path, data in data_set.items():
        (repo / path).write_bytes(data)
        rows.append(dict(path=path, blob_oid=oid(data), sha256=digest(data), queries=["yes", "other"]))
    sha = digest(DATA["notes.txt"])
    spec = dict(op="sha256", name="notes.txt", source_sha=sha, expected=sha,
                label=LABEL, priority=1, capability="local")
    (repo / "jarvis.json").write_bytes(encoded(dict(project=project, tasks=[spec])))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "identical fixture")
    memory = GitMemory(repo.parent, project, project)
    ident = task_id(project, spec)
    request = encoded(dict(task="D04-v1", objective=LABEL, manifest=rows))
    envelope = encoded(dict(project=project, task_id=ident, request_origin="fixture-only",
                            objective_version=1, commit=memory.head(), citation_policy=POLICY,
                            sources=rows, manifest_blob=oid(encoded(rows)), request_digest=digest(request)))
    auth = Authorization(request, envelope)

    def scoped(p, t):
        return auth if (p, t) == (project, ident) else None

    order = FixtureMission(project=project, task_id=ident, selected_path="notes.txt",
                           objective_version=1, request_digest=digest(request),
                           envelope_sha256=digest(envelope), resolve=scoped,
                           minimum_contents=2, compare_all=True)
    return memory, order


def seal(root, path, changed):
    catalog = [specimen(root, project, changed) for project in PROJECTS]
    memories = [m for m, _ in catalog]
    orders = {o.project: o for _, o in catalog}
    require((orders["alpha"].request_digest != orders["beta"].request_digest) == changed)
    require(orders["alpha"].task_id != orders["beta"].task_id)
    cache = root / "cache"
    cache.mkdir()
    with Store(root / "state.sqlite", cache, create=True) as original:
        batch = FixtureBatch(Supervisor(original, memories), tuple(orders.values()))
        result = batch.advance()
        require(result["consumed"] == 2 and not result["blocked"]
                and len(result["steps"]) == 2 and result["authority_granted"] is False
                and result["live_mission_finish"] == "NOT_EXECUTED")
        retained, observed_counts = {}, {}
        before = canonical(result)
        for step in result["steps"]:
            project = step["project"]
            order = orders[project]
            met = 0 if changed and project == "beta" else 1
            require(step["findings"] == {"MET": met, "BELOW": 2 - met, "UNKNOWN": 0})
            observed_counts[project] = step["findings"]["MET"]

            def observed(p, t):
                require((p, t) == (project, order.task_id))
                return dict({k: step[k] for k in STEP_FIELDS}, stop=False, authority_current=True)

            independent = retain_batch_anchor(original, order=order, current=observed)
            native = batch.retain_archive_anchor(project=project, task_id=order.task_id,
                                                 expected_archive_sha256=step["archive_sha256"])
            require(set(native) == set(ARCHIVE_FIELDS) and canonical(independent) == canonical(native))
            retained[project] = strict_json(canonical(native))
        left, right = (retained[p] for p in PROJECTS)
        require(all(left[k] != right[k] for k in (
            "project", "task_id", "profiled_fence_sha256", "attempt_id",
            "review_sha256", "archive_sha256")))
        require(canonical(result) == before)
        require(not batch.advance()["steps"])
        require(original.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0] == 2)
        original.backup(path)
    return retained, [observed_counts[p] for p in PROJECTS]


def run(changed=False):
    with TemporaryDirectory(prefix="m06-same-source-") as work:
        root = Path(work)
        path = root / "copy.sqlite"
        records, counts = seal(root, path, changed)
        before_copy = digest(path.read_bytes())
        with Store(path, root / "no-fixtures") as copy:
            def observe(subject, artifact):
                def trusted(p, task):
                    require((p, task) == (subject, records[subject]["task_id"]))
                    return dict(artifact, quarantined=True, authority_current=True, stop=False,
                                lease_invalidated=True, post_snapshot_effects="RECONCILED")
                return compare_quarantined_copy(copy, project=subject,
                                                task_id=records[subject]["task_id"], current=trusted)

            for project, other in (PROJECTS, PROJECTS[::-1]):
                match = observe(project, records[project])
                require(match == dict(status="DEV_ARCHIVE_MATCH_ONLY", authority_granted=False,
                                      replay_allowed=False, resume_allowed=False))
                wrong = dict(records[project], archive_sha256=records[other]["archive_sha256"])
                try:
                    observe(project, wrong)
                except ReviewError:
                    pass
                else:
                    raise ValueError("M06_OTHER_PROJECT_ACCEPTED")
            require(digest(path.read_bytes()) == before_copy)
            copy.stop("alpha")
            try:
                observe("alpha", records["alpha"])
            except ReviewError as exc:
                require(str(exc) == "M06_COPY_STOP")
            else:
                raise ValueError("M06_PROJECT_STOP_LOST")
            require(observe("beta", records["beta"])["replay_allowed"] is False)
            require(copy.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0] == 2)
    return dict(synthetic=True, same_requested_bytes=not changed, projects=2, leases=2,
                matched_original_anchors=2, refused_substitutions=2,
                counts_meeting_threshold=counts,
                stop_one_other_still_comparable=True, automatic_replay=False,
                real_mission="NOT_EXECUTED")


if __name__ == "__main__":
    if not callable(getattr(FixtureBatch, "retain_archive_anchor", None)):
        raise SystemExit("M03: accès aux références du contrôleur requis. Aucun scénario exécuté.")
    print(canonical(run()))
    print(canonical(run(changed=True)))
