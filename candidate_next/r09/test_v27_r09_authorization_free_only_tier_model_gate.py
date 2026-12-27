"""V27 R09 authorization free-only tier/model/cap gate tests (PRODUCT:F15).

Nominal, boundary and adversarial coverage for
``candidate_next/r09/v27_r09_authorization_free_only_tier_model_gate.py``.
Deterministic, local, standard library only: no network, no subprocess, no
write outside ``tempfile``, no secret, no production mutation, zero skipped
tests.  Run from the repository root exactly as the Controller does:

    python3 -m unittest discover -s candidate_next/r09 \\
        -p test_v27_r09_authorization_free_only_tier_model_gate.py

Acceptance covered directly:

* verification rejects any mission whose tier or model violates
  authorization.json free_only, approved_models, or cap;
* verification accepts a free_routine dossier using an approved free model
  within cap 0.01;
* balanced_pro or unapproved-model mission under free_only authorization
  fails closed with explicit reason;
* missing or malformed authorization.json fails closed before dossier
  acceptance.
"""
from __future__ import annotations

import copy
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_r09_authorization_free_only_tier_model_gate as gate  # noqa: E402

# The control document schema reproduced from the controller's own
# authorization.json (approved_models / cap / free_only / paths /
# preferred_model), with free_only switched to true for the strict cases.
FREE_AUTH = {
    "approved_models": ["glm-5.3", "mimo-v2.6-flash"],
    "cap": 0.9,
    "free_only": True,
    "paths": ["candidate_next/r09/v27_r09_authorization_free_only_tier_model_gate.py"],
    "preferred_model": "glm-5.3",
}
OPEN_AUTH = {
    "approved_models": ["glm-5.3", "mimo-v2.6-flash", "mimo-v2.6-pro"],
    "cap": 0.9,
    "free_only": False,
    "paths": ["candidate_next/r09/v27_r09_authorization_free_only_tier_model_gate.py"],
    "preferred_model": "glm-5.3",
}
FREE_ROUTINE = {"tier": "free_routine", "model": "mimo-v2.6-flash", "cap": 0.01}
BALANCED = {"tier": "balanced_pro", "model": "mimo-v2.6-flash", "cap": 0.01}


def free_auth(**over):
    auth = dict(FREE_AUTH)
    auth.update(over)
    return auth


def mission(**over):
    fields = dict(FREE_ROUTINE)
    fields.update(over)
    return fields


def codes(verdict):
    return verdict.codes


