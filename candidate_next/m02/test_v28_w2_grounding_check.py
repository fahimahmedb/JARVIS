"""Acceptance tests for the pure V28-W2 erasure tombstone grounding check.

All fixtures are synthetic in-memory values.  No source text, network, model,
production registry or external authority is used.  The RepositoryIntegration
class calls the real read-only sibling modules ``source_freshness`` and
``preflight1.argument_lineage`` to prove the composition surface.  Every test
executes: there are zero skipped or expected-failure cases.  Run from the
repository root with the Controller's exact unittest discovery command.
"""

from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import socket
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import preflight1.argument_lineage as argument_lineage
import source_freshness

from v28_w2_grounding_check import (
    ERASED,
    FAIL,
    GROUNDED_ON_ERASED_CONTENT,
    INPUT_SCHEMA,
    LIMITS,
    MAX_CLAIMS,
    MAX_TOMBSTONES,
    PARTIAL,
    PASS,
    RESULT_SCHEMA,
    SUPPORTED,
    GroundingRefusal,
    UNKNOWN,
    canonical_json,
    check_grounding,
    encode_result,
    grounding_check,
    provenance_digest,
    result_digest,
    run_grounding_check,
)

PROJECT = "JARVIS"
BASE = "127728f6efa631d7d2988340688de92f6722bc10"
OTHER_BASE = "0" * 40
CURRENT_SHA = "a" * 64
ERASED_SHA = "b" * 64
STUB_SHA = "c" * 64
SOURCE_A = "docs/a.md"
SOURCE_B = "docs/b.md"
REFERENCE_TIME = "2026-12-20T00:00:00Z"
ERASED_AT = "2026-12-19T00:00:00Z"
AUTHORITY = "gdpr:erasure-order-42"

# Identifiers valid in the grounding check and in both sibling modules, used
# by the RepositoryIntegration composition tests against the real modules.
WIRE_SOURCE = "m02.wire.docs-a"
REVISION_OLD = "rev:r1"
REVISION_CURRENT = "rev:r2"
LINEAGE_AUTH = "auth:wire-1"


def pin(source=SOURCE_A, *, project=PROJECT, base_sha=BASE, sha256=CURRENT_SHA):
    return {"source": source, "project": project, "base_sha": base_sha, "sha256": sha256}


def tombstone(
    tombstone_id="tomb:1",
    *,
    source=SOURCE_A,
    base_sha=BASE,
    erased_sha256=ERASED_SHA,
    retained_stub_sha256=STUB_SHA,
    authority=AUTHORITY,
    erased_at=ERASED_AT,
):
    return {
        "id": tombstone_id,
        "source": source,
        "base_sha": base_sha,
        "erased_sha256": erased_sha256,
        "retained_stub_sha256": retained_stub_sha256,
        "authority": authority,
        "erased_at": erased_at,
    }


def reference(source=SOURCE_A, *, sha256=CURRENT_SHA):
    return {"source": source, "sha256": sha256}


def claim(claim_id="claim:1", references=None):
    if references is None:
        references = [reference()]
    return {"id": claim_id, "references": references}


def envelope(
    claims=None,
    tombstones=None,
    pins=None,
    *,
    schema=INPUT_SCHEMA,
    project=PROJECT,
    base_sha=BASE,
    reference_time=REFERENCE_TIME,
):
    if claims is None:
        claims = [claim()]
    if tombstones is None:
        tombstones = [tombstone()]
    if pins is None:
        pins = [pin(), pin(SOURCE_B, sha256="d" * 64)]
    return {
        "schema": schema,
        "project": project,
        "base_sha": base_sha,
        "reference_time": reference_time,
        "claims": claims,
        "tombstones": tombstones,
        "pins": pins,
    }


