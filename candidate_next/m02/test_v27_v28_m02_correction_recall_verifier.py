"""Deterministic acceptance tests for the V27/V28-M02 correction/recall bridge.

Run from the repository root exactly as the Controller does:

    python3 -m unittest discover -s candidate_next/m02 -p test_v27_v28_m02_correction_recall_verifier.py

Local DEV candidate tests only: fixtures are synthetic, no I/O, no network,
no model, no authority.  Asserts the acceptance contract: the correction
verifier consumes scoped recall evidence and emits a lineage-linked verdict;
freshness checks (stale version, passed validity cutoff, missing proof,
revoked/absent ACL, future stamps, stale/superseded/archived memories) block
evidence from satisfying correction claims; recall evidence outside the
declared memory scope is rejected; structural admission failures raise
InvalidCorrection with a deterministic reason.  Integration cases feed the
real m03/preflight1 recall output and compare against the real
source_freshness judgments.

Contract convention: every blocked citation yields its own defect code and,
fail-closed, the claim it should have satisfied additionally yields
MISSING_MEMORY_CITATION (plus COVERAGE_PARTIAL at record level when the
record has at least one satisfied claim).
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import sys
import unittest

_HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_HERE.parent / "m03" / "preflight1"))

import memory_recall_scope  # noqa: E402  (real PRODUCT:F11 recall scope)
import source_freshness  # noqa: E402  (real freshness semantics, same directory)
import v27_v28_m02_correction_recall_verifier as vcv  # noqa: E402
from v27_v28_m02_correction_recall_verifier import InvalidCorrection  # noqa: E402

REF = 1767225600  # 2026-01-01T00:00:00Z, same stable instant as memory_recall_scope
VERSION_A = "a" * 40
VERSION_B = "b" * 40
DIGEST_A = "1" * 64
DIGEST_B = "2" * 64
DROP = object()

REPORT_KEYS = {"status", "correction", "writer_family", "claims_total", "claims_satisfied",
               "coverage_complete", "reference_time", "lineage", "defects", "authority_granted"}


def item(**over):
    entry = {"memory_id": "mem_alpha", "project": "proj-jarvis", "source_id": "src-ops",
             "source_version": VERSION_A, "source_digest": DIGEST_A,
             "timestamp": REF - 3600, "archived": False, "current": True,
             "permission": "granted", "reason": "LEXICAL_EXACT_MATCH"}
    entry.update(over)
    return entry


def claim(cid="c-1", source="src-ops"):
    return {"id": cid, "source": source}


def citation(cid="x-1", claim_id="c-1", memory_id="mem_alpha"):
    return {"id": cid, "claim": claim_id, "memory_id": memory_id}


def record(claims=None, citations=None, correction="corr-1", writer="fam:m02-writer"):
    return {"correction": correction, "writer_family": writer,
            "claims": [claim()] if claims is None else claims,
            "citations": [citation()] if citations is None else citations}


def scope(**over):
    table = {"projects": ["proj-jarvis"],
             "current_versions": {"src-ops": VERSION_A},
             "current_acl": {"src-ops": True},
             "valid_through": {"src-ops": REF},
             "reference_time": REF}
    for key, value in over.items():
        if value is DROP:
            table.pop(key, None)
        else:
            table[key] = value
    return table


def codes(report):
    return sorted({d["code"] for d in report["defects"]})


def defect_for(report, code):
    matches = [d for d in report["defects"] if d["code"] == code]
    assert len(matches) == 1, f"expected exactly one {code} defect, got {report['defects']}"
    return matches[0]


def verify(rec=None, evidence=None, scp=None):
    return vcv.verify_correction(record() if rec is None else rec,
                                 [item()] if evidence is None else evidence,
                                 scope() if scp is None else scp)


def assert_blocked(test, report, code):
    """Single-claim record blocked by one citation defect, fail-closed."""
    test.assertEqual(report["status"], vcv.REJECTED)
    test.assertEqual(report["claims_satisfied"], 0)
    test.assertEqual(report["lineage"], [])
    test.assertEqual(codes(report), sorted({code, vcv.MISSING_MEMORY_CITATION}))


class NominalTests(unittest.TestCase):
    def test_nominal_verified_with_full_lineage(self):
        rec = record(claims=[claim("c-1"), claim("c-2", "src-arch")],
                     citations=[citation("x-1", "c-1", "mem_alpha"),
                                citation("x-2", "c-2", "mem_beta")])
        ev = [item(),
              item(memory_id="mem_beta", source_id="src-arch", source_version=VERSION_B)]
        scp = scope(projects=["proj-jarvis", "proj-arch"],
                    current_versions={"src-ops": VERSION_A, "src-arch": VERSION_B},
                    current_acl={"src-ops": True, "src-arch": True},
                    valid_through={"src-ops": REF, "src-arch": REF})
        report = verify(rec, ev, scp)
        self.assertEqual(report["status"], vcv.VERIFIED)
        self.assertEqual(report["defects"], [])
        self.assertEqual(report["claims_total"], 2)
        self.assertEqual(report["claims_satisfied"], 2)
        self.assertTrue(report["coverage_complete"])
        self.assertEqual(report["correction"], "corr-1")
        self.assertEqual(report["writer_family"], "fam:m02-writer")
        self.assertEqual(report["reference_time"], REF)
        self.assertFalse(report["authority_granted"])
        self.assertEqual(set(report), REPORT_KEYS)
        self.assertEqual([e["claim"] for e in report["lineage"]], ["c-1", "c-2"])
        first = report["lineage"][0]
        self.assertEqual(first["citation"], "x-1")
        self.assertEqual(first["memory_id"], "mem_alpha")
        self.assertEqual(first["source_id"], "src-ops")
        self.assertEqual(first["source_version"], VERSION_A)
        self.assertEqual(first["source_digest"], DIGEST_A)
        self.assertEqual(first["valid_through"], REF)

    def test_lineage_id_is_deterministic_sha256_link(self):
        report = verify()
        entry = report["lineage"][0]
        canonical = f"lineage|c-1|mem_alpha|src-ops|{VERSION_A}|{DIGEST_A}"
        self.assertEqual(entry["lineage_id"], hashlib.sha256(canonical.encode("utf-8")).hexdigest())

    def test_two_passing_citations_same_claim_emit_two_links(self):
        rec = record(citations=[citation("x-1", "c-1", "mem_alpha"),
                                citation("x-2", "c-1", "mem_beta")])
        ev = [item(), item(memory_id="mem_beta", source_digest=DIGEST_B)]
        report = verify(rec, ev)
        self.assertEqual(report["status"], vcv.VERIFIED)
        self.assertEqual([e["citation"] for e in report["lineage"]], ["x-1", "x-2"])
        self.assertEqual(report["claims_satisfied"], 1)

    def test_boundary_timestamp_equal_to_reference_is_fresh(self):
        report = verify(evidence=[item(timestamp=REF)])
        self.assertEqual(report["status"], vcv.VERIFIED)

    def test_boundary_validity_cutoff_equal_to_reference_is_inclusive(self):
        report = verify(scp=scope(valid_through={"src-ops": REF}))
        self.assertEqual(report["status"], vcv.VERIFIED)

    def test_identical_duplicate_evidence_entries_are_deduplicated(self):
        report = verify(evidence=[item(), item()])
        self.assertEqual(report["status"], vcv.VERIFIED)
        self.assertEqual(len(report["lineage"]), 1)

    def test_verdict_is_deterministic(self):
        first = json.dumps(verify(), sort_keys=True)
        second = json.dumps(verify(), sort_keys=True)
        self.assertEqual(first, second)


class FreshnessBlockingTests(unittest.TestCase):
    def test_stale_version_blocks_claim(self):
        report = verify(evidence=[item(source_version=VERSION_B)])
        assert_blocked(self, report, vcv.STALE_VERSION)
        self.assertEqual(defect_for(report, vcv.STALE_VERSION)["source"], "src-ops")

    def test_validity_cutoff_passed_blocks_claim(self):
        report = verify(scp=scope(valid_through={"src-ops": REF - 1}))
        assert_blocked(self, report, vcv.STALE_SOURCE)

    def test_stale_recall_entry_cannot_satisfy(self):
        report = verify(evidence=[item(current=False, reason="STALE")])
        assert_blocked(self, report, vcv.NOT_CURRENT_MEMORY)

    def test_superseded_recall_entry_cannot_satisfy(self):
        report = verify(evidence=[item(current=False, reason="SUPERSEDED_CONFLICTING_REVISION")])
        assert_blocked(self, report, vcv.NOT_CURRENT_MEMORY)

    def test_archived_recall_entry_cannot_satisfy(self):
        report = verify(evidence=[item(current=False, archived=True, reason="LEXICAL_PARTIAL_MATCH")])
        assert_blocked(self, report, vcv.NOT_CURRENT_MEMORY)

    def test_contradictory_current_with_stale_reason_is_rejected(self):
        report = verify(evidence=[item(reason="STALE")])
        assert_blocked(self, report, vcv.CONTRADICTORY_RECALL)

    def test_contradictory_current_while_archived_is_rejected(self):
        report = verify(evidence=[item(archived=True)])
        assert_blocked(self, report, vcv.CONTRADICTORY_RECALL)

    def test_future_timestamp_blocks_claim(self):
        report = verify(evidence=[item(timestamp=REF + 1)])
        assert_blocked(self, report, vcv.FUTURE_EVIDENCE)

    def test_missing_current_version_is_no_freshness_proof(self):
        report = verify(scp=scope(current_versions={}))
        assert_blocked(self, report, vcv.MISSING_FRESHNESS_PROOF)

    def test_missing_validity_cutoff_is_no_freshness_proof(self):
        report = verify(scp=scope(valid_through={}))
        assert_blocked(self, report, vcv.MISSING_FRESHNESS_PROOF)

    def test_acl_denied_source_blocks_claim(self):
        report = verify(scp=scope(current_acl={"src-ops": False}))
        assert_blocked(self, report, vcv.INACCESSIBLE_SOURCE)

    def test_acl_absent_source_blocks_claim(self):
        report = verify(scp=scope(current_acl={}))
        assert_blocked(self, report, vcv.INACCESSIBLE_SOURCE)

    def test_stale_citation_alongside_fresh_still_rejects_record(self):
        rec = record(citations=[citation("x-1", "c-1", "mem_fresh"),
                                citation("x-2", "c-1", "mem_stale")])
        ev = [item(memory_id="mem_fresh"),
              item(memory_id="mem_stale", source_version=VERSION_B)]
        report = verify(rec, ev)
        self.assertEqual(report["status"], vcv.REJECTED)
        self.assertEqual(codes(report), [vcv.STALE_VERSION])
        # the stale entry contributes no lineage even though the claim is covered
        self.assertEqual([e["citation"] for e in report["lineage"]], ["x-1"])


class ScopeTests(unittest.TestCase):
    def test_out_of_scope_recall_is_rejected(self):
        report = verify(evidence=[item(project="proj-quant")])
        assert_blocked(self, report, vcv.OUT_OF_SCOPE_RECALL)

    def test_out_of_scope_rejection_precedes_freshness(self):
        # evidence is otherwise perfectly fresh; scope alone must reject it
        report = verify(evidence=[item(project="proj-other")],
                        scp=scope(valid_through={"src-ops": REF + 100}))
        assert_blocked(self, report, vcv.OUT_OF_SCOPE_RECALL)

    def test_multi_project_scope_accepts_all_declared(self):
        rec = record(claims=[claim("c-1"), claim("c-2", "src-arch")],
                     citations=[citation("x-1", "c-1", "mem_alpha"),
                                citation("x-2", "c-2", "mem_beta")])
        ev = [item(), item(memory_id="mem_beta", project="proj-arch", source_id="src-arch")]
        scp = scope(projects=["proj-jarvis", "proj-arch"],
                    current_versions={"src-ops": VERSION_A, "src-arch": VERSION_A},
                    current_acl={"src-ops": True, "src-arch": True},
                    valid_through={"src-ops": REF, "src-arch": REF})
        self.assertEqual(verify(rec, ev, scp)["status"], vcv.VERIFIED)

    def test_revoked_permission_blocks_claim(self):
        report = verify(evidence=[item(permission="revoked")])
        assert_blocked(self, report, vcv.PERMISSION_REVOKED)

    def test_cross_source_citation_breaks_lineage(self):
        ev = [item(source_id="src-arch")]
        scp = scope(current_versions={"src-ops": VERSION_A, "src-arch": VERSION_A},
                    current_acl={"src-ops": True, "src-arch": True},
                    valid_through={"src-ops": REF, "src-arch": REF})
        report = verify(evidence=ev, scp=scp)
        assert_blocked(self, report, vcv.LINEAGE_MISMATCH)

    def test_fabricated_digest_fails_attestation(self):
        report = verify(scp=scope(attested_digests={"src-ops": "f" * 64}))
        assert_blocked(self, report, vcv.DIGEST_MISMATCH)

    def test_matching_attested_digest_passes(self):
        report = verify(scp=scope(attested_digests={"src-ops": DIGEST_A}))
        self.assertEqual(report["status"], vcv.VERIFIED)

    def test_unknown_memory_id_is_rejected(self):
        report = verify(evidence=[item(memory_id="mem_other")])
        assert_blocked(self, report, vcv.UNKNOWN_MEMORY)
        self.assertEqual(defect_for(report, vcv.UNKNOWN_MEMORY)["memory"], "mem_alpha")
        self.assertIsNone(defect_for(report, vcv.UNKNOWN_MEMORY)["source"])

    def test_conflicting_duplicate_memory_entries_fail_closed(self):
        ev = [item(), item(source_digest=DIGEST_B)]
        report = verify(evidence=ev)
        assert_blocked(self, report, vcv.CONFLICTING_RECALL_EVIDENCE)

    def test_no_recall_evidence_at_all_rejects_record(self):
        report = verify(evidence=[])
        assert_blocked(self, report, vcv.UNKNOWN_MEMORY)


class CoverageTests(unittest.TestCase):
    def test_claims_without_citations_are_flagged_per_claim(self):
        rec = record(claims=[claim("c-1"), claim("c-2")], citations=[])
        report = verify(rec)
        self.assertEqual(report["status"], vcv.REJECTED)
        self.assertEqual(codes(report), [vcv.MISSING_MEMORY_CITATION])
        flagged = [d for d in report["defects"] if d["code"] == vcv.MISSING_MEMORY_CITATION]
        self.assertEqual([d["claim"] for d in flagged], ["c-1", "c-2"])
        self.assertTrue(all(d["detail"] == "claim has no recall citation" for d in flagged))

    def test_record_without_claims_is_rejected(self):
        report = verify(record(claims=[], citations=[]))
        self.assertEqual(report["status"], vcv.REJECTED)
        self.assertEqual(codes(report), [vcv.NO_FACTUAL_CLAIMS])

    def test_partial_coverage_never_silently_passes(self):
        rec = record(claims=[claim("c-1"), claim("c-2")],
                     citations=[citation("x-1", "c-1", "mem_fresh"),
                                citation("x-2", "c-2", "mem_stale")])
        ev = [item(memory_id="mem_fresh"),
              item(memory_id="mem_stale", current=False, reason="STALE")]
        report = verify(rec, ev)
        self.assertEqual(report["status"], vcv.REJECTED)
        self.assertEqual(codes(report), [vcv.COVERAGE_PARTIAL, vcv.MISSING_MEMORY_CITATION,
                                         vcv.NOT_CURRENT_MEMORY])
        self.assertEqual(report["claims_satisfied"], 1)
        self.assertFalse(report["coverage_complete"])


class StructuralTests(unittest.TestCase):
    def assert_reason(self, reason, fn, *args):
        with self.assertRaises(InvalidCorrection) as ctx:
            fn(*args)
        self.assertEqual(ctx.exception.reason, reason)
        self.assertIn(reason, str(ctx.exception))

    def test_malformed_envelope_variants(self):
        bad = record()
        bad["extra"] = 1
        cases = [bad,
                 {k: v for k, v in record().items() if k != "citations"},
                 record(correction="-bad"),
                 record(writer=""),
                 record(claims="not-a-list"),
                 record(claims=[claim(f"c-{i}") for i in range(vcv._MAX_CLAIMS + 1)]),
                 record(citations=[citation(f"x-{i}") for i in range(vcv._MAX_CITATIONS + 1)])]
        for case in cases:
            self.assert_reason("MALFORMED_ENVELOPE", vcv.verify_correction,
                               case, [item()], scope())

    def test_malformed_claim_variants(self):
        bad_claim = dict(claim(), extra=1)
        for case in ([bad_claim], [claim(cid="")], [claim(source="-x")]):
            self.assert_reason("MALFORMED_CLAIM", vcv.verify_correction,
                               record(claims=case), [item()], scope())

    def test_duplicate_claim_identity(self):
        self.assert_reason("DUPLICATE_IDENTITY", vcv.verify_correction,
                           record(claims=[claim("c-1"), claim("c-1")]), [item()], scope())

    def test_malformed_citation_and_disconnection(self):
        self.assert_reason("MALFORMED_CITATION", vcv.verify_correction,
                           record(citations=[dict(citation(), extra=1)]), [item()], scope())
        self.assert_reason("MALFORMED_CITATION", vcv.verify_correction,
                           record(citations=[citation(memory_id=" untrimmed")]),
                           [item()], scope())
        self.assert_reason("DISCONNECTED_CITATION", vcv.verify_correction,
                           record(citations=[citation(claim_id="c-ghost")]), [item()], scope())
        self.assert_reason("DUPLICATE_IDENTITY", vcv.verify_correction,
                           record(citations=[citation("x-1"), citation("x-1")]),
                           [item()], scope())

    def test_malformed_evidence_variants(self):
        cases = [
            [{"memory_id": "mem_alpha"}],  # missing required keys
            ["not-a-dict"],
            [item(timestamp="1767225600")],
            [item(timestamp=True)],
            [item(timestamp=-1)],
            [item(source_digest="a" * 63)],
            [item(source_version="A" * 40)],  # uppercase is not the recall hex format
            [item(permission="maybe")],
            [item(reason="")],
            "not-a-list",
            [item() for _ in range(vcv._MAX_EVIDENCE + 1)],
        ]
        for case in cases:
            self.assert_reason("MALFORMED_EVIDENCE", vcv.verify_correction,
                               record(), case, scope())

    def test_malformed_scope_variants(self):
        cases = [
            {k: v for k, v in scope().items() if k != "reference_time"},
            scope(extra=1),
            scope(reference_time=-1),
            scope(reference_time="1767225600"),
            scope(reference_time=True),
            scope(projects="proj-jarvis"),
            scope(projects=[""]),
            scope(projects=[" proj"]),
            scope(current_versions={"src-ops": "short"}),
            scope(current_versions={"-bad": VERSION_A}),
            scope(current_acl={"src-ops": "yes"}),
            scope(valid_through={"src-ops": -5}),
            scope(attested_digests={"src-ops": "zz" * 32}),
        ]
        for case in cases:
            self.assert_reason("MALFORMED_SCOPE", vcv.verify_correction,
                               record(), [item()], case)

    def test_inputs_are_not_mutated(self):
        rec, ev, scp = record(), [item()], scope()
        frozen = (copy.deepcopy(rec), copy.deepcopy(ev), copy.deepcopy(scp))
        vcv.verify_correction(rec, ev, scp)
        self.assertEqual((rec, ev, scp), frozen)


def recall_descriptor(mid, project, status="current", archived=False,
                      text="calibre ledger correction", timestamp=REF - 86400):
    return {"memory_id": mid, "project": project, "source_id": "src-ops",
            "source_version": VERSION_A, "permission": "granted", "status": status,
            "timestamp": timestamp, "text": text, "archived": archived,
            "source_digest": DIGEST_A}


class RecallIntegrationTests(unittest.TestCase):
    """Feed the real m03/preflight1 recall output into the verifier."""

    def test_real_recall_output_feeds_lineage_linked_verdict(self):
        memories = [recall_descriptor("mem_alpha", "proj-jarvis"),
                    recall_descriptor("mem_foreign", "proj-quant")]
        result = memory_recall_scope.recall(memories,
                                            {"terms": "calibre", "project": "proj-jarvis", "now": REF})
        self.assertEqual([i["memory_id"] for i in result["items"]], ["mem_alpha"])
        self.assertIn("SCOPE_MISMATCH", [e["reason"] for e in result["excluded"]])
        report = verify(evidence=result["items"])
        self.assertEqual(report["status"], vcv.VERIFIED)
        self.assertEqual(report["lineage"][0]["memory_id"], "mem_alpha")
        self.assertEqual(report["lineage"][0]["source_digest"], DIGEST_A)

    def test_recall_excludes_foreign_project_so_it_never_enters_evidence(self):
        memories = [recall_descriptor("mem_foreign", "proj-quant")]
        result = memory_recall_scope.recall(memories,
                                            {"terms": "calibre", "project": "proj-jarvis", "now": REF})
        self.assertEqual(result["items"], [])
        # smuggling the foreign descriptor straight to the verifier still fails
        smuggled = dict(memories[0], current=True, reason="LEXICAL_EXACT_MATCH")
        rec = record(citations=[citation(memory_id="mem_foreign")])
        report = verify(rec, [smuggled])
        assert_blocked(self, report, vcv.OUT_OF_SCOPE_RECALL)

    def test_real_recall_stale_entry_from_archive_view_cannot_satisfy(self):
        memories = [recall_descriptor("mem_old", "proj-jarvis", status="stale", archived=True)]
        result = memory_recall_scope.recall(
            memories, {"terms": "calibre", "project": "proj-jarvis", "now": REF,
                       "mode": "archive", "include_archived": True})
        self.assertEqual(len(result["items"]), 1)
        stale = result["items"][0]
        self.assertFalse(stale["current"])
        self.assertEqual(stale["reason"], "STALE")
        rec = record(citations=[citation(memory_id="mem_old")])
        report = verify(rec, [stale])
        assert_blocked(self, report, vcv.NOT_CURRENT_MEMORY)

    def test_recall_horizon_window_bounds_the_evidence(self):
        memories = [recall_descriptor("mem_ancient", "proj-jarvis", timestamp=100)]
        result = memory_recall_scope.recall(
            memories, {"terms": "calibre", "project": "proj-jarvis", "now": REF,
                       "time_horizon_start": REF - 86400})
        self.assertEqual(result["items"], [])
        self.assertIn("OUTSIDE_TIME_HORIZON", [e["reason"] for e in result["excluded"]])


class FreshnessParityTests(unittest.TestCase):
    """The bridge's freshness gate must agree with source_freshness verdicts."""

    ISO_REF = "2026-01-01T00:00:00Z"
    ISO_OBSERVED = "2025-12-31T23:00:00Z"

    def judge(self, version, valid_at):
        return source_freshness.judge_source_freshness(
            [source_freshness.SourceRef(identity="src-ops", version=version,
                                        valid_at=valid_at, observed_at=self.ISO_OBSERVED)],
            current_versions={"src-ops": VERSION_A},
            current_acl={"src-ops": True},
            reference_time=self.ISO_REF)

    def test_current_evidence_is_accepted_by_both(self):
        judgment = self.judge(VERSION_A, self.ISO_REF)
        self.assertEqual(len(judgment.references), 1)
        self.assertEqual(verify()["status"], vcv.VERIFIED)

    def test_outdated_version_is_stale_for_both(self):
        judgment = self.judge(VERSION_B, self.ISO_REF)
        self.assertEqual([(r.status, r.reason) for r in judgment.rejections],
                         [(source_freshness.STALE, "CURRENT_VERSION_NOT_PRESENT")])
        report = verify(evidence=[item(source_version=VERSION_B)])
        assert_blocked(self, report, vcv.STALE_VERSION)

    def test_passed_validity_cutoff_is_stale_for_both(self):
        judgment = self.judge(VERSION_A, "2025-12-31T23:59:59Z")
        self.assertEqual([(r.status, r.reason) for r in judgment.rejections],
                         [(source_freshness.STALE, "VALIDITY_CUTOFF_PASSED")])
        report = verify(scp=scope(valid_through={"src-ops": REF - 1}))
        assert_blocked(self, report, vcv.STALE_SOURCE)

    def test_missing_acl_is_inaccessible_for_both(self):
        judgment = source_freshness.judge_source_freshness(
            [source_freshness.SourceRef(identity="src-ops", version=VERSION_A,
                                        valid_at=self.ISO_REF, observed_at=self.ISO_OBSERVED)],
            current_versions={"src-ops": VERSION_A},
            current_acl={},
            reference_time=self.ISO_REF)
        self.assertEqual([(r.status, r.reason) for r in judgment.rejections],
                         [(source_freshness.INACCESSIBLE, "CURRENT_ACL_NOT_GRANTED")])
        report = verify(scp=scope(current_acl={}))
        assert_blocked(self, report, vcv.INACCESSIBLE_SOURCE)


if __name__ == "__main__":
    unittest.main()
