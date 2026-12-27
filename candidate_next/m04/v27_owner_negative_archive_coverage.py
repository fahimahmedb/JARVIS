"""Bind a covered negative literal report to archived independent review evidence.

Pure stdlib. The validator never grants authority: it either refuses (fail
closed with a stable refusal code) or returns a read-only negative verdict that
stays an absence. `DONE_VERIFIED`, acceptance, and replay requests are never
produced here.
"""
import hashlib
import json
import re

# Contracts mirrored from the real reference modules:
#   jarvis/document_service.py  (_negative_report, read_negative_observation)
#   jarvis/m06_archive.py        (_observe, ARCHIVE_FIELDS)
#   jarvis/m06_review.py         (ANCHOR)
NEGATIVE_SCHEMA = "JARVIS-M03-D04-LITERAL-ABSENCE/1"
NEGATIVE_STATUS = "DEV_REQUESTED_LITERALS_ABSENT"
ARCHIVE_ONLY_STATUS = "DEV_ARCHIVE_MATCH_ONLY"

ANCHOR = ("project", "task_id", "request_digest", "objective_version", "owner",
          "generation", "profiled_fence_sha256", "attempt_id")
ARCHIVE_FIELDS = ANCHOR + ("archive_sha256", "review_sha256")
OBSERVATION_FLAGS = frozenset({
    "quarantined", "stop", "authority_current",
    "lease_invalidated", "post_snapshot_effects",
})
SCOPE_FIELDS = ("blob", "source_sha256", "path_request_sha256",
                "raw_wire_sha256", "profiled_text_sha256")

REPORT_FIELDS = frozenset({
    "schema", "status", "task_id", "project", "source_commit", "attempt_id",
    "generation", "request_digest", "objective_version", "envelope_sha256",
    "profiled_fence_sha256", "review_sha256", "observations_sha256",
    "scope_sha256", "origin_sha256", "queue_contract_sha256", "paths",
    "literals_checked", "matched_lines", "authority_granted", "citations",
    "task_finish", "live_mission_finish", "semantic_claim", "no_retry",
    "report_sha256",
})

EXPECTED_FIELDS = frozenset({
    "project", "task_id", "source_commit", "request_digest", "generation",
    "objective_version", "attempt_id", "profiled_fence_sha256",
    "report_sha256",
})

HEX64 = re.compile(r"[0-9a-f]{64}\Z")

# Verdict vocabulary: strictly negative/read-only.
VERDICT = "NEGATIVE_EVIDENCE_COVERED"
DONE = "DONE_VERIFIED"


