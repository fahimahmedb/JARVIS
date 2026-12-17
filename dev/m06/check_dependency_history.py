"""Cross the M03 dependency pass with a discarded origin and a M06 archive read."""
from copy import deepcopy
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dev.m06.dependency_history import SCHEMA, compare_dependency_history, event_subjects
from jarvis.core import Store, canonical, digest
from jarvis.document_batch_fixture import FixtureBatch
from jarvis.document_bundle_fixture import Authorization, POLICY, encoded, oid
from jarvis.document_findings_policy import RequiresFinding
from jarvis.document_service import FixtureMission
from jarvis.m06_review import ReviewError
from jarvis.memory import GitMemory
from jarvis.model import strict_json
from jarvis.supervisor import Supervisor, task_id
from tools.m03_document_cycle_dev import git


STEPS = {"root": 30, "middle": 200, "target": 300, "parallel": 100}


def require(condition):
    if not condition:
        raise ValueError("M06_DEPENDENCY_FIXTURE")


def project(root, name, mode):
    work = root / "repos" / name
    work.mkdir(parents=True)
    git(work, "init", "-q", "-b", "main")
    labels = ("root", "middle", "target") if name == "alpha" else ("parallel",)
    content, specs = {}, []
    for label in labels:
        a, b = label + ".txt", label + "-notes.txt"
        data = {a: f"{label} eligible solo\n".encode(), b: f"{label} eligible annex\n".encode()}
        for p, raw in data.items():
            (work / p).write_bytes(raw)
        sha = digest(data[a])
        specs.append(dict(op="sha256", name=a, expected=sha, source_sha=sha,
                          label=label, priority=STEPS[label], capability="local"))
        content[label] = data
    (work / "jarvis.json").write_bytes(encoded(dict(project=name, tasks=specs)))
    git(work, "add", "-A")
    git(work, "commit", "-qm", "Synthetic dependency history")
    memory = GitMemory(work.parent, name, name)
    orders = {}
    for spec in specs:
        label = spec["label"]
        ident = task_id(name, spec)
        rows = [dict(path=p, blob_oid=oid(raw), sha256=digest(raw),
                     queries=(["eligible"] if (p == "middle-notes.txt" and mode == "unknown")
                              else ["eligible", "solo"])) for p, raw in content[label].items()]
        request = encoded(dict(task="D04-v1", objective="Compare literal " + label, manifest=rows))
        envelope = encoded(dict(project=name, task_id=ident, request_origin="fixture-only",
                                objective_version=1, commit=memory.head(), citation_policy=POLICY,
                                sources=rows, manifest_blob=oid(encoded(rows)), request_digest=digest(request)))
        authorization = Authorization(request, envelope)

        def resolve(p, t, expected_project=name, expected_task=ident, auth=authorization):
            return auth if (p, t) == (expected_project, expected_task) else None

        orders[label] = FixtureMission(
            project=name, task_id=ident, selected_path=spec["name"], objective_version=1,
            request_digest=digest(request), envelope_sha256=digest(envelope),
            resolve=resolve, minimum_contents=2, compare_all=True)
    return memory, orders, {orders[label].task_id: content[label] for label in labels}


def constitution(orders, term):
    alpha = {label: order for label, order in orders.items() if order.project == "alpha"}
    target = alpha["target"].task_id
    edges = [dict(from_task=alpha["root"].task_id, to_task=alpha["middle"].task_id, literal="eligible"),
             dict(from_task=alpha["middle"].task_id, to_task=target, literal=term)]
    rules = tuple(RequiresFinding(e["from_task"], e["to_task"], e["literal"]) for e in edges)
    raw = encoded(dict(
        schema=SCHEMA, project="alpha", target=target, requires=edges,
        tasks={o.task_id: dict(request_digest=o.request_digest, objective_version=o.objective_version,
                               minimum_contents=o.minimum_contents) for o in alpha.values()}))
    return raw, target, rules