class AuthorizationParsingTests(unittest.TestCase):
    """Authorization document acceptance boundaries (fail closed)."""

    def test_full_control_document_parses(self):
        parsed = gate.parse_authorization(json.dumps(FREE_AUTH))
        self.assertIs(parsed.free_only, True)
        self.assertEqual(parsed.approved_models, ("glm-5.3", "mimo-v2.6-flash"))
        self.assertEqual(parsed.cap, 0.9)
        self.assertEqual(parsed.paths, tuple(FREE_AUTH["paths"]))
        self.assertEqual(parsed.preferred_model, "glm-5.3")

    def test_required_only_document_parses(self):
        parsed = gate.parse_authorization(
            json.dumps({"approved_models": ["glm-5.3"], "cap": 0, "free_only": False})
        )
        self.assertIs(parsed.free_only, False)
        self.assertIsNone(parsed.paths)
        self.assertIsNone(parsed.preferred_model)

    def test_mapping_input_is_accepted(self):
        self.assertIs(gate.parse_authorization(FREE_AUTH).free_only, True)

    def test_bytes_input_is_accepted(self):
        self.assertEqual(gate.parse_authorization(json.dumps(FREE_AUTH).encode()).cap, 0.9)

    def test_missing_file_fails_closed_as_missing(self):
        with self.assertRaises(gate.AuthorizationError) as ctx:
            gate.load_authorization("/nonexistent/authorization.json")
        self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MISSING)

    def test_unreadable_file_fails_closed_as_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocker = pathlib.Path(tmp) / "denied"
            blocker.write_text("x", encoding="utf-8")
            blocker.chmod(0o000)
            try:
                with self.assertRaises(gate.AuthorizationError) as ctx:
                    gate.load_authorization(str(blocker))
                self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MISSING)
            finally:
                blocker.chmod(0o600)

    def test_malformed_json_fails_closed(self):
        for raw in ("{not json", "", "[]", '"string"', "null", "42"):
            with self.subTest(raw=raw):
                with self.assertRaises(gate.AuthorizationError) as ctx:
                    gate.parse_authorization(raw)
                self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MALFORMED)

    def test_wrong_root_type_fails_closed(self):
        for raw in ("[]", '"doc"', "3", "null", "[1, 2]"):
            with self.subTest(raw=raw):
                with self.assertRaises(gate.AuthorizationError) as ctx:
                    gate.parse_authorization(raw)
                self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MALFORMED)

    def test_missing_required_fields_fail_closed(self):
        for field in ("free_only", "approved_models", "cap"):
            document = dict(FREE_AUTH)
            del document[field]
            with self.subTest(field=field):
                with self.assertRaises(gate.AuthorizationError) as ctx:
                    gate.parse_authorization(document)
                self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MALFORMED)
                self.assertIn(field, ctx.exception.message)

    def test_unknown_field_fails_closed(self):
        document = dict(FREE_AUTH, backdoor=True)
        with self.assertRaises(gate.AuthorizationError) as ctx:
            gate.parse_authorization(document)
        self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MALFORMED)
        self.assertIn("backdoor", ctx.exception.message)

    def test_free_only_must_be_boolean(self):
        for value in ("true", 1, 0, None, [], {}):
            with self.subTest(value=value):
                with self.assertRaises(gate.AuthorizationError) as ctx:
                    gate.parse_authorization(free_auth(free_only=value))
                self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MALFORMED)

    def test_approved_models_must_be_non_empty_strings(self):
        for value in (["ok", ""], ["ok", 7], "glm-5.3", None, {"a": 1}):
            with self.subTest(value=value):
                with self.assertRaises(gate.AuthorizationError) as ctx:
                    gate.parse_authorization(free_auth(approved_models=value))
                self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MALFORMED)

    def test_empty_approved_models_parses_but_approves_nothing(self):
        """Structurally valid control document: every mission fails closed."""
        auth = gate.parse_authorization(free_auth(approved_models=[]))
        self.assertEqual(auth.approved_models, ())
        verdict = gate.verify_mission(FREE_ROUTINE, auth)
        self.assertFalse(verdict.accepted)
        self.assertEqual(codes(verdict), (gate.MODEL_NOT_APPROVED,))

    def test_cap_must_be_finite_non_negative_number(self):
        for value in (-1, -0.5, "0.9", None, True, False, [0.9]):
            with self.subTest(value=value):
                with self.assertRaises(gate.AuthorizationError) as ctx:
                    gate.parse_authorization(free_auth(cap=value))
                self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MALFORMED)

    def test_cap_nan_and_infinity_fail_closed(self):
        for raw in ('{"approved_models":["a"],"cap":NaN,"free_only":true}',
                    '{"approved_models":["a"],"cap":Infinity,"free_only":true}'):
            with self.subTest(raw=raw):
                with self.assertRaises(gate.AuthorizationError) as ctx:
                    gate.parse_authorization(raw)
                self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MALFORMED)

    def test_duplicate_keys_fail_closed(self):
        raw = (
            '{"approved_models":["glm-5.3"],"cap":0.9,"free_only":true,'
            '"free_only":false}'
        )
        with self.assertRaises(gate.AuthorizationError) as ctx:
            gate.parse_authorization(raw)
        self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MALFORMED)

    def test_optional_fields_must_be_well_formed(self):
        cases = (
            ("paths", "not-a-list"),
            ("paths", ["ok", 7]),
            ("paths", [""]),
            ("preferred_model", ""),
            ("preferred_model", 5),
        )
        for field, value in cases:
            with self.subTest(field=field, value=value):
                with self.assertRaises(gate.AuthorizationError) as ctx:
                    gate.parse_authorization(free_auth(**{field: value}))
                self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MALFORMED)

    def test_non_utf8_bytes_fail_closed(self):
        with self.assertRaises(gate.AuthorizationError) as ctx:
            gate.parse_authorization(b'{"free_only": \xff\xfe}')
        self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MALFORMED)

    def test_oversized_document_fails_closed(self):
        oversized = "x" * (gate.MAX_AUTHORIZATION_BYTES + 1)
        with self.assertRaises(gate.AuthorizationError) as ctx:
            gate.parse_authorization(oversized)
        self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MALFORMED)

    def test_unsupported_root_kind_fails_closed(self):
        for raw in (None, 3.5, ["a"], object()):
            with self.subTest(raw=raw):
                with self.assertRaises(gate.AuthorizationError) as ctx:
                    gate.parse_authorization(raw)
                self.assertEqual(ctx.exception.code, gate.AUTHORIZATION_MALFORMED)