class NegativeCoverageRefusal(ValueError):
    """Fail-closed refusal; carries a stable machine-readable code."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _need(ok, code):
    if not ok:
        raise NegativeCoverageRefusal(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def _hash(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def _hex(value):
    return type(value) is str and HEX64.fullmatch(value) is not None


def _binding(report, expected):
    """Independent controller pins must match the report exactly."""
    _need(type(expected) is dict and expected.keys() == EXPECTED_FIELDS,
          "NEGATIVE_EXPECTED_FIELDS")
    for key in expected:
        _need(report.get(key) == expected[key], "NEGATIVE_BINDING_MISMATCH")
    _need(type(report.get("source_commit")) is str and report["source_commit"] != "",
          "NEGATIVE_BINDING_MISMATCH")
    _need(isinstance(report["generation"], int)
          and not isinstance(report["generation"], bool)
          and report["generation"] >= 1, "NEGATIVE_BINDING_MISMATCH")
    for key in ("request_digest", "profiled_fence_sha256", "attempt_id",
                "envelope_sha256", "observations_sha256", "origin_sha256",
                "queue_contract_sha256"):
        _need(_hex(report.get(key)), "NEGATIVE_BINDING_MISMATCH")


def _absence_shape(report):
    """A covered absence is terminal-negative only: never a success."""
    _need(report.get("schema") == NEGATIVE_SCHEMA
          and report.get("status") == NEGATIVE_STATUS, "NEGATIVE_SCHEMA_MISMATCH")
    _need(report.get("matched_lines") == 0 and report.get("citations") == 0
          and report.get("authority_granted") is False
          and report.get("semantic_claim") == "UNKNOWN"
          and report.get("task_finish") == "NOT_EXECUTED"
          and report.get("live_mission_finish") == "NOT_EXECUTED"
          and report.get("no_retry") is True, "NEGATIVE_NOT_FINAL_ABSENCE")
    _need(DONE not in (report.get("status"), report.get("task_finish"),
                       report.get("live_mission_finish")),
          "NEGATIVE_NOT_FINAL_ABSENCE")
    _need(isinstance(report.get("paths"), int)
          and not isinstance(report.get("paths"), bool)
          and report["paths"] >= 1
          and isinstance(report.get("literals_checked"), int)
          and not isinstance(report.get("literals_checked"), bool)
          and report["literals_checked"] >= 1, "NEGATIVE_COVERAGE_INCOMPLETE")


def _check_scope(report, scopes):
    """Every covered path keeps its full source/wire hash set."""
    _need(type(scopes) is list and len(scopes) == report["paths"],
          "NEGATIVE_COVERAGE_INCOMPLETE")
    blobs = []
    for entry in scopes:
        _need(type(entry) is dict
              and entry.keys() == frozenset(SCOPE_FIELDS),
              "NEGATIVE_SCOPE_FIELDS")
        for field in SCOPE_FIELDS:
            _need(_hex(entry[field]), "NEGATIVE_COVERAGE_INCOMPLETE")
        blobs.append(entry["blob"])
    _need(len(set(blobs)) == len(blobs), "NEGATIVE_AMBIGUOUS_SOURCE")
    _need(_hash(scopes) == report.get("scope_sha256"),
          "NEGATIVE_SCOPE_DIGEST_MISMATCH")
    return blobs


def _check_coverage_attestations(report, blobs, coverage):
    """Partial pages, omitted hits, or ambiguity cannot evidence absence."""
    _need(type(coverage) is list and len(coverage) == report["paths"],
          "NEGATIVE_COVERAGE_INCOMPLETE")
    seen = set()
    for att in coverage:
        _need(type(att) is dict and att.get("blob") in blobs,
              "NEGATIVE_COVERAGE_INCOMPLETE")
        _need(att["blob"] not in seen, "NEGATIVE_AMBIGUOUS_SOURCE")
        seen.add(att["blob"])
        _need(att.get("controller_coverage") == "COMPLETE_VERIFIED"
              and att.get("matches") == 0
              and type(att.get("shown")) is int
              and att.get("shown") == att.get("omitted") == 0
              and att.get("partial_page") is False
              and att.get("ambiguous") is False,
              "NEGATIVE_COVERAGE_INCOMPLETE")
    _need(seen == set(blobs), "NEGATIVE_COVERAGE_INCOMPLETE")


def _check_observation(report, observation, review):
    """Fresh archive observation must anchor the same attempt and review."""
    _need(type(observation) is dict
          and observation.keys() == set(ARCHIVE_FIELDS) | OBSERVATION_FLAGS,
          "NEGATIVE_OBSERVATION_FIELDS")
    _need(observation.get("quarantined") is True
          and observation.get("stop") is False
          and observation.get("authority_current") is True
          and observation.get("lease_invalidated") is True
          and observation.get("post_snapshot_effects") == "RECONCILED",
          "NEGATIVE_OBSERVATION_STATE")
    for key in ("task_id", "archive_sha256", "review_sha256", "attempt_id"):
        _need(_hex(observation.get(key)), "NEGATIVE_OBSERVATION_FIELDS")
    _need(observation.get("project") == report.get("project")
          and observation.get("task_id") == report.get("task_id")
          and observation.get("request_digest") == report.get("request_digest")
          and observation.get("generation") == report.get("generation")
          and observation.get("objective_version") == report.get("objective_version")
          and observation.get("attempt_id") == report.get("attempt_id")
          and observation.get("profiled_fence_sha256") == report.get("profiled_fence_sha256")
          and observation.get("review_sha256") == report.get("review_sha256"),
          "NEGATIVE_OBSERVATION_DRIFT")
    _need(type(review) is dict
          and set(review) == set(ANCHOR) | {"review_sha256"},
          "NEGATIVE_REVIEW_FIELDS")
    for key in ANCHOR:
        _need(canonical(review.get(key)) == canonical(observation.get(key)),
              "NEGATIVE_REVIEW_ANCHOR_MISMATCH")
    _need(_hex(review.get("review_sha256"))
          and review["review_sha256"] == report.get("review_sha256"),
          "NEGATIVE_REVIEW_ANCHOR_MISMATCH")


def _check_independence(review, writer):
    """The reviewing family must be independent of the writing family."""
    _need(type(writer) is str and writer.strip() != "",
          "NEGATIVE_WRITER_REQUIRED")
    owner = review.get("owner")
    _need(type(owner) is str and owner.strip() != "",
          "NEGATIVE_REVIEW_NOT_INDEPENDENT")
    _need(owner != writer, "NEGATIVE_REVIEW_NOT_INDEPENDENT")


def validate_negative_archive_coverage(report, *, scopes, coverage,
                                        observation, review, expected,
                                        writer):
    """Validate a covered negative report against archived review evidence.

    Returns a read-only negative verdict dict, or raises
    NegativeCoverageRefusal. The verdict is always an absence: no authority,
    no acceptance, no replay request, and never DONE_VERIFIED.
    """
    _need(type(report) is dict and report.keys() == REPORT_FIELDS,
          "NEGATIVE_REPORT_FIELDS")
    body = {k: v for k, v in report.items() if k != "report_sha256"}
    _need(_hash(body) == report.get("report_sha256"),
          "NEGATIVE_REPORT_PIN_MISMATCH")
    _binding(report, expected)
    _need(report["report_sha256"] == expected["report_sha256"],
          "NEGATIVE_REPORT_PIN_MISMATCH")
    _absence_shape(report)
    blobs = _check_scope(report, scopes)
    _check_coverage_attestations(report, blobs, coverage)
    _check_observation(report, observation, review)
    _check_independence(review, writer)
    _need(report.get("status") != DONE, "NEGATIVE_NOT_FINAL_ABSENCE")
    return {
        "verdict": VERDICT,
        "report_status": report["status"],
        "report_sha256": report["report_sha256"],
        "review_sha256": report["review_sha256"],
        "archive_sha256": observation["archive_sha256"],
        "task_finish": "NOT_EXECUTED",
        "matched_lines": 0,
        "authority_granted": False,
        "acceptance_emitted": False,
        "replay_requested": False,
        "done_verified": False,
        "paths": report["paths"],
        "literals_checked": report["literals_checked"],
        "read_only": True,
    }


def build_negative_verdict(report, **kwargs):
    """Convenience alias: same fail-closed contract as the primary entry."""
    return validate_negative_archive_coverage(report, **kwargs)
