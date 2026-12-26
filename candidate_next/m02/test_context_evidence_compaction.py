"""Synthetic nominal and negative tests for B85 context evidence compaction.

Traceability: PRODUCT:F04/F05/F16/F17/F28 and INT:INT01/INT02/INT06.
No source adapter, private corpus, model, runtime or network is used.  B42
freshness, B56 synthesis and dependency integration are outside this candidate.
"""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import unittest

from context_evidence_compaction import SOURCE_REFS, select_context


BASE_SHA = "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d"
SOURCE = "fixture://m02/b85"


def evidence(
    citation_id: str,
    cost: object = 4,
    *,
    text: str | None = None,
    source: str = SOURCE,
    revision: str = BASE_SHA,
    rights: list[str] | None = None,
    priority: int = 100,
    **extra: object,
) -> dict[str, object]:
    item: dict[str, object] = {
        "citation_id": citation_id,
        "source": source,
        "revision": revision,
        "required_rights": ["fixture:read"] if rights is None else rights,
        "text": f"synthetic evidence: {citation_id}" if text is None else text,
        "cost_units": cost,
        "priority": priority,
    }
    item.update(extra)
    return item


def request(
    mandatory: list[str] | None = None,
    *,
    budget: object = 20,
    admitted_budget: object = 20,
    model: str = "synthetic-controller-model",
    admitted_models: list[str] | None = None,
    contradictions: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    return {
        "request_id": "synthetic-request-b85",
        "model": model,
        "admitted_models": (
            ["synthetic-controller-model"]
            if admitted_models is None
            else admitted_models
        ),
        "budget_units": budget,
        "admitted_budget_units": admitted_budget,
        "source_revisions": {SOURCE: BASE_SHA},
        "mandatory_citations": ["must"] if mandatory is None else mandatory,
        "unresolved_contradictions": [] if contradictions is None else contradictions,
    }


class ContextEvidenceCompactionTests(unittest.TestCase):
    def test_nominal_exact_units_preserve_evidence_and_citations(self) -> None:
        items = [
            evidence("optional", 5, text="complete optional synthetic text", priority=20),
            evidence("must", 7, text="complete mandatory synthetic text", priority=999),
        ]
        result = select_context(request(budget=12), items, {"fixture:read"})

        self.assertEqual(result["status"], "OK")
        self.assertIsNone(result["reason"])
        self.assertEqual(result["used_units"], 12)
        self.assertEqual(result["remaining_units"], 0)
        self.assertEqual(
            [item["citation_id"] for item in result["selected"]],
            ["must", "optional"],
        )
        self.assertEqual(result["selected"][0]["text"], "complete mandatory synthetic text")
        self.assertEqual(result["selected"][1]["text"], "complete optional synthetic text")
        self.assertEqual(
            result["citations"][0],
            {
                "citation_id": "must",
                "source": SOURCE,
                "revision": BASE_SHA,
                "sha256": hashlib.sha256(b"complete mandatory synthetic text").hexdigest(),
            },
        )
        self.assertEqual(result["exclusions"], [])
        self.assertEqual(result["generation"], "NOT_PERFORMED")
        self.assertEqual(result["integration"], "UNKNOWN")

    def test_exact_duplicate_is_excluded_without_double_cost(self) -> None:
        original = evidence("must", 4)
        result = select_context(
            request(budget=4), [original, deepcopy(original)], {"fixture:read"}
        )

        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["used_units"], 4)
        self.assertEqual(len(result["selected"]), 1)
        self.assertEqual(len(result["exclusions"]), 1)
        self.assertEqual(result["exclusions"][0]["reason"], "DUPLICATE")
        self.assertEqual(result["exclusions"][0]["duplicate_of"], "must")

    def test_conflicting_duplicate_is_unknown_and_never_arbitrated_by_order(self) -> None:
        first = evidence("must", 4, text="first synthetic version")
        conflicting = evidence("must", 4, text="conflicting synthetic version")
        result = select_context(request(), [first, conflicting], {"fixture:read"})

        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["reason"], "CONFLICTING_DUPLICATE")
        self.assertEqual(result["selected"], [])
        self.assertEqual(result["used_units"], 0)
        self.assertEqual(
            [entry["reason"] for entry in result["exclusions"]],
            ["CONFLICTING_DUPLICATE", "CONFLICTING_DUPLICATE"],
        )

    def test_duplicate_representative_is_explicitly_excluded_on_other_unknown(self) -> None:
        original = evidence("must", 4)
        bad_optional = evidence("optional", None)
        result = select_context(
            request(), [original, deepcopy(original), bad_optional], {"fixture:read"}
        )

        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["reason"], "EXACT_BUDGET_ESTIMATE_ABSENT")
        self.assertEqual(result["selected"], [])
        self.assertEqual(
            [entry["reason"] for entry in result["exclusions"]],
            ["DUPLICATE", "EXACT_UNITS_ABSENT", "NOT_SELECTED_UNKNOWN"],
        )
        self.assertEqual(result["exclusions"][2]["input_index"], 0)

    def test_revoked_mandatory_evidence_is_unknown(self) -> None:
        result = select_context(request(), [evidence("must")], set())

        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["reason"], "MANDATORY_EVIDENCE_UNAVAILABLE")
        self.assertEqual(result["selected"], [])
        self.assertEqual(
            result["exclusions"][0]["reason"], "CURRENT_RIGHTS_NOT_GRANTED"
        )
        self.assertEqual(result["exclusions"][0]["missing_rights"], ["fixture:read"])

    def test_revoked_optional_evidence_is_excluded_without_losing_mandatory(self) -> None:
        items = [
            evidence("must", 4),
            evidence("optional", 1, rights=["fixture:revoked"]),
        ]
        result = select_context(
            request(), items, {"fixture:read": True, "fixture:revoked": False}
        )

        self.assertEqual(result["status"], "OK")
        self.assertEqual(
            [item["citation_id"] for item in result["selected"]], ["must"]
        )
        self.assertEqual(result["used_units"], 4)
        self.assertEqual(result["exclusions"][0]["citation_id"], "optional")
        self.assertEqual(
            result["exclusions"][0]["reason"], "CURRENT_RIGHTS_NOT_GRANTED"
        )

    def test_oversized_mandatory_evidence_returns_criteria_overflow(self) -> None:
        result = select_context(
            request(budget=10), [evidence("must", 11)], {"fixture:read"}
        )

        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["reason"], "CRITERIA_OVERFLOW")
        self.assertEqual(result["selected"], [])
        self.assertEqual(result["used_units"], 0)
        self.assertIn("NOT_SELECTED_UNKNOWN", {
            entry["reason"] for entry in result["exclusions"]
        })

    def test_optional_overflow_is_an_explicit_exclusion_not_an_unknown(self) -> None:
        items = [evidence("must", 5), evidence("optional", 6)]
        result = select_context(request(budget=10), items, {"fixture:read"})

        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["used_units"], 5)
        self.assertEqual(result["remaining_units"], 5)
        self.assertEqual(
            result["exclusions"],
            [
                {
                    "reason": "BUDGET_EXCEEDED_OPTIONAL",
                    "citation_id": "optional",
                    "source": SOURCE,
                    "revision": BASE_SHA,
                    "input_index": 1,
                }
            ],
        )

    def test_mandatory_cannot_be_displaced_by_optional_priority(self) -> None:
        items = [
            evidence("optional", 10, priority=-100),
            evidence("must", 10, priority=999),
        ]
        result = select_context(request(budget=10), items, {"fixture:read"})

        self.assertEqual(result["status"], "OK")
        self.assertEqual(
            [item["citation_id"] for item in result["selected"]], ["must"]
        )
        self.assertEqual(result["exclusions"][0]["reason"], "BUDGET_EXCEEDED_OPTIONAL")

    def test_estimate_without_exact_units_is_unknown(self) -> None:
        item = evidence("must", 7)
        del item["cost_units"]
        item["estimated_units"] = 7
        result = select_context(request(), [item], {"fixture:read"})

        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["reason"], "EXACT_BUDGET_ESTIMATE_ABSENT")
        self.assertEqual(result["selected"], [])
        self.assertEqual(result["exclusions"][0]["reason"], "EXACT_UNITS_ABSENT")

    def test_non_exact_unit_values_are_rejected(self) -> None:
        for invalid_cost in (True, 7.0, -1, "7", None):
            with self.subTest(invalid_cost=invalid_cost):
                result = select_context(
                    request(), [evidence("must", invalid_cost)], {"fixture:read"}
                )
                self.assertEqual(result["status"], "UNKNOWN")
                self.assertEqual(result["reason"], "EXACT_BUDGET_ESTIMATE_ABSENT")
                self.assertEqual(result["selected"], [])

    def test_unresolved_contradiction_is_preserved_with_unknown_verdict(self) -> None:
        contradiction = {"id": "c-synthetic", "citations": ["left", "right"]}
        items = [
            evidence("must", 3),
            evidence("left", 2, text="synthetic assertion A"),
            evidence("right", 2, text="synthetic assertion not-A"),
            evidence("optional", 1),
        ]
        result = select_context(
            request(budget=8, contradictions=[contradiction]),
            items,
            {"fixture:read"},
        )

        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["reason"], "UNRESOLVED_CONTRADICTION")
        self.assertEqual(result["used_units"], 8)
        self.assertEqual(
            [item["citation_id"] for item in result["selected"]],
            ["must", "left", "right", "optional"],
        )
        self.assertEqual(result["selected"][1]["text"], "synthetic assertion A")
        self.assertEqual(result["selected"][2]["text"], "synthetic assertion not-A")
        self.assertEqual(result["unresolved_contradictions"], [contradiction])

    def test_contradiction_overflow_has_no_partial_selection(self) -> None:
        contradiction = {"id": "c-synthetic", "citations": ["left", "right"]}
        result = select_context(
            request(mandatory=[], budget=10, contradictions=[contradiction]),
            [evidence("left", 6), evidence("right", 6)],
            {"fixture:read"},
        )

        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["reason"], "CRITERIA_OVERFLOW")
        self.assertEqual(result["selected"], [])
        self.assertEqual(result["used_units"], 0)

    def test_missing_contradiction_side_is_unknown(self) -> None:
        contradiction = {"id": "c-synthetic", "citations": ["left", "right"]}
        result = select_context(
            request(mandatory=[], contradictions=[contradiction]),
            [evidence("left")],
            {"fixture:read"},
        )

        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["reason"], "CONTRADICTION_EVIDENCE_UNAVAILABLE")
        self.assertEqual(result["selected"], [])

    def test_missing_mandatory_citation_is_unknown(self) -> None:
        result = select_context(
            request(), [evidence("unrelated")], {"fixture:read"}
        )

        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["reason"], "MANDATORY_EVIDENCE_UNAVAILABLE")
        self.assertEqual(result["selected"], [])

    def test_revision_and_source_admission_are_exact(self) -> None:
        items = [
            evidence("must", 3),
            evidence("wrong-revision", 1, revision="0" * 40),
            evidence("wrong-source", 1, source="fixture://not-pinned"),
        ]
        result = select_context(request(), items, {"fixture:read"})

        self.assertEqual(result["status"], "OK")
        self.assertEqual(
            [item["citation_id"] for item in result["selected"]], ["must"]
        )
        self.assertEqual(
            {entry["reason"] for entry in result["exclusions"]},
            {"REVISION_MISMATCH", "SOURCE_NOT_ADMITTED"},
        )

    def test_model_and_budget_require_explicit_controller_admission(self) -> None:
        cases = (
            (request(model="not-admitted"), "MODEL_NOT_ADMITTED"),
            (request(budget=21, admitted_budget=20), "BUDGET_NOT_ADMITTED"),
        )
        for candidate_request, expected_reason in cases:
            with self.subTest(expected_reason=expected_reason):
                result = select_context(
                    candidate_request, [evidence("must")], {"fixture:read"}
                )
                self.assertEqual(result["status"], "UNKNOWN")
                self.assertEqual(result["reason"], expected_reason)
                self.assertEqual(result["selected"], [])
                self.assertEqual(
                    result["exclusions"][0]["reason"], "REQUEST_NOT_ADMITTED"
                )

    def test_declared_content_hash_mismatch_fails_closed(self) -> None:
        item = evidence("must", sha256="0" * 64)
        result = select_context(request(), [item], {"fixture:read"})

        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["reason"], "EVIDENCE_INTEGRITY_MISMATCH")
        self.assertEqual(result["selected"], [])
        self.assertEqual(result["exclusions"][0]["reason"], "CONTENT_HASH_MISMATCH")

    def test_inputs_are_not_mutated_and_result_is_json_serializable(self) -> None:
        candidate_request = request(contradictions=[])
        items = [evidence("must"), evidence("optional")]
        rights = {"fixture:read": True}
        snapshot = deepcopy((candidate_request, items, rights))

        result = select_context(candidate_request, items, rights)

        self.assertEqual((candidate_request, items, rights), snapshot)
        json.dumps(result, sort_keys=True)
        self.assertEqual(
            SOURCE_REFS,
            (
                "PRODUCT:F04",
                "PRODUCT:F05",
                "PRODUCT:F16",
                "PRODUCT:F17",
                "PRODUCT:F28",
                "INT:INT01",
                "INT:INT02",
                "INT:INT06",
            ),
        )


if __name__ == "__main__":
    unittest.main()