class NominalAcceptanceTests(unittest.TestCase):
    """The two nominal acceptance criteria of the SFD."""

    def test_rejects_tier_model_and_cap_violations(self):
        auth = gate.parse_authorization(free_auth())
        tier = gate.verify_mission(mission(tier="balanced_pro"), auth)
        model = gate.verify_mission(mission(model="kimi-k3.1-pro"), auth)
        cap = gate.verify_mission(mission(cap=1.5), auth)
        for verdict, expected in (
            (tier, gate.TIER_FREE_ONLY_VIOLATION),
            (model, gate.MODEL_NOT_APPROVED),
            (cap, gate.CAP_EXCEEDED),
        ):
            with self.subTest(expected=expected):
                self.assertFalse(verdict.accepted)
                self.assertIn(expected, codes(verdict))
                self.assertTrue(verdict.reasons[0].startswith(expected + ":"))

    def test_free_only_blocked_regardless_of_other_fields(self):
        auth = gate.parse_authorization(free_auth())
        verdict = gate.verify_mission(
            {"tier": "balanced_pro", "model": "glm-5.3", "cap": 0}, auth
        )
        self.assertFalse(verdict.accepted)
        self.assertIn(gate.TIER_FREE_ONLY_VIOLATION, codes(verdict))
        self.assertNotIn(gate.MODEL_NOT_APPROVED, codes(verdict))
        self.assertNotIn(gate.CAP_EXCEEDED, codes(verdict))

    def test_accepts_free_routine_approved_model_within_cap_001(self):
        auth = gate.parse_authorization(free_auth())
        verdict = gate.verify_mission(
            {"tier": "free_routine", "model": "mimo-v2.6-flash", "cap": 0.01}, auth
        )
        self.assertTrue(verdict.accepted)
        self.assertEqual(verdict.reasons, ())
        self.assertEqual(verdict.tier, "free_routine")
        self.assertEqual(verdict.model, "mimo-v2.6-flash")
        self.assertEqual(verdict.cap, 0.01)

    def test_accepts_free_routine_under_open_authorization(self):
        verdict = gate.verify_mission(
            {"tier": "free_routine", "model": "glm-5.3", "cap": 0.01},
            gate.parse_authorization(OPEN_AUTH),
        )
        self.assertTrue(verdict.accepted)

    def test_first_control_document_authorization_fixture(self):
        """Reproduce the controller's own authorization verbatim."""
        controller_doc = {
            "approved_models": [
                "glm-5.3", "glm-5.3-flash", "mimo-v2.6-pro",
                "mimo-v2.6-flash", "kimi-k3.1-pro",
            ],
            "cap": 0.9,
            "free_only": False,
            "paths": [
                "candidate_next/r09/v27_r09_authorization_free_only_tier_model_gate.py",
                "candidate_next/r09/test_v27_r09_authorization_free_only_tier_model_gate.py",
            ],
            "preferred_model": "glm-5.3",
        }
        auth = gate.parse_authorization(json.dumps(controller_doc))
        verdict = gate.verify_mission(
            {"tier": "free_routine", "model": "glm-5.3", "cap": 0.01}, auth
        )
        self.assertTrue(verdict.accepted)


