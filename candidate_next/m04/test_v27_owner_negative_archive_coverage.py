import hashlib
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_owner_negative_archive_coverage import (
    ANCHOR,
    ARCHIVE_FIELDS,
    ARCHIVE_ONLY_STATUS,
    NEGATIVE_SCHEMA,
    NEGATIVE_STATUS,
    REPORT_FIELDS,
    SCOPE_FIELDS,
    NegativeCoverageRefusal,
    _hash,
    build_negative_verdict,
    validate_negative_archive_coverage,
)

PROJECT = "m04-archive"
WRITER = "m04-archive-writer"
REVIEW_OWNER = "m06-independent-review"
SOURCE_COMMIT = "1a2b3c4d5e6f708192a3b4c5d6e7f80918273645"


def hx(tag):
    return hashlib.sha256(tag.encode("utf-8")).hexdigest()


def base_scopes():
    return [
        {"blob": hx("blob-a"), "source_sha256": hx("src-a"),
         "path_request_sha256": hx("preq-a"),
         "raw_wire_sha256": hx("wire-a"),
         "profiled_text_sha256": hx("text-a")},
        {"blob": hx("blob-b"), "source_sha256": hx("src-b"),
         "path_request_sha256": hx("preq-b"),
         "raw_wire_sha256": hx("wire-b"),
         "profiled_text_sha256": hx("text-b")},
    ]


def base_coverage(scopes=None):
    scopes = base_scopes() if scopes is None else scopes
    return [{"blob": s["blob"], "controller_coverage": "COMPLETE_VERIFIED",
             "matches": 0, "shown": 0, "omitted": 0,
             "partial_page": False, "ambiguous": False} for s in scopes]


def build_report(scopes, **overrides):
    body = {
        "schema": NEGATIVE_SCHEMA, "status": NEGATIVE_STATUS,
        "task_id": hx("task"), "project": PROJECT,
        "source_commit": SOURCE_COMMIT, "attempt_id": hx("attempt"),
        "generation": 1, "request_digest": hx("request"),
        "objective_version": "OBJ-D04/1",
        "envelope_sha256": hx("envelope"),
        "profiled_fence_sha256": hx("fence"),
        "review_sha256": hx("review"),
        "observations_sha256": hx("observations"),
        "scope_sha256": _hash(scopes),
        "origin_sha256": hx("origin"),
        "queue_contract_sha256": hx("queue"),
        "paths": len(scopes), "literals_checked": 2,
        "matched_lines": 0, "authority_granted": False, "citations": 0,
        "task_finish": "NOT_EXECUTED", "live_mission_finish": "NOT_EXECUTED",
        "semantic_claim": "UNKNOWN", "no_retry": True,
    }
    body.update(overrides)
    body["report_sha256"] = _hash(body)
    return body


def build_expected(report, **overrides):
    expected = {k: report[k] for k in (
        "project", "task_id", "source_commit", "request_digest", "generation",
        "objective_version", "attempt_id", "profiled_fence_sha256",
        "report_sha256")}
    expected.update(overrides)
    return expected


def build_observation(report, **overrides):
    obs = {
        "project": report["project"], "task_id": report["task_id"],
        "request_digest": report["request_digest"],
        "objective_version": report["objective_version"],
        "owner": REVIEW_OWNER, "generation": report["generation"],
        "profiled_fence_sha256": report["profiled_fence_sha256"],
        "attempt_id": report["attempt_id"],
        "archive_sha256": hx("archive"),
        "review_sha256": report["review_sha256"],
        "quarantined": True, "stop": False, "authority_current": True,
        "lease_invalidated": True, "post_snapshot_effects": "RECONCILED",
    }
    obs.update(overrides)
    return obs


def build_review(report, **overrides):
    review = {k: (REVIEW_OWNER if k == "owner" else report[k])
              for k in ANCHOR}
    review["review_sha256"] = report["review_sha256"]
    review.update(overrides)
    return review