def exercise(directory, mode):
    with TemporaryDirectory(prefix="m06-history-original-") as work:
        root = Path(work)
        a, first, left = project(root, "alpha", mode)
        b, second, right = project(root, "beta", mode)
        orders, sources = {**first, **second}, {**left, **right}
        cache = root / "cache"
        cache.mkdir()
        raw, target, rules = constitution(orders, "solo" if mode in ("below", "unknown") else "eligible")
        pin = digest(raw)  # fixed before the first claim
        watched = {o.task_id for o in first.values()}
        withheld = mode in ("below", "unknown")
        copied = directory / (mode + ".sqlite")
        gathered = {}
        with Store(root / "state.sqlite", cache, create=True) as db:
            sup = Supervisor(db, [a, b])
            original = sup.cycle

            def custody(*args, **kwargs):
                # Transparent copy of the exact result consumed by M03. The
                # fixture keeps the real response; it does not invent a verdict.
                result = original(*args, **kwargs)
                proof = result["document_observation"]
                if proof["status"] == "DEV_REVIEWED_PREVIEW_RENDERED" and proof["task_id"] in watched:
                    task = proof["task_id"]
                    require(task not in gathered)
                    gathered[task] = dict(sources=sources[task].copy(),
                                          consultation=result["consultation"].encode(),
                                          brief=encoded(result["brief"]),
                                          brief_html=result["brief_html"].encode())
                return result

            with patch.object(sup, "cycle", side_effect=custody):
                batch = FixtureBatch(sup, tuple(orders.values()),
                                     requirements=() if mode == "ignored_policy" else rules)
                summary = batch.advance()
                count = db.status()["event_count"]
                require(not batch.advance()["steps"] and db.status()["event_count"] == count)
                good = [step for step in summary["steps"] if step["status"] == "DONE_VERIFIED"]
                require(len(good) == (3 if withheld else 4) and not summary["blocked"])
                require(any(s["project"] == "beta" for s in good))
                require(db.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0] == len(good))
                if withheld:
                    require(summary["withheld_by_dependency"] == {target: "PREREQUISITE_" + mode.upper()})
                records = {}
                for step in good:
                    if step["project"] == "alpha":
                        task = step["task_id"]
                        anchor = batch.retain_archive_anchor(project="alpha", task_id=task,
                                                            expected_archive_sha256=step["archive_sha256"])
                        obs = dict(anchor, quarantined=True, authority_current=True, stop=False,
                                   lease_invalidated=True, post_snapshot_effects="RECONCILED")
                        records[task] = dict(observation=obs, events=event_subjects(db, task))
                require(records.keys() == gathered.keys())
                db.backup(copied)
    require(not root.exists())
    outside = dict(policy_sha256=pin, policy_current=True, target_authority=True,
                   target_state="WITHHELD" if withheld else "COMPLETE", records=records)
    return dict(raw=raw, target=target, outside=outside, gathered=gathered, path=copied,
                first=orders["root"].task_id, middle=orders["middle"].task_id)


class HistoryCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = TemporaryDirectory(prefix="m06-history-suite-")
        cls.addClassCleanup(scratch.cleanup)
        cls.root = Path(scratch.name)
        cls.states = {case: exercise(cls.root, case) for case in (
            "complete", "below", "unknown", "ignored_policy")}

    def check(self, case="complete", *, change=None, observer=None, alter_copy=None):
        data = deepcopy(self.states[case])
        path = self.root / (self._testMethodName + ".sqlite")
        copyfile(data["path"], path)
        try:
            with Store(path, self.root / "no-fixtures") as copy:
                if change:
                    change(data)
                if alter_copy:
                    alter_copy(copy, data)
                before = digest(path.read_bytes())

                def current(project, task_id):
                    require((project, task_id) == ("alpha", data["target"]))
                    return data["outside"] if observer is None else observer(data)

                result = compare_dependency_history(
                    copy, project="alpha", task_id=data["target"], frozen_policy=data["raw"],
                    expected_policy_sha256=digest(data["raw"]), current=current, retained=data["gathered"])
                self.assertEqual(digest(path.read_bytes()), before)
                return result
        finally:
            path.unlink()

    def test_complete_order_survives_without_origin_or_cache(self):
        verdict = self.check()
        self.assertEqual(verdict, dict(status="DEV_RETAINED_PREREQUISITE_HISTORY_MATCH",
                                       unmet_rules=0, prerequisites=2, verified_rules=2,
                                       admission_allowed=False, authority_granted=False,
                                       resume_allowed=False, replay_allowed=False))

    def test_local_success_but_below_or_unknown_does_not_admit_target(self):
        for case in ("below", "unknown"):
            with self.subTest(case=case):
                verdict = self.check(case)
                self.assertEqual((verdict["status"], verdict["unmet_rules"]),
                                 ("DEV_WITHHELD_WITHOUT_ADMISSION", 1))
                self.assertIs(verdict["admission_allowed"], False)

    def test_real_archives_and_met_finding_do_not_explain_wrong_order(self):
        with self.assertRaisesRegex(ReviewError, "M06_HISTORY_ORDER"):
            self.check("ignored_policy")

    def test_withheld_requires_no_actual_admission(self):
        def event(copy, data):
            copy.event("SUBMITTED", data["target"], synthetic_test=True)
        with self.assertRaisesRegex(ReviewError, "M06_HISTORY_WITHHELD_PRESENT"):
            self.check("below", alter_copy=event)

    def test_cannot_use_result_from_a_different_attempt(self):
        def change(data):
            task = data["middle"]
            data["gathered"][task] = self.states["ignored_policy"]["gathered"][task]
        with self.assertRaises(ReviewError):
            self.check(change=change)

    def test_recent_copy_cannot_replace_the_frozen_policy(self):
        def change(data):
            raw = strict_json(data["raw"].decode())
            raw["requires"][0]["literal"] = "solo"
            data["raw"] = encoded(raw)
        with self.assertRaisesRegex(ReviewError, "M06_HISTORY_NO_CURRENT_POLICY"):
            self.check(change=change)

    def test_refuse_missing_bytes_in_transitive_ancestor(self):
        def change(data):
            data["gathered"][data["first"]]["sources"].pop("root-notes.txt")
        with self.assertRaises(ReviewError):
            self.check(change=change)

    def test_refuse_archivally_correct_but_shifted_event_receipt(self):
        def change(data):
            data["outside"]["records"][data["first"]]["events"]["DONE_VERIFIED"] += 1
        with self.assertRaisesRegex(ReviewError, "M06_HISTORY_EVENT_DRIFT"):
            self.check(change=change)

    def test_recheck_external_ancestor_authority_during_comparison(self):
        calls = 0

        def observer(data):
            nonlocal calls
            calls += 1
            reply = deepcopy(data["outside"])
            if calls == 4:
                reply["records"][data["first"]]["observation"]["authority_current"] = False
            return reply
        with self.assertRaises(ReviewError):
            self.check(observer=observer)

    def test_unreconciled_ancestor_stops_the_whole_review(self):
        def change(data):
            state = data["outside"]["records"][data["first"]]["observation"]
            state["post_snapshot_effects"] = "UNKNOWN"
        with self.assertRaisesRegex(ReviewError, "M06_HISTORY_EXTERNAL_GATE"):
            self.check(change=change)

    def test_no_evidence_based_admission_on_copy(self):
        def change(data):
            data["outside"]["target_state"] = "WITHHELD"
            data["gathered"].pop(data["target"])
            data["outside"]["records"].pop(data["target"])
        with self.assertRaisesRegex(ReviewError, "M06_HISTORY_WITHHELD_NOT_EXPLAINED"):
            self.check(change=change)

    def test_policy_cycle_refused_before_any_comparison(self):
        def change(data):
            raw = strict_json(data["raw"].decode())
            raw["requires"].append(dict(from_task=data["target"], to_task=data["first"], literal="eligible"))
            data["raw"] = encoded(raw)
            data["outside"]["policy_sha256"] = digest(data["raw"])
        with self.assertRaisesRegex(ReviewError, "M06_HISTORY_POLICY_CYCLE"):
            self.check(change=change)


if __name__ == "__main__":
    unittest.main()