class NegativeAcceptanceTests(unittest.TestCase):
    """The two negative acceptance criteria of the SFD."""

    def test_balanced_pro_under_free_only_fails_closed_with_reason(self):
        verdict = gate.verify_mission(BALANCED, gate.parse_authorization(free_auth()))
        self.assertFalse(verdict.accepted)
        self.assertIn(gate.TIER_FREE_ONLY_VIOLATION, codes(verdict))
        reason = " ".join(verdict.reasons)
        self.assertIn("balanced_pro", reason)
        self.assertIn("free_only", reason)
        self.assertIn("free_routine", reason)

    def test_unapproved_model_under_free_only_fails_closed_with_reason(self):
        verdict = gate.verify_mission(
            mission(model="not-an-approved-model"),
            gate.parse_authorization(free_auth()),
        )
        self.assertFalse(verdict.accepted)
        self.assertIn(gate.MODEL_NOT_APPROVED, codes(verdict))
        self.assertIn("not-an-approved-model", " ".join(verdict.reasons))
        self.assertIn("approved_models", " ".join(verdict.reasons))

    def test_unapproved_model_fails_closed_even_when_tier_and_cap_ok(self):
        verdict = gate.verify_mission(
            mission(model="unlisted-model"), gate.parse_authorization(free_auth())
        )
        self.assertFalse(verdict.accepted)
        self.assertEqual(codes(verdict), (gate.MODEL_NOT_APPROVED,))

    def test_cap_exceeded_fails_closed_with_reason(self):
        verdict = gate.verify_mission(
            mission(cap=9.9), gate.parse_authorization(free_auth())
        )
        self.assertFalse(verdict.accepted)
        self.assertIn(gate.CAP_EXCEEDED, codes(verdict))
        self.assertIn("9.9", " ".join(verdict.reasons))
        self.assertIn("0.9", " ".join(verdict.reasons))

    def test_missing_authorization_fails_closed_before_dossier_acceptance(self):
        with tempfile.TemporaryDirectory() as tmp:
            dossier = pathlib.Path(tmp) / "dossier.json"
            dossier.write_text(json.dumps(FREE_ROUTINE), encoding="utf-8")
            verdict = gate.verify_paths(
                str(dossier), str(pathlib.Path(tmp) / "authorization.json")
            )
            self.assertFalse(verdict.accepted)
            self.assertEqual(codes(verdict), (gate.AUTHORIZATION_MISSING,))

    def test_missing_authorization_with_missing_dossier_reports_authorization_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            verdict = gate.verify_paths(
                str(pathlib.Path(tmp) / "dossier.json"),
                str(pathlib.Path(tmp) / "authorization.json"),
            )
            self.assertFalse(verdict.accepted)
            self.assertEqual(codes(verdict), (gate.AUTHORIZATION_MISSING,))

    def test_malformed_authorization_fails_closed_before_dossier_acceptance(self):
        for payload in ("{broken", "[]", '{"free_only": "yes"}', ""):
            with tempfile.TemporaryDirectory() as tmp:
                auth = pathlib.Path(tmp) / "authorization.json"
                auth.write_text(payload, encoding="utf-8")
                dossier = pathlib.Path(tmp) / "dossier.json"
                dossier.write_text(json.dumps(FREE_ROUTINE), encoding="utf-8")
                with self.subTest(payload=payload):
                    verdict = gate.verify_paths(str(dossier), str(auth))
                    self.assertFalse(verdict.accepted)
                    self.assertEqual(
                        codes(verdict), (gate.AUTHORIZATION_MALFORMED,)
                    )

    def test_authorization_directory_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            verdict = gate.verify_paths("unused", tmp)
            self.assertFalse(verdict.accepted)
            self.assertEqual(codes(verdict), (gate.AUTHORIZATION_MISSING,))