def fixture(**parts):
    scopes = parts.pop("scopes", None) or base_scopes()
    report = parts.pop("report", None) or build_report(scopes)
    data = {
        "report": report,
        "scopes": scopes,
        "coverage": parts.pop("coverage", None) or base_coverage(scopes),
        "observation": parts.pop("observation", None) or build_observation(report),
        "review": parts.pop("review", None) or build_review(report),
        "expected": parts.pop("expected", None) or build_expected(report),
        "writer": parts.pop("writer", WRITER),
    }
    if parts:
        raise AssertionError(f"unused fixture parts: {sorted(parts)}")
    return data


def validate(data):
    return validate_negative_archive_coverage(
        data["report"], scopes=data["scopes"], coverage=data["coverage"],
        observation=data["observation"], review=data["review"],
        expected=data["expected"], writer=data["writer"])


class NegativeArchiveCoverageTests(unittest.TestCase):
    def validate_refusal(self, data):
        with self.assertRaises(NegativeCoverageRefusal) as ctx:
            validate(data)
        return ctx.exception.code

    # --- Acceptance 1: exact covered negative + matching archive anchor ----

    def test_nominal_covered_negative_returns_read_only_absence(self):
        result = validate(fixture())
        self.assertEqual(result["verdict"], "NEGATIVE_EVIDENCE_COVERED")
        self.assertEqual(result["report_status"], NEGATIVE_STATUS)
        self.assertTrue(result["read_only"])
        self.assertFalse(result["done_verified"])
        self.assertFalse(result["acceptance_emitted"])
        self.assertFalse(result["replay_requested"])
        self.assertFalse(result["authority_granted"])
        self.assertEqual(result["matched_lines"], 0)
        self.assertEqual(result["task_finish"], "NOT_EXECUTED")
        self.assertEqual(result["paths"], 2)
        self.assertNotIn("DONE_VERIFIED", repr(result))

    def test_verdict_digests_bind_report_review_and_archive(self):
        result = validate(fixture())
        self.assertNotIn("resume_allowed", result)
        self.assertNotIn("replay_allowed", result)
        self.assertEqual(result["archive_sha256"], hx("archive"))
        self.assertEqual(result["review_sha256"], hx("review"))

    def test_absence_stays_absent_after_later_archive_observation(self):
        first = validate(fixture())
        # A later, independently rebuilt archive observation of the same
        # quarantined attempt: the covered absence must remain an absence.
        report = build_report(base_scopes())
        later = fixture(observation=build_observation(report))
        second = validate(later)
        self.assertEqual(first["verdict"], second["verdict"])
        self.assertEqual(first["report_sha256"], second["report_sha256"])
        self.assertFalse(second["done_verified"])
        self.assertEqual(second["task_finish"], "NOT_EXECUTED")

    def test_alias_entry_point_same_contract(self):
        data = fixture()
        result = build_negative_verdict(
            data["report"], scopes=data["scopes"], coverage=data["coverage"],
            observation=data["observation"], review=data["review"],
            expected=data["expected"], writer=data["writer"])
        self.assertEqual(result["verdict"], "NEGATIVE_EVIDENCE_COVERED")

    # --- Acceptance 2: altered binding fails closed despite review match ----

    def test_altered_commit_pin_fails_closed(self):
        report = build_report(base_scopes())
        data = fixture(report=report,
                       expected=build_expected(report, source_commit="f" * 40))
        self.assertEqual(data["review"]["review_sha256"],
                        data["report"]["review_sha256"])
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_BINDING_MISMATCH")

    def test_altered_request_digest_pin_fails_closed(self):
        report = build_report(base_scopes())
        data = fixture(report=report,
                       expected=build_expected(report,
                                                request_digest=hx("other")))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_BINDING_MISMATCH")

    def test_altered_generation_pin_fails_closed(self):
        report = build_report(base_scopes())
        data = fixture(report=report,
                       expected=build_expected(report, generation=2))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_BINDING_MISMATCH")

    def test_report_generation_diverging_from_archive_fails_closed(self):
        scopes = base_scopes()
        report = build_report(scopes, generation=2)
        data = fixture(scopes=scopes, report=report,
                       observation=build_observation(build_report(scopes)),
                       review=build_review(build_report(scopes)),
                       expected=build_expected(report))
        self.assertEqual(data["report"]["generation"], 2)
        self.assertEqual(data["observation"]["generation"], 1)
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_OBSERVATION_DRIFT")

    def test_missing_covered_path_hash_fails_closed(self):
        scopes = base_scopes()
        broken = [dict(s) for s in scopes]
        del broken[1]["raw_wire_sha256"]
        report = build_report(scopes)
        data = fixture(scopes=broken, report=report,
                       coverage=base_coverage(scopes))
        self.assertEqual(self.validate_refusal(data), "NEGATIVE_SCOPE_FIELDS")

    def test_empty_covered_path_hash_fails_closed(self):
        scopes = base_scopes()
        broken = [dict(s) for s in scopes]
        broken[0]["source_sha256"] = ""
        report = build_report(scopes)
        data = fixture(scopes=broken, report=report,
                       coverage=base_coverage(scopes))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_COVERAGE_INCOMPLETE")

    def test_report_pin_tamper_fails_closed_even_with_matching_review(self):
        report = build_report(base_scopes())
        report["report_sha256"] = hx("forged")
        data = fixture(report=report, expected=build_expected(
            build_report(base_scopes())))
        self.assertEqual(data["report"]["review_sha256"],
                        data["observation"]["review_sha256"])
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_REPORT_PIN_MISMATCH")

    def test_scope_digest_substitution_fails_closed(self):
        scopes = base_scopes()
        report = build_report(scopes)
        report = dict(report, scope_sha256=hx("other-scopes"))
        body = {k: v for k, v in report.items() if k != "report_sha256"}
        report["report_sha256"] = _hash(body)
        data = fixture(scopes=scopes, report=report,
                       expected=build_expected(report))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_SCOPE_DIGEST_MISMATCH")

    def test_observation_review_drift_fails_closed(self):
        report = build_report(base_scopes())
        data = fixture(report=report,
                       observation=build_observation(
                           report, review_sha256=hx("other-review")))
        self.assertEqual(data["report"]["review_sha256"], hx("review"))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_OBSERVATION_DRIFT")

    def test_review_anchor_field_mismatch_fails_closed(self):
        report = build_report(base_scopes())
        data = fixture(report=report,
                       review=build_review(report, attempt_id=hx("other")))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_REVIEW_ANCHOR_MISMATCH")

    def test_reviewer_from_writer_family_is_rejected(self):
        report = build_report(base_scopes())
        data = fixture(report=report,
                       review=build_review(report, owner=WRITER),
                       observation=build_observation(report, owner=WRITER))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_REVIEW_NOT_INDEPENDENT")

    def test_blank_writer_identity_is_rejected(self):
        data = fixture(writer="  ")
        self.assertEqual(self.validate_refusal(data), "NEGATIVE_WRITER_REQUIRED")

    # --- Acceptance 3: partial/omitted/ambiguous evidence is never a finding -

    def test_partial_page_cannot_become_evidenced_negative(self):
        coverage = base_coverage()
        coverage[0]["partial_page"] = True
        data = fixture(coverage=coverage)
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_COVERAGE_INCOMPLETE")

    def test_omitted_hits_cannot_become_evidenced_negative(self):
        coverage = base_coverage()
        coverage[1]["omitted"] = 1
        data = fixture(coverage=coverage)
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_COVERAGE_INCOMPLETE")

    def test_shown_hits_cannot_become_evidenced_negative(self):
        coverage = base_coverage()
        coverage[0]["shown"] = 3
        data = fixture(coverage=coverage)
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_COVERAGE_INCOMPLETE")

    def test_unverified_controller_coverage_is_rejected(self):
        coverage = base_coverage()
        coverage[0]["controller_coverage"] = "PARTIAL_VERIFIED"
        data = fixture(coverage=coverage)
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_COVERAGE_INCOMPLETE")

    def test_missing_coverage_entry_for_covered_path_is_rejected(self):
        scopes = base_scopes()
        data = fixture(scopes=scopes, report=build_report(scopes),
                       coverage=base_coverage(scopes)[:1])
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_COVERAGE_INCOMPLETE")

    def test_ambiguous_source_duplicate_blob_is_rejected(self):
        scopes = base_scopes()
        dup = [dict(scopes[0]), dict(scopes[1])]
        dup[1]["blob"] = dup[0]["blob"]
        report = build_report(scopes)
        data = fixture(scopes=dup, report=report,
                       coverage=base_coverage(scopes))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_AMBIGUOUS_SOURCE")

    def test_failed_closed_result_never_emits_acceptance_or_replay(self):
        coverage = base_coverage()
        coverage[0]["omitted"] = 2
        emitted = []
        with self.assertRaises(NegativeCoverageRefusal) as ctx:
            data = fixture(coverage=coverage)
            emitted.append(validate(data))
        self.assertEqual(emitted, [])
        self.assertEqual(ctx.exception.code,
                         "NEGATIVE_COVERAGE_INCOMPLETE")
        self.assertFalse(hasattr(ctx.exception, "acceptance"))
        self.assertFalse(hasattr(ctx.exception, "replay"))

    # --- Fail-closed shape and schema guards --------------------------------

    def test_done_verified_status_is_refused(self):
        report = build_report(base_scopes(), status="DONE_VERIFIED")
        data = fixture(report=report, expected=build_expected(report))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_SCHEMA_MISMATCH")

    def test_task_finish_done_verified_is_refused(self):
        report = build_report(base_scopes(), task_finish="DONE_VERIFIED")
        data = fixture(report=report, expected=build_expected(report))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_NOT_FINAL_ABSENCE")

    def test_nonzero_matched_lines_is_refused(self):
        report = build_report(base_scopes(), matched_lines=4)
        data = fixture(report=report, expected=build_expected(report))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_NOT_FINAL_ABSENCE")

    def test_granted_authority_is_refused(self):
        report = build_report(base_scopes(), authority_granted=True)
        data = fixture(report=report, expected=build_expected(report))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_NOT_FINAL_ABSENCE")

    def test_extra_report_field_is_refused(self):
        report = build_report(base_scopes())
        report["resume_allowed"] = True
        body = {k: v for k, v in report.items() if k != "report_sha256"}
        report["report_sha256"] = _hash(body)
        data = fixture(report=report, expected=build_expected(report))
        self.assertEqual(self.validate_refusal(data), "NEGATIVE_REPORT_FIELDS")

    def test_zero_paths_is_refused(self):
        report = build_report(base_scopes(), paths=0)
        data = fixture(report=report, expected=build_expected(report))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_COVERAGE_INCOMPLETE")

    def test_quarantine_or_stop_state_regression_is_refused(self):
        report = build_report(base_scopes())
        data = fixture(report=report,
                       observation=build_observation(report, stop=True))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_OBSERVATION_STATE")
        data = fixture(report=report,
                       observation=build_observation(report,
                                                     quarantined=False))
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_OBSERVATION_STATE")

    def test_missing_observation_field_is_refused(self):
        report = build_report(base_scopes())
        obs = build_observation(report)
        del obs["archive_sha256"]
        data = fixture(report=report, observation=obs)
        self.assertEqual(self.validate_refusal(data),
                         "NEGATIVE_OBSERVATION_FIELDS")

    def test_schema_constants_match_owned_contract(self):
        self.assertEqual(NEGATIVE_SCHEMA,
                         "JARVIS-M03-D04-LITERAL-ABSENCE/1")
        self.assertEqual(NEGATIVE_STATUS, "DEV_REQUESTED_LITERALS_ABSENT")
        self.assertEqual(ARCHIVE_ONLY_STATUS, "DEV_ARCHIVE_MATCH_ONLY")
        self.assertEqual(ANCHOR, (
            "project", "task_id", "request_digest", "objective_version",
            "owner", "generation", "profiled_fence_sha256", "attempt_id"))
        self.assertEqual(ARCHIVE_FIELDS, ANCHOR + ("archive_sha256",
                                                   "review_sha256"))
        self.assertEqual(set(SCOPE_FIELDS), {
            "blob", "source_sha256", "path_request_sha256",
            "raw_wire_sha256", "profiled_text_sha256"})
        self.assertIn("scope_sha256", REPORT_FIELDS)
        self.assertIn("review_sha256", REPORT_FIELDS)
        self.assertNotIn("resume_allowed", REPORT_FIELDS)
        self.assertNotIn("replay_allowed", REPORT_FIELDS)


if __name__ == "__main__":
    unittest.main()