class NominalBehaviour(unittest.TestCase):
    def test_supported_grounding_passes(self):
        result = run_grounding_check(envelope())
        self.assertEqual(result["decision"], PASS)
        self.assertEqual(result["schema"], RESULT_SCHEMA)
        self.assertEqual(result["project"], PROJECT)
        self.assertEqual(result["base_sha"], BASE)
        self.assertEqual(result["reference_time"], REFERENCE_TIME)
        self.assertEqual(result["truth_status"], UNKNOWN)
        self.assertEqual(result["authority_granted"], False)
        self.assertEqual(result["external_effects"], "NONE")
        self.assertEqual(result["limits"], list(LIMITS))
        self.assertEqual([claim["status"] for claim in result["claims"]], [SUPPORTED])
        self.assertEqual(result["violations"], [])

    def test_result_carries_explicit_provenance_digests(self):
        result = run_grounding_check(envelope())
        self.assertEqual(result["result_sha256"], result_digest(result))
        self.assertEqual(
            set(result["digests"]),
            {"claim_set_sha256", "tombstone_set_sha256", "pin_registry_sha256"},
        )
        claim = result["claims"][0]
        tombstone = result["tombstones"][0]
        self.assertRegex(claim["claim_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(tombstone["tombstone_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(claim["references"][0]["reference_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(
            result["digests"]["claim_set_sha256"], provenance_digest(result["claims"])
        )
        self.assertEqual(
            result["digests"]["tombstone_set_sha256"],
            provenance_digest(result["tombstones"]),
        )

    def test_erased_grounding_fails_with_violation(self):
        claims = [claim("claim:1", [reference(sha256=ERASED_SHA)]), claim("claim:2")]
        result = run_grounding_check(envelope(claims=claims))
        self.assertEqual(result["decision"], FAIL)
        self.assertEqual([claim["status"] for claim in result["claims"]], [ERASED, SUPPORTED])
        self.assertEqual(len(result["violations"]), 1)
        violation = result["violations"][0]
        self.assertEqual(violation["claim"], "claim:1")
        self.assertEqual(violation["source"], SOURCE_A)
        self.assertEqual(violation["sha256"], ERASED_SHA)
        self.assertEqual(violation["tombstone"], "tomb:1")
        self.assertEqual(violation["authority"], AUTHORITY)
        self.assertEqual(violation["reason"], GROUNDED_ON_ERASED_CONTENT)

    def test_reference_free_claim_makes_partial(self):
        claims = [claim("claim:1"), claim("claim:2", [])]
        result = run_grounding_check(envelope(claims=claims))
        self.assertEqual(result["decision"], PARTIAL)
        self.assertEqual(
            result["unknowns"],
            [{"claim": "claim:2", "reason": "EVIDENCE_ABSENT", "status": UNKNOWN}],
        )

    def test_only_reference_free_claims_stay_unknown(self):
        result = run_grounding_check(envelope(claims=[claim("claim:1", [])]))
        self.assertEqual(result["decision"], UNKNOWN)
        self.assertEqual(result["claims"][0]["status"], UNKNOWN)
        self.assertEqual(result["violations"], [])

    def test_erased_takes_precedence_over_partial(self):
        claims = [claim("claim:1", []), claim("claim:2", [reference(sha256=ERASED_SHA)])]
        result = run_grounding_check(envelope(claims=claims))
        self.assertEqual(result["decision"], FAIL)

    def test_multiple_tombstones_and_sources_are_deterministic(self):
        envelope_value = envelope(
            claims=[
                claim("claim:2", [reference(SOURCE_B, sha256="d" * 64), reference()]),
                claim("claim:1", [reference(sha256=ERASED_SHA)]),
            ],
            tombstones=[
                tombstone("tomb:2", source=SOURCE_B, erased_sha256="e" * 64, retained_stub_sha256="f" * 64),
                tombstone("tomb:1"),
            ],
        )
        result = run_grounding_check(envelope_value)
        self.assertEqual([claim["id"] for claim in result["claims"]], ["claim:1", "claim:2"])
        self.assertEqual(
            [tombstone["id"] for tombstone in result["tombstones"]], ["tomb:1", "tomb:2"]
        )
        self.assertEqual(result["decision"], FAIL)

    def test_input_ordering_never_changes_result(self):
        ordered = envelope(
            claims=[claim("claim:1"), claim("claim:2", [reference(sha256=ERASED_SHA)])],
            tombstones=[tombstone("tomb:1"), tombstone("tomb:2", source=SOURCE_B, erased_sha256="e" * 64, retained_stub_sha256="f" * 64)],
            pins=[pin(), pin(SOURCE_B, sha256="d" * 64)],
        )
        shuffled = envelope(
            claims=[claim("claim:2", [reference(sha256=ERASED_SHA)]), claim("claim:1")],
            tombstones=[tombstone("tomb:2", source=SOURCE_B, erased_sha256="e" * 64, retained_stub_sha256="f" * 64), tombstone("tomb:1")],
            pins=[pin(SOURCE_B, sha256="d" * 64), pin()],
        )
        first = run_grounding_check(ordered)
        second = run_grounding_check(shuffled)
        self.assertEqual(first, second)
        self.assertEqual(encode_result(first), encode_result(second))


class EmptyInputBehaviour(unittest.TestCase):
    def test_no_claims_is_unknown(self):
        result = run_grounding_check(envelope(claims=[]))
        self.assertEqual(result["decision"], UNKNOWN)
        self.assertEqual(
            result["unknowns"],
            [{"claim": UNKNOWN, "reason": "CLAIMS_EMPTY", "status": UNKNOWN}],
        )

    def test_no_tombstones_is_unknown(self):
        result = run_grounding_check(envelope(tombstones=[]))
        self.assertEqual(result["decision"], UNKNOWN)
        self.assertEqual(
            result["unknowns"],
            [{"claim": UNKNOWN, "reason": "TOMBSTONES_EMPTY", "status": UNKNOWN}],
        )
        self.assertEqual(result["claims"][0]["status"], SUPPORTED)

    def test_both_empty_is_unknown_with_both_reasons(self):
        result = run_grounding_check(envelope(claims=[], tombstones=[]))
        self.assertEqual(result["decision"], UNKNOWN)
        self.assertEqual(
            [unknown["reason"] for unknown in result["unknowns"]],
            ["CLAIMS_EMPTY", "TOMBSTONES_EMPTY"],
        )

    def test_absent_reference_time_allowed_without_tombstones(self):
        result = run_grounding_check(envelope(tombstones=[], reference_time=None))
        self.assertEqual(result["decision"], UNKNOWN)
        self.assertIsNone(result["reference_time"])

    def test_absent_reference_time_refused_with_tombstones(self):
        with self.assertRaises(GroundingRefusal) as caught:
            run_grounding_check(envelope(reference_time=None))
        self.assertEqual(caught.exception.code, "REFERENCE_TIME_MISSING")
        self.assertEqual(caught.exception.path, "envelope.reference_time")


class FailClosedRefusals(unittest.TestCase):
    def assert_refusal(self, value, code, path=None):
        with self.assertRaises(GroundingRefusal) as caught:
            run_grounding_check(value)
        self.assertEqual(caught.exception.code, code)
        if path is not None:
            self.assertEqual(caught.exception.path, path)
        self.assertIn(code, str(caught.exception))

    def test_rejects_non_mapping_envelope(self):
        self.assert_refusal([], "ENVELOPE_SHAPE_INVALID", "envelope")
        self.assert_refusal("envelope", "ENVELOPE_SHAPE_INVALID", "envelope")

    def test_rejects_missing_envelope_field(self):
        value = envelope()
        del value["tombstones"]
        self.assert_refusal(value, "ENVELOPE_FIELDS_MISSING", "envelope")

    def test_rejects_unexpected_envelope_field(self):
        value = envelope()
        value["extra"] = True
        self.assert_refusal(value, "ENVELOPE_FIELDS_UNEXPECTED", "envelope")

    def test_rejects_schema_mismatch(self):
        self.assert_refusal(envelope(schema="OTHER/1"), "SCHEMA_MISMATCH", "envelope.schema")

    def test_rejects_invalid_project_and_base_sha(self):
        self.assert_refusal(envelope(project="bad project"), "PROJECT_INVALID", "envelope.project")
        self.assert_refusal(envelope(base_sha="A" * 40), "BASE_SHA_INVALID", "envelope.base_sha")
        self.assert_refusal(envelope(base_sha="z" * 40), "BASE_SHA_INVALID", "envelope.base_sha")

    def test_rejects_invalid_reference_time(self):
        self.assert_refusal(envelope(reference_time="yesterday"), "REFERENCE_TIME_INVALID")
        self.assert_refusal(envelope(reference_time="2026-12-20T00:00:00"), "REFERENCE_TIME_INVALID")
        self.assert_refusal(envelope(reference_time=17), "REFERENCE_TIME_INVALID")

    def test_rejects_stale_pin_base_sha(self):
        value = envelope(pins=[pin(base_sha=OTHER_BASE)])
        self.assert_refusal(value, "STALE_BASE_SHA_PIN", "pins[0].base_sha")

    def test_rejects_cross_project_pin(self):
        value = envelope(pins=[pin(project="OTHER")])
        self.assert_refusal(value, "PROJECT_SCOPE_MISMATCH", "pins[0].project")

    def test_rejects_duplicate_pin_source(self):
        value = envelope(pins=[pin(), pin()])
        self.assert_refusal(value, "DUPLICATE_SOURCE_PIN", "pins[1].source")

    def test_rejects_pin_shape_and_digest_formats(self):
        self.assert_refusal(envelope(pins="pins"), "PINS_SHAPE_INVALID", "pins")
        value = envelope(pins=[{"source": SOURCE_A}])
        self.assert_refusal(value, "PIN_FIELDS_MISSING", "pins[0]")
        value = envelope(pins=[pin(sha256="A" * 64)])
        self.assert_refusal(value, "PIN_SHA256_INVALID", "pins[0].sha256")
        value = envelope(pins=[pin(source=" padded ")])
        self.assert_refusal(value, "PIN_SOURCE_INVALID", "pins[0].source")

    def test_rejects_too_many_pins(self):
        pins = [pin(f"s{i}", sha256=hex(i + 10)[2:].rjust(64, "0")) for i in range(257)]
        self.assert_refusal(envelope(pins=pins, tombstones=[], claims=[]), "TOO_MANY_SOURCE_PINS", "pins")

    def test_rejects_tombstone_stale_base_sha(self):
        value = envelope(tombstones=[tombstone(base_sha=OTHER_BASE)])
        self.assert_refusal(value, "STALE_BASE_SHA_PIN", "tombstones[0].base_sha")

    def test_rejects_tombstone_unknown_source(self):
        value = envelope(tombstones=[tombstone(source="docs/absent.md")])
        self.assert_refusal(value, "TOMBSTONE_SOURCE_UNKNOWN", "tombstones[0].source")

    def test_rejects_tombstone_erasing_current_pin(self):
        value = envelope(tombstones=[tombstone(erased_sha256=CURRENT_SHA)])
        self.assert_refusal(value, "TOMBSTONE_ATTESTES_CURRENT_PIN", "tombstones[0].erased_sha256")

    def test_rejects_ineffective_erasure(self):
        value = envelope(tombstones=[tombstone(retained_stub_sha256=ERASED_SHA)])
        self.assert_refusal(value, "ERASURE_INEFFECTIVE", "tombstones[0].retained_stub_sha256")

    def test_rejects_future_erasure(self):
        value = envelope(tombstones=[tombstone(erased_at="2026-12-21T00:00:00Z")])
        self.assert_refusal(value, "FUTURE_ERASURE", "tombstones[0].erased_at")

    def test_future_erasure_reports_canonical_raw_index_path(self):
        value = envelope(
            tombstones=[
                tombstone("tomb:1"),
                tombstone(
                    "tomb:2",
                    source=SOURCE_B,
                    erased_sha256="e" * 64,
                    retained_stub_sha256="f" * 64,
                    erased_at="2026-12-20T00:00:01Z",
                ),
            ]
        )
        self.assert_refusal(value, "FUTURE_ERASURE", "tombstones[1].erased_at")

    def test_future_erasure_check_is_order_independent_per_id(self):
        first = tombstone("tomb:1", erased_at="2026-12-20T00:00:01Z")
        second = tombstone(
            "tomb:2",
            source=SOURCE_B,
            erased_sha256="e" * 64,
            retained_stub_sha256="f" * 64,
            erased_at="2026-12-20T00:00:02Z",
        )
        paths = []
        for tombstones in ([first, second], [second, first]):
            with self.assertRaises(GroundingRefusal) as caught:
                run_grounding_check(envelope(tombstones=tombstones))
            self.assertEqual(caught.exception.code, "FUTURE_ERASURE")
            paths.append(caught.exception.path)
        # Strongest id is always reported first, pointing at its raw input slot.
        self.assertEqual(paths, ["tombstones[0].erased_at", "tombstones[1].erased_at"])

    def test_accepts_erasure_exactly_at_reference_time(self):
        value = envelope(tombstones=[tombstone(erased_at=REFERENCE_TIME)])
        result = run_grounding_check(value)
        self.assertEqual(result["decision"], PASS)

    def test_rejects_invalid_tombstone_time(self):
        value = envelope(tombstones=[tombstone(erased_at="2026-12-19 00:00:00")])
        self.assert_refusal(value, "TOMBSTONE_TIME_INVALID", "tombstones[0].erased_at")

    def test_rejects_invalid_tombstone_authority(self):
        for authority in ("", "  ", "bad authority", "x" * 129, "con trol\x01char"):
            with self.subTest(authority=authority):
                value = envelope(tombstones=[tombstone(authority=authority)])
                self.assert_refusal(value, "TOMBSTONE_AUTHORITY_INVALID", "tombstones[0].authority")

    def test_rejects_tombstone_digest_and_shape_errors(self):
        self.assert_refusal(envelope(tombstones="tombs"), "TOMBSTONES_SHAPE_INVALID", "tombstones")
        value = envelope(tombstones=[tombstone(erased_sha256="b" * 63)])
        self.assert_refusal(value, "TOMBSTONE_ERASED_SHA256_INVALID", "tombstones[0].erased_sha256")
        value = envelope(tombstones=[tombstone(retained_stub_sha256="x" * 64)])
        self.assert_refusal(value, "TOMBSTONE_STUB_SHA256_INVALID", "tombstones[0].retained_stub_sha256")
        value = envelope(tombstones=[tombstone("bad id")])
        self.assert_refusal(value, "TOMBSTONE_ID_INVALID", "tombstones[0].id")
        value = envelope(tombstones=[{"id": "tomb:1"}])
        self.assert_refusal(value, "TOMBSTONE_FIELDS_MISSING", "tombstones[0]")

    def test_rejects_duplicate_tombstone_id(self):
        value = envelope(tombstones=[tombstone(), tombstone()])
        self.assert_refusal(value, "DUPLICATE_TOMBSTONE_ID", "tombstones[1].id")

    def test_rejects_duplicate_erasure_record(self):
        value = envelope(tombstones=[tombstone("tomb:1"), tombstone("tomb:2")])
        self.assert_refusal(value, "DUPLICATE_TOMBSTONE_ERASURE", "tombstones[1]")

    def test_rejects_conflicting_erasure_records(self):
        value = envelope(
            tombstones=[tombstone("tomb:1"), tombstone("tomb:2", authority="court:order-7")]
        )
        self.assert_refusal(value, "CONFLICTING_TOMBSTONE_RECORDS", "tombstones[1]")

    def test_allows_sequential_erasure_of_distinct_revisions(self):
        value = envelope(
            tombstones=[
                tombstone("tomb:1", erased_sha256=ERASED_SHA),
                tombstone("tomb:2", erased_sha256="e" * 64),
            ]
        )
        result = run_grounding_check(value)
        self.assertEqual(result["decision"], PASS)
        self.assertEqual(len(result["tombstones"]), 2)

    def test_rejects_claim_shape_errors(self):
        self.assert_refusal(envelope(claims="claims"), "CLAIMS_SHAPE_INVALID", "claims")
        value = envelope(claims=[{"id": "claim:1"}])
        self.assert_refusal(value, "CLAIM_FIELDS_MISSING", "claims[0]")
        value = envelope(claims=[{"id": "claim:1", "references": [], "text": "extra"}])
        self.assert_refusal(value, "CLAIM_FIELDS_UNEXPECTED", "claims[0]")
        value = envelope(claims=[claim("claim:1", "references")])
        self.assert_refusal(value, "REFERENCES_SHAPE_INVALID", "claims[0].references")

    def test_rejects_duplicate_claim_id(self):
        value = envelope(claims=[claim("claim:1"), claim("claim:1", [])])
        self.assert_refusal(value, "DUPLICATE_CLAIM_ID", "claims[1].id")

    def test_rejects_invalid_claim_id(self):
        value = envelope(claims=[claim("-bad")])
        self.assert_refusal(value, "CLAIM_ID_INVALID", "claims[0].id")

    def test_rejects_reference_shape_and_digest_errors(self):
        value = envelope(claims=[claim("claim:1", [{"source": SOURCE_A}])])
        self.assert_refusal(value, "REFERENCE_FIELDS_MISSING", "claims[0].references[0]")
        value = envelope(claims=[claim("claim:1", [reference(sha256="A" * 64)])])
        self.assert_refusal(value, "REFERENCE_SHA256_INVALID", "claims[0].references[0].sha256")
        value = envelope(claims=[claim("claim:1", [reference(source="")])])
        self.assert_refusal(value, "REFERENCE_SOURCE_INVALID", "claims[0].references[0].source")

    def test_rejects_duplicate_reference_within_claim(self):
        value = envelope(claims=[claim("claim:1", [reference(), reference()])])
        self.assert_refusal(value, "DUPLICATE_GROUNDING_REFERENCE", "claims[0].references[1]")

    def test_rejects_reference_to_unknown_source(self):
        value = envelope(claims=[claim("claim:1", [reference("docs/absent.md")])])
        self.assert_refusal(value, "GROUNDING_SOURCE_UNKNOWN", "claims[0].references[0].source")

    def test_rejects_stale_grounding_digest(self):
        value = envelope(claims=[claim("claim:1", [reference(sha256="f" * 64)])])
        self.assert_refusal(value, "STALE_GROUNDING_SHA256", "claims[0].references[0].sha256")

    def test_rejects_over_capacity_sets(self):
        claims = [claim(f"claim:{index}", []) for index in range(MAX_CLAIMS + 1)]
        self.assert_refusal(envelope(claims=claims), "TOO_MANY_CLAIMS", "claims")
        tombstones = [
            tombstone(
                f"tomb:{index}",
                erased_sha256=hex(index + 1)[2:].rjust(64, "0"),
            )
            for index in range(MAX_TOMBSTONES + 1)
        ]
        self.assert_refusal(
            envelope(tombstones=tombstones), "TOO_MANY_TOMBSTONES", "tombstones"
        )

    def test_rejects_too_many_references_on_one_claim(self):
        references = [
            reference(SOURCE_B, sha256=hex(index + 10)[2:].rjust(64, "0"))
            for index in range(17)
        ]
        value = envelope(claims=[claim("claim:1", references)])
        self.assert_refusal(value, "TOO_MANY_CLAIM_REFERENCES", "claims[0].references")

    def test_no_partial_result_escapes_a_refusal(self):
        # A late stale pin fails the whole envelope even though the first pin is valid.
        value = envelope(
            pins=[pin(), pin(SOURCE_B, base_sha=OTHER_BASE, sha256="d" * 64)],
        )
        self.assert_refusal(value, "STALE_BASE_SHA_PIN", "pins[1].base_sha")


class DeterminismAndPurity(unittest.TestCase):
    def test_inputs_are_never_mutated(self):
        value = envelope(
            claims=[claim("claim:2"), claim("claim:1", [reference(sha256=ERASED_SHA)])],
            pins=[pin(SOURCE_B, sha256="d" * 64), pin()],
        )
        frozen = copy.deepcopy(value)
        run_grounding_check(value)
        self.assertEqual(value, frozen)

    def test_same_input_twice_gives_identical_digest(self):
        value = envelope()
        first = run_grounding_check(value)
        second = run_grounding_check(copy.deepcopy(value))
        self.assertEqual(first["result_sha256"], second["result_sha256"])
        self.assertEqual(first, second)

    def test_result_is_strictly_json_serializable(self):
        result = run_grounding_check(envelope())
        encoded = encode_result(result)
        self.assertEqual(encoded, canonical_json(result))
        decoded = json.loads(encoded, parse_constant=lambda name: (_ for _ in ()).throw(ValueError(name)))
        self.assertEqual(result_digest(decoded), result["result_sha256"])
        self.assertNotIn("NaN", encoded)

    def test_tampering_breaks_the_result_digest(self):
        result = run_grounding_check(envelope())
        tampered = copy.deepcopy(result)
        tampered["decision"] = PASS if result["decision"] != PASS else FAIL
        self.assertNotEqual(result_digest(tampered), result["result_sha256"])

    def test_result_digest_requires_a_mapping(self):
        with self.assertRaises(GroundingRefusal) as caught:
            result_digest([])
        self.assertEqual(caught.exception.code, "RESULT_SHAPE_INVALID")

    def test_canonical_json_is_sorted_compact_and_utf8(self):
        self.assertEqual(canonical_json({"b": 1, "a": [1.5]}), '{"a":[1.5],"b":1}')
        self.assertEqual(canonical_json({"ké": "y"}), '{"ké":"y"}')
        with self.assertRaises(ValueError):
            canonical_json({"x": float("nan")})

    def test_provenance_digest_matches_hashlib_on_known_vector(self):
        body = {"b": 2, "a": 1}
        expected = hashlib.sha256(b'{"a":1,"b":2}').hexdigest()
        self.assertEqual(provenance_digest(body), expected)

    def test_no_network_or_socket_use(self):
        def refuse(*args, **kwargs):
            raise AssertionError("network access attempted")

        with mock.patch.object(socket, "socket", refuse), mock.patch.object(
            socket, "create_connection", refuse
        ):
            result = run_grounding_check(envelope())
        self.assertEqual(result["decision"], PASS)

    def test_module_imports_are_stdlib_only(self):
        source = (pathlib.Path(__file__).resolve().parent / "v28_w2_grounding_check.py").read_text(encoding="utf-8")
        for line in source.splitlines():
            stripped = line.strip()
            if stripped.startswith("import ") or stripped.startswith("from "):
                root = stripped.replace("from ", "import ", 1).split()[1].split(".")[0]
                self.assertIn(root, {"__future__", "hashlib", "json", "re", "datetime"})

    def test_module_calls_no_file_process_or_clock_apis(self):
        source = (pathlib.Path(__file__).resolve().parent / "v28_w2_grounding_check.py").read_text(encoding="utf-8")
        for forbidden in ("open(", "import os", "import io", "subprocess", "import socket", "urllib", "import random", "import time", "pathlib"):
            self.assertNotIn(forbidden, source)


class IntegrationSurface(unittest.TestCase):
    def test_aliases_share_the_strict_check(self):
        self.assertIs(grounding_check, run_grounding_check)
        self.assertIs(check_grounding, run_grounding_check)

    def test_refusal_exposes_code_and_path(self):
        with self.assertRaises(GroundingRefusal) as caught:
            run_grounding_check(envelope(schema="OTHER/1"))
        self.assertEqual(caught.exception.code, "SCHEMA_MISMATCH")
        self.assertEqual(caught.exception.path, "envelope.schema")
        self.assertIsInstance(caught.exception, ValueError)

    def test_timestamp_normalization_to_utc_z(self):
        value = envelope(
            reference_time="2026-12-20T01:00:00+01:00",
            tombstones=[tombstone(erased_at="2026-12-18T19:00:00-05:00")],
        )
        result = run_grounding_check(value)
        self.assertEqual(result["reference_time"], "2026-12-20T00:00:00Z")
        self.assertEqual(result["tombstones"][0]["erased_at"], "2026-12-19T00:00:00Z")
        self.assertEqual(result["decision"], PASS)

    def test_envelope_reference_time_naive_datetime_is_refused(self):
        import datetime as _datetime

        value = envelope(reference_time=_datetime.datetime(2026, 12, 20))
        with self.assertRaises(GroundingRefusal) as caught:
            run_grounding_check(value)
        self.assertEqual(caught.exception.code, "REFERENCE_TIME_INVALID")

    def test_zoneinfo_offset_datetime_accepted(self):
        import datetime as _datetime

        value = envelope(
            reference_time=_datetime.datetime(
                2026, 12, 20, tzinfo=_datetime.timezone.utc
            ),
            tombstones=[
                tombstone(
                    erased_at=_datetime.datetime(
                        2026, 12, 19, tzinfo=_datetime.timezone.utc
                    )
                )
            ],
        )
        result = run_grounding_check(value)
        self.assertEqual(result["reference_time"], "2026-12-20T00:00:00Z")


class RepositoryIntegration(unittest.TestCase):
    """Composition against the real sibling modules shipped in this repo.

    ``source_freshness`` and ``preflight1.argument_lineage`` are read-only
    integration targets: these tests call their public APIs with the exact
    digests, identities and normalized reference times this check produces,
    proving the wiring surface without mutating or importing anything else.
    """

    def wire_envelope(self, sha256=CURRENT_SHA, **overrides):
        value = envelope(
            claims=[claim("claim:1", [reference(WIRE_SOURCE, sha256=sha256)])],
            tombstones=[tombstone(source=WIRE_SOURCE)],
            pins=[pin(WIRE_SOURCE)],
            **overrides,
        )
        return value

    def test_passing_grounding_composes_with_argument_lineage(self):
        grounding = run_grounding_check(self.wire_envelope())
        self.assertEqual(grounding["decision"], PASS)
        lineage = argument_lineage.evaluate(
            {"authorization": LINEAGE_AUTH, "nodes": [
                {"id": "prem:1", "kind": "PREMISE", "fact": "OBSERVED",
                 "claim": "claim:1", "source": WIRE_SOURCE,
                 "revision": REVISION_CURRENT, "digest": CURRENT_SHA},
                {"id": "concl:1", "kind": "CONCLUSION", "fact": "INFERRED",
                 "supports": ["prem:1"]},
            ]},
            {"sources": [{"source": WIRE_SOURCE, "rights": "ACTIVE",
                          "current_revision": REVISION_CURRENT,
                          "revisions": {REVISION_OLD: ERASED_SHA,
                                        REVISION_CURRENT: CURRENT_SHA}}]},
        )
        premises = [node for node in lineage["nodes"] if node["kind"] == "PREMISE"]
        self.assertEqual([node["status"] for node in premises], [argument_lineage.SUPPORTED])
        self.assertEqual(lineage["supported_conclusions"], ["concl:1"])
        # The identical digest bytes are SUPPORTED in both consumers.
        self.assertEqual(
            premises[0]["digest"],
            grounding["claims"][0]["references"][0]["sha256"],
        )
        self.assertEqual(grounding["claims"][0]["status"], SUPPORTED)

    def test_erased_revision_is_erased_here_and_non_supported_in_lineage(self):
        grounding = run_grounding_check(self.wire_envelope(sha256=ERASED_SHA))
        self.assertEqual(grounding["decision"], FAIL)
        self.assertEqual(
            grounding["violations"][0]["reason"], GROUNDED_ON_ERASED_CONTENT
        )
        lineage = argument_lineage.evaluate(
            {"authorization": LINEAGE_AUTH, "nodes": [
                {"id": "prem:1", "kind": "PREMISE", "fact": "OBSERVED",
                 "claim": "claim:1", "source": WIRE_SOURCE,
                 "revision": REVISION_OLD, "digest": ERASED_SHA},
                {"id": "concl:1", "kind": "CONCLUSION", "fact": "INFERRED",
                 "supports": ["prem:1"]},
            ]},
            {"sources": [{"source": WIRE_SOURCE, "rights": "ACTIVE",
                          "current_revision": REVISION_CURRENT,
                          "revisions": {REVISION_OLD: ERASED_SHA,
                                        REVISION_CURRENT: CURRENT_SHA}}]},
        )
        premises = [node for node in lineage["nodes"] if node["kind"] == "PREMISE"]
        self.assertEqual(premises[0]["status"], argument_lineage.STALE)
        self.assertEqual(lineage["non_supported_conclusions"], ["concl:1"])
        # Both consumers independently refuse to treat the erased digest as current.
        self.assertEqual(premises[0]["digest"], grounding["violations"][0]["sha256"])

    def test_normalized_reference_time_flows_into_source_freshness(self):
        grounding = run_grounding_check(self.wire_envelope())
        judgment = source_freshness.judge_source_freshness(
            [source_freshness.SourceRef(
                identity=WIRE_SOURCE,
                version=REVISION_CURRENT,
                valid_at="2026-12-21T00:00:00Z",
                observed_at=ERASED_AT,
            )],
            current_versions={WIRE_SOURCE: REVISION_CURRENT},
            current_acl={WIRE_SOURCE: True},
            # Consumes the canonical UTC "Z" string emitted by this check.
            reference_time=grounding["reference_time"],
        )
        self.assertEqual(judgment.reference_time, "2026-12-20T00:00:00Z")
        self.assertEqual([ref.identity for ref in judgment.references], [WIRE_SOURCE])
        self.assertEqual(judgment.rejections, ())

    def test_stale_digest_is_refused_consistently_across_modules(self):
        value = envelope(
            claims=[claim("claim:1", [reference(WIRE_SOURCE, sha256="9" * 64)])],
            tombstones=[],
            pins=[pin(WIRE_SOURCE)],
        )
        with self.assertRaises(GroundingRefusal) as caught:
            run_grounding_check(value)
        self.assertEqual(caught.exception.code, "STALE_GROUNDING_SHA256")
        judgment = source_freshness.judge_source_freshness(
            [source_freshness.SourceRef(
                identity=WIRE_SOURCE,
                version=REVISION_OLD,
                valid_at="2026-12-21T00:00:00Z",
                observed_at=ERASED_AT,
            )],
            current_versions={WIRE_SOURCE: REVISION_CURRENT},
            current_acl={WIRE_SOURCE: True},
            reference_time=REFERENCE_TIME,
        )
        self.assertEqual(judgment.rejected_count, 1)
        self.assertEqual(judgment.rejections[0].status, source_freshness.STALE)

    def test_sibling_refusals_share_the_value_error_boundary(self):
        # A consumer can route every module's fail-closed admission through
        # one ``except ValueError`` handler.
        with self.assertRaises(ValueError):
            run_grounding_check(envelope(schema="OTHER/1"))
        with self.assertRaises(ValueError):
            argument_lineage.evaluate(
                {"authorization": LINEAGE_AUTH, "nodes": []},
                {"sources": []},
            )
        over_capacity = [
            source_freshness.SourceRef(
                identity=f"m02.wire.src-{index}",
                version=REVISION_CURRENT,
                valid_at=None,
                observed_at=None,
            )
            for index in range(source_freshness.MAX_SOURCE_REFS + 1)
        ]
        with self.assertRaises(ValueError):
            source_freshness.judge_source_freshness(
                over_capacity,
                current_versions={},
                current_acl={},
                reference_time=REFERENCE_TIME,
            )


if __name__ == "__main__":
    unittest.main()
