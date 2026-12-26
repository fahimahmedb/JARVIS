"""Deterministic DEV tests for the explicit supersession read model.

Covers the mandated cases: authorized correction with unchanged historical
read, unrelated project not superseding, competing concurrent correction,
revoked source, stale version, duplicate revision, incomplete identity.
Fixtures are synthetic strings only: no actual personal data.
"""
from __future__ import annotations

import inspect
import unittest

import explicit_supersession_readmodel as esm


ACTOR = "owner:fixture-principal"
OTHER = "owner:other-principal"
SRC = "conv:fixture-a"
SRC2 = "conv:fixture-b"
SOURCES = {SRC: esm.SOURCE_CURRENT, SRC2: esm.SOURCE_CURRENT}


def rec(record_id, project="proj-alpha", subject="objective-budget", actor=ACTOR,
        kind="decision", revision=1, order=1, source_id=SRC,
        supersedes=None, text="original historical text"):
    return esm.record(record_id, project, subject, actor, kind, revision,
                      order, source_id, supersedes, text)


def model(*records, sources=None):
    return esm.SupersessionReadModel(tuple(records), dict(sources or SOURCES))


class AuthorizedCorrectionTest(unittest.TestCase):
    def test_authorized_correction_current_and_history_unchanged(self):
        base = rec("r1", text="budget 100 decided")
        fix = rec("r2", kind=esm.KIND_CORRECTION, revision=2, order=2,
                  supersedes="r1", text="budget 200 after explicit correction")
        read = model(base, fix)
        view = read.resolve("r1")
        self.assertEqual(view.status, esm.CORRECTION)
        self.assertEqual(view.current_id, "r2")
        self.assertEqual(view.current_text, "budget 200 after explicit correction")
        # Old valid receipt / original historical text stays readable verbatim.
        history = read.history()
        self.assertEqual([r.record_id for r in history], ["r1", "r2"])
        self.assertEqual(read.history_text("r1"), "budget 100 decided")
        self.assertEqual(history[0], base)

    def test_changing_preference_distinguished_from_correction(self):
        base = rec("r1")
        pref = rec("r2", kind=esm.KIND_PREFERENCE_CHANGE, revision=2, order=2,
                   supersedes="r1", text="prefer monthly cadence now")
        view = model(base, pref).resolve("r1")
        self.assertEqual(view.status, esm.CHANGING_PREFERENCE)
        self.assertNotEqual(view.status, esm.CORRECTION)
        self.assertEqual(view.current_text, "prefer monthly cadence now")

    def test_unrelated_project_does_not_supersede(self):
        base = rec("r1")
        other = rec("r2", project="proj-beta", kind=esm.KIND_CORRECTION,
                    revision=5, order=5, supersedes="r1",
                    text="beta project says something else")
        view = model(base, other).resolve("r1")
        self.assertEqual(view.status, esm.UNRELATED)
        self.assertEqual(view.current_id, "r1")
        self.assertEqual(view.current_text, "original historical text")

    def test_scope_difference_same_project_other_subject(self):
        base = rec("r1")
        scoped = rec("r2", subject="objective-timeline", kind=esm.KIND_CORRECTION,
                     revision=2, order=2, supersedes="r1", text="other subject")
        view = model(base, scoped).resolve("r1")
        self.assertEqual(view.status, esm.SCOPE_DIFFERENCE)
        self.assertEqual(view.current_id, "r1")

    def test_scope_difference_other_actor(self):
        base = rec("r1")
        scoped = rec("r2", actor=OTHER, kind=esm.KIND_CORRECTION,
                     revision=2, order=2, supersedes="r1", text="other actor")
        view = model(base, scoped).resolve("r1")
        self.assertEqual(view.status, esm.SCOPE_DIFFERENCE)
        self.assertEqual(view.current_id, "r1")

    def test_competing_concurrent_correction_conflict(self):
        base = rec("r1")
        one = rec("r2", kind=esm.KIND_CORRECTION, revision=2, order=2,
                  supersedes="r1", text="concurrent view one")
        two = rec("r3", kind=esm.KIND_CORRECTION, revision=3, order=3,
                  supersedes="r1", text="concurrent view two")
        view = model(base, one, two).resolve("r1")
        self.assertEqual(view.status, esm.CONFLICT)
        self.assertEqual(view.candidates, ("r2", "r3"))
        # Conflict never invents a current value: the base stays current.
        self.assertEqual(view.current_id, "r1")
        self.assertEqual(view.current_text, "original historical text")

    def test_duplicate_revision_conflict(self):
        base = rec("r1")
        a = rec("r2", kind=esm.KIND_CORRECTION, revision=2, order=2,
                supersedes="r1", text="duplicate revision text a")
        b = rec("r3", kind=esm.KIND_CORRECTION, revision=2, order=3,
                supersedes="r1", text="duplicate revision text b")
        view = model(base, a, b).resolve("r1")
        self.assertEqual(view.status, esm.CONFLICT)
        self.assertEqual(view.reason, esm.REASON_DUPLICATE_REVISION)
        self.assertEqual(view.current_id, "r1")

    def test_identical_duplicate_is_not_a_new_decision(self):
        base = rec("r1")
        a = rec("r2", kind=esm.KIND_CORRECTION, revision=2, order=2,
                supersedes="r1", text="same words")
        b = rec("r3", kind=esm.KIND_CORRECTION, revision=3, order=3,
                supersedes="r1", text="same words")
        view = model(base, a, b).resolve("r1")
        self.assertEqual(view.status, esm.CONFLICT)
        self.assertEqual(view.reason, esm.REASON_IDENTICAL_DUPLICATE)

    def test_revoked_source_never_supersedes(self):
        base = rec("r1")
        fix = rec("r2", source_id=SRC2, kind=esm.KIND_CORRECTION,
                  revision=2, order=2, supersedes="r1", text="from revoked source")
        sources = {SRC: esm.SOURCE_CURRENT, SRC2: esm.SOURCE_REVOKED}
        view = model(base, fix, sources=sources).resolve("r1")
        self.assertEqual(view.status, esm.NO_SUPERSESSION)
        self.assertEqual(view.reason, esm.REASON_SOURCE_REVOKED)
        self.assertEqual(view.current_id, "r1")

    def test_revoked_base_source_blocks_replacement_too(self):
        base = rec("r1", source_id=SRC2)
        fix = rec("r2", kind=esm.KIND_CORRECTION, revision=2, order=2,
                  supersedes="r1", text="attempted replacement")
        sources = {SRC: esm.SOURCE_CURRENT, SRC2: esm.SOURCE_REVOKED}
        view = model(base, fix, sources=sources).resolve("r1")
        self.assertEqual(view.reason, esm.REASON_SOURCE_REVOKED)
        self.assertEqual(view.current_id, "r1")

    def test_stale_version_refused(self):
        base = rec("r1", revision=3, order=3)
        stale = rec("r2", kind=esm.KIND_CORRECTION, revision=2, order=2,
                    supersedes="r1", text="written against an older version")
        view = model(base, stale).resolve("r1")
        self.assertEqual(view.status, esm.NO_SUPERSESSION)
        self.assertEqual(view.reason, esm.REASON_STALE_REVISION)
        self.assertEqual(view.current_id, "r1")

    def test_incomplete_identity_unresolved_pending(self):
        base = rec("r1")
        anon = rec("r2", actor="  ", kind=esm.KIND_CORRECTION, revision=2, order=2,
                   supersedes="r1", text="no identifiable actor")
        view = model(base, anon).resolve("r1")
        self.assertEqual(view.status, esm.UNRESOLVED_PENDING)
        self.assertEqual(view.reason, esm.REASON_INCOMPLETE_IDENTITY)
        self.assertEqual(view.current_id, "r1")

    def test_non_superseding_kind_is_unrelated(self):
        base = rec("r1")
        note = rec("r2", kind="comment", revision=2, order=2,
                   supersedes="r1", text="just a comment")
        view = model(base, note).resolve("r1")
        self.assertEqual(view.status, esm.UNRELATED)

    def test_unlinked_record_changes_nothing(self):
        base = rec("r1")
        free = rec("r2", kind=esm.KIND_CORRECTION, revision=2, order=2,
                   text="an unlinked correction of something else")
        read = model(base, free)
        view = read.resolve("r1")
        self.assertEqual(view.status, esm.NO_SUPERSESSION)
        self.assertEqual(view.reason, esm.REASON_NOT_LINKED)
        self.assertEqual(read.bases(), ())