class TierRegistryTests(unittest.TestCase):
    """Closed tier registry: unknown tiers always fail closed."""

    def test_unknown_tier_fails_closed_even_without_free_only(self):
        verdict = gate.verify_mission(
            mission(tier="platinum_unlimited"), gate.parse_authorization(OPEN_AUTH)
        )
        self.assertFalse(verdict.accepted)
        self.assertIn(gate.TIER_UNKNOWN, codes(verdict))

    def test_unknown_tier_fails_closed_under_free_only(self):
        verdict = gate.verify_mission(
            mission(tier="gold_pro"), gate.parse_authorization(free_auth())
        )
        self.assertFalse(verdict.accepted)
        self.assertIn(gate.TIER_UNKNOWN, codes(verdict))

    def test_free_tier_namespaced_registry(self):
        self.assertIn("free_routine", gate.FREE_TIERS)
        self.assertIn("balanced_pro", gate.PAID_TIERS)
        self.assertEqual(
            gate.KNOWN_TIERS, frozenset(gate.FREE_TIERS) | frozenset(gate.PAID_TIERS)
        )
        self.assertTrue(
            all(tier not in gate.FREE_TIERS for tier in gate.PAID_TIERS)
        )


class DossierSchemaTests(unittest.TestCase):
    """Dossier-side boundary and adversarial inputs (fail closed)."""

    def test_missing_gated_field_fails_closed(self):
        for field in ("tier", "model", "cap"):
            payload = mission()
            del payload[field]
            with self.subTest(field=field):
                verdict = gate.verify_mission(
                    payload, gate.parse_authorization(free_auth())
                )
                self.assertFalse(verdict.accepted)
                self.assertEqual(codes(verdict), (gate.DOSSIER_MALFORMED,))
                self.assertIn(field, verdict.reasons[0])

    def test_wrong_types_fail_closed(self):
        cases = (
            ("tier", 7),
            ("tier", None),
            ("tier", ""),
            ("tier", " free_routine"),
            ("tier", ["free_routine"]),
            ("model", None),
            ("model", ""),
            ("model", " spaced"),
            ("model", 5),
            ("cap", "0.01"),
            ("cap", None),
            ("cap", True),
            ("cap", -0.01),
            ("cap", [0.01]),
        )
        for field, value in cases:
            with self.subTest(field=field, value=value):
                verdict = gate.verify_mission(
                    mission(**{field: value}), gate.parse_authorization(free_auth())
                )
                self.assertFalse(verdict.accepted)
                self.assertEqual(codes(verdict), (gate.DOSSIER_MALFORMED,))

    def test_unknown_dossier_metadata_is_tolerated(self):
        verdict = gate.verify_mission(
            mission(objective="doc review", refs=["PRODUCT:F15"], extra={"deep": 1}),
            gate.parse_authorization(free_auth()),
        )
        self.assertTrue(verdict.accepted)

    def test_malformed_dossier_text_fails_closed(self):
        for raw in ("{oops", "", "[]", "null", '"text"'):
            with self.subTest(raw=raw):
                verdict = gate.verify_mission(raw, gate.parse_authorization(free_auth()))
                self.assertFalse(verdict.accepted)
                self.assertEqual(codes(verdict), (gate.DOSSIER_MALFORMED,))

    def test_duplicate_dossier_keys_fail_closed(self):
        raw = (
            '{"tier":"free_routine","model":"mimo-v2.6-flash",'
            '"cap":0.01,"cap":9}'
        )
        verdict = gate.verify_mission(raw, gate.parse_authorization(free_auth()))
        self.assertFalse(verdict.accepted)
        self.assertEqual(codes(verdict), (gate.DOSSIER_MALFORMED,))

    def test_nan_cap_fails_closed(self):
        verdict = gate.verify_mission(
            '{"tier":"free_routine","model":"mimo-v2.6-flash","cap":NaN}',
            gate.parse_authorization(free_auth()),
        )
        self.assertFalse(verdict.accepted)
        self.assertEqual(codes(verdict), (gate.DOSSIER_MALFORMED,))

    def test_oversized_dossier_fails_closed(self):
        raw = "x" * (gate.MAX_DOSSIER_BYTES + 1)
        verdict = gate.verify_mission(raw, gate.parse_authorization(free_auth()))
        self.assertFalse(verdict.accepted)
        self.assertEqual(codes(verdict), (gate.DOSSIER_MALFORMED,))

    def test_non_object_dossier_fails_closed(self):
        verdict = gate.verify_mission(
            ["free_routine", "mimo-v2.6-flash"], gate.parse_authorization(free_auth())
        )
        self.assertFalse(verdict.accepted)
        self.assertEqual(codes(verdict), (gate.DOSSIER_MALFORMED,))


