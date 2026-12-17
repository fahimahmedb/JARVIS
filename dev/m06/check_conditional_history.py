"""Cross the native conditional branch with a copy and separately kept facts."""
from copy import deepcopy
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dev.m06.check_dependency_history import project, require
from dev.m06.conditional_history import SCHEMA, ROLES, compare_conditional_history
from dev.m06.dependency_history import event_subjects
from jarvis.core import Store, digest
from jarvis.document_batch_fixture import FixtureBatch
from jarvis.document_bundle_fixture import encoded
from jarvis.document_findings_policy import ConditionalPrerequisite
from jarvis.document_observation_budget import ObservationBudget
from jarvis.m06_review import ReviewError
from jarvis.model import strict_json
from jarvis.supervisor import Supervisor


def capture(directory, case):
    with TemporaryDirectory(prefix="m06-conditional-origin-") as work:
        root = Path(work)
        a, one, left = project(root, "alpha", case)
        b, two, right = project(root, "beta", case)
        orders, sources = {**one, **two}, {**left, **right}
        cache = root / "cache"
        cache.mkdir()
        which = dict(detector=orders["middle"], auxiliary=orders["root"], target=orders["target"])
        role_by_id = {o.task_id: role for role, o in which.items()}
        detector_term = "solo" if case in ("below", "unknown") else "eligible"
        source_term = "solo" if case == "auxiliary_below" else "eligible"
        fields = ("task_id", "request_digest", "objective_version", "minimum_contents")
        raw = encoded(dict(schema=SCHEMA, project="alpha", detector_literal=detector_term,
                           source_literal=source_term,
                           roles={r: {k: getattr(o, k) for k in fields} for r, o in which.items()}))
        pin = digest(raw)
        finder, auxiliary, target = (which[r] for r in ROLES)
        rule = ConditionalPrerequisite(finder.task_id, detector_term, auxiliary.task_id,
                                       source_term, target.task_id)
        gathered = {}
        where = directory / (case + ".sqlite")
        with Store(root / "state.sqlite", cache, create=True) as db:
            sup = Supervisor(db, [a, b])
            original = sup.cycle

            def custody(*args, **kwargs):
                answer = original(*args, **kwargs)
                summary = answer["document_observation"]
                if summary["status"] == "DEV_REVIEWED_PREVIEW_RENDERED" and summary["task_id"] in role_by_id:
                    task = summary["task_id"]
                    role = role_by_id[task]
                    require(role not in gathered)
                    gathered[role] = dict(sources=sources[task].copy(),
                                          consultation=answer["consultation"].encode(),
                                          brief=encoded(answer["brief"]),
                                          brief_html=answer["brief_html"].encode())
                return answer

            with patch.object(sup, "cycle", side_effect=custody):
                controls = {} if case == "bypassed" else {"conditional_prerequisites": (rule,)}
                if case == "budget":
                    controls["observation_budget"] = ObservationBudget(8, 0)
                batch = FixtureBatch(sup, tuple(orders.values()), **controls)
                report = batch.advance()
                after = db.status()["event_count"]
                require(not batch.advance()["steps"] and db.status()["event_count"] == after)
                require(not report["blocked"] and any(s["project"] == "beta" for s in report["steps"]))
                expected = {
                    "taken": set(ROLES), "below": {"detector", "target"},
                    "unknown": {"detector"}, "auxiliary_below": {"detector", "auxiliary"},
                    "budget": {"detector"}, "bypassed": set(ROLES),
                }
                require(set(gathered) == expected[case])
                if case == "below":
                    require(report["skipped_by_condition"] == [auxiliary.task_id])
                elif case == "unknown":
                    require(report["withheld_by_dependency"] == {
                        auxiliary.task_id: "DISCOVERY_UNKNOWN",
                        target.task_id: "DISCOVERY_UNKNOWN"})
                elif case == "auxiliary_below":
                    require(report["withheld_by_dependency"] == {target.task_id: "PREREQUISITE_BELOW"})
                elif case == "budget":
                    require(auxiliary.task_id in report["observation_budget"]["withheld"]
                            and report["withheld_by_dependency"] == {target.task_id: "PREREQUISITE_NOT_REVIEWED"})
                records = {}
                for step in report["steps"]:
                    task = step["task_id"]
                    if task not in role_by_id:
                        continue
                    require(step["status"] == "DONE_VERIFIED")
                    anchor = batch.retain_archive_anchor(project="alpha", task_id=task,
                                                         expected_archive_sha256=step["archive_sha256"])
                    obs = dict(anchor, quarantined=True, authority_current=True, stop=False,
                               lease_invalidated=True, post_snapshot_effects="RECONCILED")
                    records[role_by_id[task]] = dict(events=event_subjects(db, task), observation=obs)
                require(records.keys() == gathered.keys())
                db.backup(where)
    require(not root.exists())
    outside = dict(policy_sha256=pin, policy_current=True,
                   rights={role: True for role in ROLES}, records=records)
    return dict(path=where, raw=raw, outside=outside, gathered=gathered, subject=target.task_id,
                auxiliary=auxiliary.task_id)


class ConditionalCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory(prefix="m06-conditional-suite-")
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.history = {case: capture(cls.root, case) for case in (
            "taken", "below", "unknown", "auxiliary_below", "budget", "bypassed")}

    def check(self, case="taken", *, revise=None, modify=None, now=None):
        data = deepcopy(self.history[case])
        path = self.root / (self._testMethodName + ".sqlite")
        copyfile(data["path"], path)
        try:
            with Store(path, self.root / "no-fixtures") as copy:
                if revise:
                    revise(data)
                if modify:
                    modify(copy, data)
                before = digest(path.read_bytes())

                def scoped(p, t):
                    require((p, t) == ("alpha", data["subject"]))
                    return data["outside"] if now is None else now(data)

                checked = compare_conditional_history(
                    copy, project="alpha", task_id=data["subject"], frozen_policy=data["raw"],
                    expected_policy_sha256=digest(data["raw"]), current=scoped, retained=data["gathered"])
                self.assertEqual(digest(path.read_bytes()), before)
                return checked
        finally:
            path.unlink()

    def test_exact_conditional_path_and_unattempted_branches(self):
        for case, status, receipts, absent in (
                ("taken", "DEV_CONDITIONAL_BRANCH_TAKEN_MATCH", 3, 0),
                ("below", "DEV_CONDITIONAL_BRANCH_NOT_NEEDED_MATCH", 2, 1),
                ("unknown", "DEV_CONDITIONAL_NOT_RESOLVED_NO_ADMISSION", 1, 2),
                ("auxiliary_below", "DEV_CONDITIONAL_AUXILIARY_INSUFFICIENT_NO_ADMISSION", 2, 1)):
            with self.subTest(case=case):
                self.assertEqual(self.check(case), dict(
                    status=status, archived_receipts=receipts, absence_confirmed=absent,
                    admission_allowed=False, authority_granted=False, resume_allowed=False, replay_allowed=False))

    def test_budget_is_not_a_negative_finding_or_a_skip(self):
        with self.assertRaisesRegex(ReviewError, "M06_CONDITIONAL_AUXILIARY_UNCONFIRMED"):
            self.check("budget")

    def test_receipts_from_an_unconditional_pass_do_not_fit_order(self):
        with self.assertRaisesRegex(ReviewError, "M06_CONDITIONAL_BRANCH_CHRONOLOGY"):
            self.check("bypassed")

    def test_same_role_name_with_other_task_is_not_the_detector(self):
        def change(data):
            records = data["outside"]["records"]
            records["detector"] = records["auxiliary"]
        with self.assertRaisesRegex(ReviewError, "M06_CONDITIONAL_RECORD_SCOPE"):
            self.check(revise=change)

    def test_cannot_infer_absence_without_current_scope(self):
        def change(data):
            data["outside"]["rights"]["auxiliary"] = False
        with self.assertRaisesRegex(ReviewError, "M06_CONDITIONAL_CURRENT_POLICY"):
            self.check("below", revise=change)

    def test_synthetic_activity_on_unneeded_branch_refused(self):
        def change(copy, data):
            copy.event("SUBMITTED", data["auxiliary"], synthetic=True)
        with self.assertRaisesRegex(ReviewError, "M06_CONDITIONAL_ABSENCE_CONTRADICTED"):
            self.check("below", modify=change)

    def test_stale_policy_pin_even_if_both_words_exist(self):
        def change(data):
            plan = strict_json(data["raw"].decode())
            plan["detector_literal"] = "solo"
            data["raw"] = encoded(plan)
        with self.assertRaisesRegex(ReviewError, "M06_CONDITIONAL_CURRENT_POLICY"):
            self.check(revise=change)

    def test_revocation_after_a_previous_current_read(self):
        count = 0

        def current(data):
            nonlocal count
            count += 1
            reply = deepcopy(data["outside"])
            if count == 5:
                reply["records"]["auxiliary"]["observation"]["authority_current"] = False
            return reply
        with self.assertRaises(ReviewError):
            self.check(now=current)


if __name__ == "__main__":
    unittest.main()
