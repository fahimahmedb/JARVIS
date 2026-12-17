"""Synthetic D04 service checks; no device, transport or task dispatch."""
from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import unittest

from jarvis.core import canonical, digest
from jarvis.memory import DocumentGrant, pinned_document_from_bytes
from jarvis.hermes_document import document_result, _checked_projection
from jarvis.m06_review import review, check_review, check_restored_review, ReviewError


A, B, C = "docs/a.txt", "evidence/b.txt", "brief.txt"
COMMIT = "98c75a6fc237ce70d589f29ca2c8e6904d03697b"
TASK = "bf307ac4fda2dae37e0346a47123059945763bd4b2d4ff109af7a5a23617d75f"
PROFILE = "6e726098a3e71ac40bb0a0cc117217aba70b5b34b7675a9142e007915764c415"


def sha(value):
    return digest(canonical(value).encode())


def oid(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def fixture(queries=("gamma", "ABSENT_C"), content=None):
    """Assemble local inputs from M03's synthetic identity, never from a review."""
    shared = b"alpha shared proof\n" + b"x" * (17000 - 19)
    raw = {A: shared, B: shared, C: content if content is not None else
           b"gamma unique proof\n" + b"y" * (80 - 19)}
    searches = {A: ["alpha", "ABSENT_A"], B: ["alpha", "ABSENT_B"], C: list(queries)}
    manifest = [dict(path=p, blob_oid=oid(b), sha256=digest(b), queries=searches[p])
                for p, b in raw.items()]
    request = dict(task="D04-v1", objective="Observe the three distinct path-bound proofs",
                   manifest=manifest)
    envelope = dict(project="alpha", task_id=TASK, commit=COMMIT, request_origin="fixture-only",
                    objective_version=1, sources=manifest,
                    manifest_blob=oid(canonical(manifest).encode()), request_digest=sha(request),
                    citation_policy="require-separate-M06-review-before-finish")
    anchor = dict(project="alpha", task_id=TASK, request_digest=sha(request), objective_version=1,
                  owner="supervisor-worker", generation=1, attempt_id="4" * 64)
    fence = sha(dict(id=TASK, project="alpha", owner=anchor["owner"],
                     generation=1, envelope_sha256=sha(envelope)))
    grant = DocumentGrant("alpha", COMMIT, tuple((p, oid(b)) for p, b in raw.items()))
    rows, counts, pages, finds, wires = [], [], [], [], {}
    for p, b in raw.items():
        doc = pinned_document_from_bytes(grant, p, oid(b), b)
        count = max(1, len(doc.segments))
        pages.extend(dict(path=p, index=i) for i in range(count))
        link = dict(path=p, blob=oid(b), text_sha256=digest(b), pages=count)
        if searches[p]:
            finds.append(dict(path=p, find_many=searches[p]))
            args = dict(commit=COMMIT, **finds[-1])
            row = document_result(grant, args, lambda g, path: doc, lambda: True)
            wires[p] = _checked_projection(grant, args, row).encode()
            link.update(request_sha256=sha(args), canonical_sha256=sha(row),
                        wire_sha256=digest(wires[p]))
        else:
            link["search_status"] = "NOT_REQUESTED"
        rows.append(link)
        counts.append(dict(path=p, blob_oid=oid(b), pages=count,
                           search_observations=int(bool(searches[p])),
                           search_status="PLANNED" if searches[p] else "NOT_REQUESTED"))
    subject = dict(project="alpha", task_id=TASK, request_digest=sha(request), commit=COMMIT,
                   objective_version=1, profile_sha256=PROFILE, envelope_sha256=sha(envelope))
    plan = dict(subject, status="QUERY_PLAN_COMPATIBLE_ONLY", sources=manifest,
                authority_granted=False)
    compatibility = sha(dict(status="FIXTURE_PLAN_WITHIN_M04_BUDGET_NOT_ADMITTED",
                             plan_sha256=sha(plan), profile_sha256=PROFILE,
                             counts_by_path=counts, observations=len(pages + finds), limit=128,
                             authority_granted=False, task_finish="NOT_EXECUTED",
                             envelope_sha256=sha(envelope)))
    profiled = sha(dict(fence_sha256=fence, compatibility_sha256=compatibility))
    anchor["profiled_fence_sha256"] = profiled
    packet = dict(subject, status="LOCAL_SYNTHETIC_PROJECTION_READY_NOT_CITED_NOT_FINISHED",
                  sources=rows, observations=pages + finds, effects="READ_ONLY_FIXTURE",
                  citation="NEW_REVIEW_OF_THIS_PROFILED_HANDOFF_REQUIRED",
                  clearance_granted=False, task_finish="NOT_EXECUTED", fence_sha256=fence,
                  compatibility_sha256=compatibility, profiled_fence_sha256=profiled,
                  observed_read_count=len(pages + finds))
    return dict(handoff=packet, sources=raw, wires=wires, expected=anchor,
                current=lambda: dict(anchor, active=True, stop=False))


class ReviewTests(unittest.TestCase):
    def test_exact_archived_content_is_bound_to_a_new_attempt(self):
        f = fixture()
        r = review(**f)
        self.assertTrue(check_review(r, handoff=f["handoff"], expected_sha256=r["review_sha256"]))
        self.assertEqual(r["profiled_fence_sha256"],
                         "cbfe8e47bdb56f287ef7da466ebc39cc5fc985bf08a2855c51466bb6405d456a")
        self.assertEqual(r["profiled_handoff_sha256"],
                         "d06c6b9ece99017ccc58e31604f0da9bc1015c26f8988df6b61089fc04cfc617")
        self.assertEqual([p["citation_sha256"] for p in r["paths"]], [
            "f1c36d58e4e909f5a2f1fd2f00c0d3d19918b31eaa740445e3cf0d37a578700f",
            "40fd762c0c28fd78582c529f9ad40492ac817c74519791b69283e9737bc65c8e",
            "df191775c8119afdd04dca3b1bd80c393ea65d5ca4b424dbe4e1321885fb5c44"])
        self.assertTrue(r["all_cited"])
        self.assertFalse(r["authority_granted"])
        self.assertEqual((r["claim"], r["task_finish"]), ("UNKNOWN", "NOT_EXECUTED"))
        self.assertNotIn("alpha shared proof", canonical(r))
        self.assertEqual(r["paths"][0]["blob"], r["paths"][1]["blob"])
        self.assertEqual(len({p["profiled_text_sha256"] for p in r["paths"]}), 3)

    def test_no_query_is_not_a_negative_search(self):
        unasked, missed = fixture(()), fixture(("absent",))
        a, b = review(**unasked), review(**missed)
        self.assertEqual(a["profiled_fence_sha256"],
                         "0f4392a95f9d4b4ba063f5b28ec4d431b07dacb58b831a53fe41669c605597cb")
        for r, status in ((a, "NOT_REQUESTED"), (b, "NO_LITERAL_MATCH")):
            p = r["paths"][-1]
            self.assertEqual(p["review_status"], status)
            self.assertIsNone(p["citation_sha256"])
            self.assertFalse(r["all_cited"])
        self.assertIsNone(a["paths"][-1]["raw_wire_sha256"])
        self.assertIsNotNone(b["paths"][-1]["raw_wire_sha256"])
        unasked["wires"][C] = missed["wires"][C]
        with self.assertRaises(ReviewError):
            review(**unasked)

    def test_second_query_and_unicode_produce_a_real_quote(self):
        r = review(**fixture(("absent", "gamma"), "café gamma ici\n".encode()))
        self.assertEqual(r["paths"][-1]["review_status"], "BOUND_TEXT_ONLY")

    def test_unusable_matches_are_not_reported_absent(self):
        for raw in (b"gamma", b"gamma exact words\ngamma exact words"):
            with self.subTest(raw=raw), self.assertRaisesRegex(ReviewError, "NO_UNAMBIGUOUS"):
                review(**fixture(content=raw))

    def test_no_release_after_last_citation_if_stop_or_generation_changes(self):
        f = fixture()
        now = f["current"]()
        calls = []
        review(**dict(f, current=lambda: calls.append(1) or now))
        for change in (dict(stop=True), dict(active=False), dict(generation=2),
                       dict(project="beta"), dict(attempt_id="8" * 64), dict(active=1)):
            states = iter([now] * (len(calls) - 1) + [dict(now, **change)])
            with self.subTest(change=change), self.assertRaises(ReviewError):
                review(**dict(f, current=lambda: next(states)))

    def test_no_partial_output_on_failure_to_observe(self):
        def offline():
            raise RuntimeError("sensitive diagnostic")
        with self.assertRaisesRegex(ReviewError, "^M06_NOT_CURRENT$"):
            review(**dict(fixture(), current=offline))

    def test_correct_hashes_do_not_substitute_for_original_projection(self):
        f = fixture()
        fake = json.loads(f["wires"][C])
        fake["searches"][0]["matches"][0]["excerpt"] = "gamma altered example"
        raw = json.dumps(fake, separators=(",", ":")).encode()
        f["wires"][C] = raw
        f["handoff"]["sources"][-1].update(wire_sha256=digest(raw), canonical_sha256=sha(fake))
        with self.assertRaisesRegex(ReviewError, "M06_CONTENT"):
            review(**f)

    def test_foreign_request_behind_the_same_claimed_fence(self):
        original, foreign = fixture(), fixture(("absent",))
        altered = foreign["handoff"]
        for key in ("request_digest", "envelope_sha256", "fence_sha256",
                    "profiled_fence_sha256", "compatibility_sha256"):
            altered[key] = original["handoff"][key]
        with self.assertRaisesRegex(ReviewError, "PROFILED_BINDING"):
            review(**dict(original, handoff=altered, wires=foreign["wires"]))

    def test_same_blob_different_path_and_incomplete_sources(self):
        f = fixture()
        f["wires"][A] = f["wires"][B]
        with self.assertRaises(ReviewError):
            review(**f)
        f = fixture()
        del f["sources"][B]
        with self.assertRaises(ReviewError):
            review(**f)
        f = fixture()
        f["sources"][C] += b"!"
        with self.assertRaises(ReviewError):
            review(**f)

    def test_no_implicit_authority_from_archive(self):
        f = fixture()
        r = review(**f)
        for changes in (dict(claim="TRUE"), dict(task_finish="DONE_VERIFIED"),
                        dict(authority_granted=True), dict(generation=True),
                        dict(paths=r["paths"][::-1]), dict(attempt_id="8" * 64)):
            with self.subTest(keys=list(changes)), self.assertRaises(ReviewError):
                check_review(dict(r, **changes), handoff=f["handoff"],
                             expected_sha256=r["review_sha256"])
        forged = copy.deepcopy(r)
        forged["paths"][0]["citation_sha256"] = r["paths"][1]["citation_sha256"]
        del forged["review_sha256"]
        forged["review_sha256"] = sha(forged)
        with self.assertRaises(ReviewError):
            check_review(forged, handoff=f["handoff"], expected_sha256=r["review_sha256"])

    def test_no_bool_as_page_or_extra_observation(self):
        f = fixture()
        f["handoff"]["observations"][0]["index"] = False
        with self.assertRaises(ReviewError):
            review(**f)
        f = fixture()
        f["handoff"]["observations"].append(None)
        f["handoff"]["observed_read_count"] += 1
        with self.assertRaises(ReviewError):
            review(**f)


class RestorationTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture()
        self.h = self.f["handoff"]
        self.r = review(**self.f)
        self.anchor = dict(self.f["expected"], review_sha256=self.r["review_sha256"],
                           stop=False, authority_current=True, lease_invalidated=True,
                           post_snapshot_effects="RECONCILED")

    def test_copy_checked_against_separate_lineage_without_dispatch(self):
        db = sqlite3.connect(":memory:")
        copy_db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.addCleanup(copy_db.close)
        db.execute("CREATE TABLE example (handoff TEXT, receipt TEXT)")
        db.execute("INSERT INTO example VALUES (?, ?)", (canonical(self.h), canonical(self.r)))
        db.commit()
        db.backup(copy_db)
        self.assertEqual(copy_db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
        h, receipt = map(json.loads, copy_db.execute("SELECT * FROM example").fetchone())
        verify = lambda: check_restored_review(receipt, handoff=h, current=lambda: self.anchor)
        self.assertEqual(verify(), dict(status="DEV_ARCHIVE_MATCH_ONLY", resume_allowed=False,
                                        replay_allowed=False, authority_granted=False))
        self.f["expected"]["attempt_id"] = "5" * 64
        newer = review(**self.f)
        self.assertEqual(newer["profiled_fence_sha256"], receipt["profiled_fence_sha256"])
        self.assertNotEqual(newer["review_sha256"], receipt["review_sha256"])
        self.assertNotEqual(newer["paths"][0]["profiled_text_sha256"],
                            receipt["paths"][0]["profiled_text_sha256"])
        self.anchor.update(attempt_id=newer["attempt_id"], review_sha256=newer["review_sha256"])
        with self.assertRaisesRegex(ReviewError, "REVIEW_ANCHOR"):
            verify()
        self.assertEqual(copy_db.total_changes, 0)

    def test_unknown_effects_stop_pending_lease_or_foreign_anchor_keep_hold(self):
        for change in (dict(stop=True), dict(stop=0), dict(authority_current=False),
                       dict(lease_invalidated=False), dict(post_snapshot_effects="UNKNOWN"),
                       dict(project="beta"), dict(attempt_id="0" * 64),
                       dict(generation=True), dict(objective_version=2)):
            with self.subTest(change=change), self.assertRaises(ReviewError):
                check_restored_review(self.r, handoff=self.h,
                                      current=lambda: dict(self.anchor, **change))

    def test_restore_cannot_outlive_the_external_observation(self):
        sequence = iter((self.anchor, dict(self.anchor, stop=True)))
        with self.assertRaisesRegex(ReviewError, "M06_STOP"):
            check_restored_review(self.r, handoff=self.h, current=lambda: next(sequence))
        with self.assertRaises(ReviewError):
            check_restored_review(self.r, handoff=self.h, current=lambda: None)


if __name__ == "__main__":
    unittest.main()