class ReadOnlyAndPurityTest(unittest.TestCase):
    def test_history_and_sources_read_verbatim(self):
        base = rec("r1")
        read = model(base)
        self.assertEqual(read.history(), (base,))
        self.assertEqual(read.sources(), SOURCES)
        self.assertIsNot(read.sources(), SOURCES)

    def test_model_refuses_writes(self):
        read = model(rec("r1"))
        with self.assertRaises(esm.ReadOnlyModel):
            read._records = ()
        with self.assertRaises(esm.ReadOnlyModel):
            read.anything = 1

    def test_module_is_pure_no_io_no_advice_recomputation(self):
        source = inspect.getsource(esm)
        for token in ("open(", "socket", "urllib", "requests", "sqlite",
                      "subprocess", "pathlib", " os.", "write("):
            self.assertNotIn(token, source)
        self.assertNotIn("def advice", source)

    def test_current_text_is_record_text_not_recomputed(self):
        base = rec("r1", text="verbatim 1")
        fix = rec("r2", kind=esm.KIND_CORRECTION, revision=2, order=2,
                  supersedes="r1", text="verbatim 2")
        view = model(base, fix).resolve("r1")
        self.assertEqual(view.current_text, fix.text)
        self.assertEqual(view.current_text, "verbatim 2")

    def test_distinct_from_other_read_surfaces(self):
        self.assertEqual(set(esm.DISTINCT_FROM), {"B42", "B114", "B26", "B64"})

    def test_malformed_records_refused(self):
        with self.assertRaises(esm.Refusal):
            esm.record("r1", "proj", "subj", ACTOR, "decision", -1, 0, SRC)
        with self.assertRaises(esm.Refusal):
            esm.record("r1", "proj", "subj", ACTOR, "decision", 1, 0, SRC, supersedes="")
        with self.assertRaises(esm.Refusal):
            esm.SupersessionReadModel((rec("r1"), rec("r1")), SOURCES)
        with self.assertRaises(esm.Refusal):
            esm.SupersessionReadModel((rec("r1"),), {})

    def test_unknown_base_is_unresolved(self):
        view = model(rec("r1")).resolve("missing")
        self.assertEqual(view.status, esm.UNRESOLVED_PENDING)


if __name__ == "__main__":
    unittest.main()