class AuthorizationOrderingTests(unittest.TestCase):
    """Malformed authorization always precedes dossier evaluation."""

    def test_raw_malformed_authorization_is_converted_to_verdict(self):
        verdict = gate.verify_mission(FREE_ROUTINE, "{broken")
        self.assertFalse(verdict.accepted)
        self.assertEqual(codes(verdict), (gate.AUTHORIZATION_MALFORMED,))

    def test_raw_non_object_authorization_is_converted_to_verdict(self):
        for raw in ("[]", "null", 42, None):
            with self.subTest(raw=raw):
                verdict = gate.verify_mission(FREE_ROUTINE, raw)
                self.assertFalse(verdict.accepted)
                self.assertEqual(codes(verdict), (gate.AUTHORIZATION_MALFORMED,))

    def test_malformed_authorization_outranks_malformed_dossier(self):
        verdict = gate.verify_mission("not a dossier", "{broken")
        self.assertFalse(verdict.accepted)
        self.assertEqual(codes(verdict), (gate.AUTHORIZATION_MALFORMED,))

    def test_parsed_authorization_instance_is_used_directly(self):
        auth = gate.parse_authorization(free_auth())
        verdict = gate.verify_mission(FREE_ROUTINE, auth)
        self.assertTrue(verdict.accepted)


class CapBoundaryTests(unittest.TestCase):
    """cap comparison boundaries: equality admitted, epsilon over refused."""

    def test_cap_equal_to_authorization_cap_is_admitted(self):
        verdict = gate.verify_mission(
            mission(cap=0.9), gate.parse_authorization(free_auth())
        )
        self.assertTrue(verdict.accepted)

    def test_cap_zero_authorization_admits_only_zero(self):
        auth = gate.parse_authorization(free_auth(cap=0))
        self.assertTrue(gate.verify_mission(mission(cap=0), auth).accepted)
        verdict = gate.verify_mission(mission(cap=0.01), auth)
        self.assertFalse(verdict.accepted)
        self.assertIn(gate.CAP_EXCEEDED, codes(verdict))

    def test_integer_caps_compare_correctly(self):
        auth = gate.parse_authorization(free_auth(cap=0))
        verdict = gate.verify_mission(mission(cap=1), auth)
        self.assertFalse(verdict.accepted)
        self.assertIn(gate.CAP_EXCEEDED, codes(verdict))

    def test_just_over_cap_refused(self):
        verdict = gate.verify_mission(
            mission(cap=0.9000000001), gate.parse_authorization(free_auth())
        )
        self.assertFalse(verdict.accepted)
        self.assertIn(gate.CAP_EXCEEDED, codes(verdict))

    def test_free_only_with_zero_cap_is_admitted(self):
        verdict = gate.verify_mission(
            mission(cap=0), gate.parse_authorization(free_auth(cap=0))
        )
        self.assertTrue(verdict.accepted)


class MultipleViolationTests(unittest.TestCase):
    """All conformance violations are reported deterministically."""

    def test_tier_model_and_cap_violations_all_reported(self):
        verdict = gate.verify_mission(
            {"tier": "balanced_pro", "model": "ghost-model", "cap": 99},
            gate.parse_authorization(free_auth()),
        )
        self.assertFalse(verdict.accepted)
        self.assertEqual(
            codes(verdict),
            (
                gate.TIER_FREE_ONLY_VIOLATION,
                gate.MODEL_NOT_APPROVED,
                gate.CAP_EXCEEDED,
            ),
        )

    def test_unknown_tier_reports_single_tier_reason(self):
        verdict = gate.verify_mission(
            {"tier": "mystery", "model": "ghost", "cap": 99},
            gate.parse_authorization(free_auth()),
        )
        self.assertFalse(verdict.accepted)
        self.assertEqual(
            codes(verdict),
            (gate.TIER_UNKNOWN, gate.MODEL_NOT_APPROVED, gate.CAP_EXCEEDED),
        )

    def test_reasons_are_code_colon_detail(self):
        verdict = gate.verify_mission(
            BALANCED, gate.parse_authorization(free_auth())
        )
        for reason in verdict.reasons:
            self.assertRegex(reason, r"^[A-Z_]+: .+")


class PathVerificationTests(unittest.TestCase):
    """File-level flow: authorization first, read-only dossier, full accept."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = pathlib.Path(self._tmp.name)
        self.auth = self.root / "authorization.json"
        self.dossier = self.root / "dossier.json"
        self.auth.write_text(json.dumps(FREE_AUTH), encoding="utf-8")
        self.dossier.write_text(json.dumps(FREE_ROUTINE), encoding="utf-8")

    def test_valid_pair_accepts(self):
        verdict = gate.verify_paths(str(self.dossier), str(self.auth))
        self.assertTrue(verdict.accepted)
        self.assertEqual(verdict.reasons, ())
        self.assertEqual(verdict.tier, "free_routine")
        self.assertEqual(verdict.model, "mimo-v2.6-flash")

    def test_balanced_pro_pair_rejected_at_paths_level(self):
        self.dossier.write_text(json.dumps(BALANCED), encoding="utf-8")
        verdict = gate.verify_paths(str(self.dossier), str(self.auth))
        self.assertFalse(verdict.accepted)
        self.assertEqual(codes(verdict), (gate.TIER_FREE_ONLY_VIOLATION,))

    def test_missing_dossier_reports_dossier_missing(self):
        verdict = gate.verify_paths(str(self.root / "absent.json"), str(self.auth))
        self.assertFalse(verdict.accepted)
        self.assertEqual(codes(verdict), (gate.DOSSIER_MISSING,))

    def test_malformed_dossier_reports_dossier_malformed(self):
        self.dossier.write_text("{broken", encoding="utf-8")
        verdict = gate.verify_paths(str(self.dossier), str(self.auth))
        self.assertFalse(verdict.accepted)
        self.assertEqual(codes(verdict), (gate.DOSSIER_MALFORMED,))

    def test_load_authorization_reads_real_file(self):
        parsed = gate.load_authorization(str(self.auth))
        self.assertIs(parsed.free_only, True)
        self.assertEqual(parsed.cap, 0.9)

    def test_verify_paths_does_not_mutate_inputs_or_files(self):
        before_auth = self.auth.read_bytes()
        before_dossier = self.dossier.read_bytes()
        gate.verify_paths(str(self.dossier), str(self.auth))
        self.assertEqual(self.auth.read_bytes(), before_auth)
        self.assertEqual(self.dossier.read_bytes(), before_dossier)


class DeterminismAndPurityTests(unittest.TestCase):
    """Deterministic verdicts, no input mutation, no external effects."""

    def test_repeat_calls_are_identical(self):
        auth = gate.parse_authorization(free_auth())
        first = gate.verify_mission(
            {"tier": "balanced_pro", "model": "ghost", "cap": 9}, auth
        )
        second = gate.verify_mission(
            {"tier": "balanced_pro", "model": "ghost", "cap": 9}, auth
        )
        self.assertEqual(first, second)

    def test_inputs_are_not_mutated(self):
        auth_payload = free_auth()
        dossier = mission()
        auth_snapshot = copy.deepcopy(auth_payload)
        dossier_snapshot = copy.deepcopy(dossier)
        gate.verify_mission(dossier, auth_payload)
        self.assertEqual(auth_payload, auth_snapshot)
        self.assertEqual(dossier, dossier_snapshot)

    def test_as_dict_is_json_serializable(self):
        verdict = gate.verify_mission(BALANCED, gate.parse_authorization(free_auth()))
        encoded = json.dumps(verdict.as_dict(), sort_keys=True)
        decoded = json.loads(encoded)
        self.assertEqual(decoded["schema"], gate.SCHEMA)
        self.assertFalse(decoded["accepted"])
        self.assertEqual(decoded["status"], "REJECTED")
        self.assertTrue(decoded["reasons"])

    def test_accepted_as_dict_shape(self):
        verdict = gate.verify_mission(FREE_ROUTINE, gate.parse_authorization(free_auth()))
        decoded = json.loads(json.dumps(verdict.as_dict(), sort_keys=True))
        self.assertTrue(decoded["accepted"])
        self.assertEqual(decoded["status"], "ACCEPTED")
        self.assertEqual(decoded["reasons"], [])

    def test_authorization_as_dict_round_trip(self):
        parsed = gate.parse_authorization(FREE_AUTH)
        self.assertEqual(gate.parse_authorization(parsed.as_dict()), parsed)

    def test_module_imports_no_external_effect_modules(self):
        import ast

        tree = ast.parse(pathlib.Path(gate.__file__).read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".", 1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".", 1)[0])
        forbidden = {"subprocess", "socket", "ssl", "urllib", "http",
                     "requests", "shutil", "tempfile", "ctypes", "multiprocessing"}
        self.assertEqual(imported & forbidden, set())
        self.assertTrue(imported <= {
            "__future__", "argparse", "collections", "dataclasses", "json",
            "math", "os", "sys", "typing",
        })

    def test_verification_excludes_execution(self):
        verdict = gate.verify_mission(FREE_ROUTINE, gate.parse_authorization(free_auth()))
        self.assertFalse(
            any(
                token in " ".join(verdict.as_dict()).lower()
                for token in ("executed", "deployed", "qualified")
            )
        )

    def test_reason_codes_constant_is_exported(self):
        self.assertEqual(len(gate.REASON_CODES), 8)
        for code in gate.REASON_CODES:
            self.assertIn(code, gate.__all__)


class CliTests(unittest.TestCase):
    """CLI wrapper: exit 0 only for an accepted dossier."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = pathlib.Path(self._tmp.name)
        self.auth = self.root / "authorization.json"
        self.auth.write_text(json.dumps(FREE_AUTH), encoding="utf-8")
        self.dossier = self.root / "dossier.json"
        self.dossier.write_text(json.dumps(FREE_ROUTINE), encoding="utf-8")

    def _run(self, argv):
        from io import StringIO
        from contextlib import redirect_stdout

        buffer = StringIO()
        with redirect_stdout(buffer):
            code = gate.main(argv)
        return code, json.loads(buffer.getvalue())

    def test_cli_accepts_nominal_pair(self):
        code, payload = self._run(
            ["--authorization", str(self.auth), "--dossier", str(self.dossier)]
        )
        self.assertEqual(code, 0)
        self.assertTrue(payload["accepted"])

    def test_cli_rejects_balanced_pro(self):
        self.dossier.write_text(json.dumps(BALANCED), encoding="utf-8")
        code, payload = self._run(
            ["--authorization", str(self.auth), "--dossier", str(self.dossier)]
        )
        self.assertEqual(code, 1)
        self.assertFalse(payload["accepted"])
        self.assertIn(gate.TIER_FREE_ONLY_VIOLATION, payload["reasons"][0])

    def test_cli_missing_authorization_exits_one(self):
        code, payload = self._run(
            [
                "--authorization",
                str(self.root / "absent.json"),
                "--dossier",
                str(self.dossier),
            ]
        )
        self.assertEqual(code, 1)
        self.assertFalse(payload["accepted"])
        self.assertIn(gate.AUTHORIZATION_MISSING, payload["reasons"][0])


class ExportSurfaceTests(unittest.TestCase):
    """Public surface stays complete for consumers."""

    def test_all_exports_resolve(self):
        for name in gate.__all__:
            with self.subTest(name=name):
                self.assertTrue(hasattr(gate, name))

    def test_reason_codes_are_unique(self):
        self.assertEqual(len(set(gate.REASON_CODES)), len(gate.REASON_CODES))

    def test_constants_are_strings(self):
        for code in gate.REASON_CODES:
            self.assertIsInstance(code, str)
            self.assertTrue(code.isupper())


if __name__ == "__main__":
    unittest.main()
