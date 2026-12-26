"""Thorough unittest coverage for the R09 wave 1 cost-quality calculator.

Covers nominal calculation, ratio rounding boundaries, free/zero cost, empty
and absent-evidence UNKNOWN outcomes, strict fail-closed refusals (shape,
types, stale/mismatched SHA pins, project and currency scope, budget cap,
duplicates), deterministic provenance digests, input immutability and the pure
stdin/stdout CLI.  Zero tests are skipped.
"""
import contextlib
import copy
import hashlib
import io
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v28_w1_cost_quality as cq  # noqa: E402

BASE_SHA = "127728f6efa631d7d2988340688de92f6722bc10"
RECEIPT_A = "a" * 64
RECEIPT_B = "b" * 64
RECEIPT_C = "c" * 64
RECEIPT_D = "d" * 64


def make_policy(**overrides):
    doc = {
        "schema": cq.POLICY_SCHEMA,
        "project": "JARVIS",
        "base_sha": BASE_SHA,
        "revision": 7,
        "issued_at_epoch": 1000,
        "max_age_seconds": 3600,
        "currency": "EUR",
        "max_total_micros": 10_000_000,
    }
    manifest_override = overrides.pop("manifest_sha256", None)
    doc.update(overrides)
    doc["manifest_sha256"] = (
        cq.manifest_digest(doc) if manifest_override is None else manifest_override
    )
    return doc


def make_mission(mid="m1", project=None, status=None, micros=1_000_000,
                 currency="EUR", qualify=True, cost=True, **extra):
    doc = {"id": mid, "project": project if project is not None else "JARVIS"}
    if qualify:
        doc["qualification"] = {
            "status": cq.QUALIFIED if status is None else status,
            "receipt_sha256": extra.pop("qualification_receipt", RECEIPT_A),
        }
    else:
        doc["qualification"] = None
    if cost:
        doc["cost"] = {
            "micros": micros,
            "currency": currency,
            "receipt_sha256": extra.pop("cost_receipt", RECEIPT_B),
        }
    else:
        doc["cost"] = None
    doc.update(extra)
    return doc


def make_request(policy, missions=None, **overrides):
    doc = {
        "schema": cq.REQUEST_SCHEMA,
        "project": policy["project"],
        "base_sha": policy["base_sha"],
        "pin": {
            "sha256": policy["manifest_sha256"],
            "revision": policy["revision"],
            "observed_at_epoch": 1000,
        },
        "now_epoch": 1000,
        "missions": (
            [make_mission("m1", micros=1_500_000, qualification_receipt=RECEIPT_A)]
            if missions is None else missions
        ),
    }
    doc.update(overrides)
    return doc


def make_envelope(policy=None, request=None, missions=None):
    policy = make_policy() if policy is None else policy
    if request is None:
        request = make_request(policy, missions=missions)
    return {"policy": policy, "request": request}


class NominalCalculationTests(unittest.TestCase):
    def test_two_qualified_missions_average(self):
        policy = make_policy()
        missions = [
            make_mission("m2", micros=1_000_000, qualification_receipt=RECEIPT_C),
            make_mission("m1", micros=2_000_000, qualification_receipt=RECEIPT_A),
        ]
        result = cq.assess(make_envelope(policy, missions=missions))
        self.assertEqual(result["verdict"], cq.CALCULATED)
        self.assertEqual(result["schema"], cq.OUTPUT_SCHEMA)
        self.assertEqual(result["project"], "JARVIS")
        self.assertEqual(result["currency"], "EUR")
        self.assertEqual(result["total_missions"], 2)
        self.assertEqual(result["qualified_missions"], 2)
        self.assertEqual(result["total_cost_micros"], 3_000_000)
        self.assertEqual(result["cost_per_qualified"], "1.500000")
        self.assertEqual(
            result["cost_per_qualified_ratio_micros"],
            {"numerator": 3_000_000, "denominator": 2},
        )
        self.assertEqual(result["reasons"], [])
        self.assertEqual([m["id"] for m in result["missions"]], ["m1", "m2"])
        self.assertEqual(result["limits"], list(cq.LIMITS))

    def test_unqualified_missions_stay_in_total_cost_denominator_qualified_only(self):
        policy = make_policy()
        missions = [
            make_mission("m1", micros=1_000_000, status=cq.QUALIFIED,
                         qualification_receipt=RECEIPT_A),
            make_mission("m2", micros=2_000_000, status=cq.NOT_QUALIFIED,
                         qualification_receipt=RECEIPT_C),
        ]
        result = cq.assess(make_envelope(policy, missions=missions))
        self.assertEqual(result["verdict"], cq.CALCULATED)
        self.assertEqual(result["total_missions"], 2)
        self.assertEqual(result["qualified_missions"], 1)
        self.assertEqual(result["total_cost_micros"], 3_000_000)
        self.assertEqual(result["cost_per_qualified"], "3.000000")
        statuses = {m["id"]: m["qualification_status"] for m in result["missions"]}
        self.assertEqual(statuses, {"m1": cq.QUALIFIED, "m2": cq.NOT_QUALIFIED})

    def test_zero_cost_qualified_mission_is_calculated_free(self):
        policy = make_policy()
        missions = [make_mission("m1", micros=0)]
        result = cq.assess(make_envelope(policy, missions=missions))
        self.assertEqual(result["verdict"], cq.CALCULATED)
        self.assertEqual(result["total_cost_micros"], 0)
        self.assertEqual(result["cost_per_qualified"], "0.000000")
        self.assertEqual(
            result["cost_per_qualified_ratio_micros"],
            {"numerator": 0, "denominator": 1},
        )

    def test_total_equal_to_budget_cap_is_calculated(self):
        policy = make_policy(max_total_micros=5_000_000)
        missions = [make_mission("m1", micros=5_000_000)]
        result = cq.assess(make_envelope(policy, missions=missions))
        self.assertEqual(result["verdict"], cq.CALCULATED)
        self.assertEqual(result["cost_per_qualified"], "5.000000")

    def test_fractional_ratio_rounds_to_six_decimals(self):
        policy = make_policy()
        missions = [
            make_mission("m1", micros=1_000_000),
            make_mission("m2", micros=0),
            make_mission("m3", micros=0),
        ]
        result = cq.assess(make_envelope(policy, missions=missions))
        self.assertEqual(result["verdict"], cq.CALCULATED)
        self.assertEqual(result["total_cost_micros"], 1_000_000)
        self.assertEqual(result["qualified_missions"], 3)
        self.assertEqual(result["cost_per_qualified"], "0.333333")

    def test_half_even_tie_rounding(self):
        policy = make_policy()
        # 1 micro / 2 qualified = 0.0000005 -> ties to even 0.000000.
        missions = [
            make_mission("m1", micros=1),
            make_mission("m2", micros=0),
        ]
        result = cq.assess(make_envelope(policy, missions=missions))
        self.assertEqual(result["cost_per_qualified"], "0.000000")
        # 3 micros / 2 qualified = 0.0000015 -> ties to even 0.000002.
        missions = [
            make_mission("m1", micros=3),
            make_mission("m2", micros=0),
        ]
        result = cq.assess(make_envelope(policy, missions=missions))
        self.assertEqual(result["cost_per_qualified"], "0.000002")

    def test_missions_are_sorted_by_id_in_output(self):
        policy = make_policy()
        missions = [
            make_mission("z9", micros=100),
            make_mission("a1", micros=200),
            make_mission("M5", micros=300),
        ]
        result = cq.assess(make_envelope(policy, missions=missions))
        self.assertEqual(
            [m["id"] for m in result["missions"]], ["M5", "a1", "z9"]
        )
        self.assertEqual(result["total_cost_micros"], 600)

    def test_pin_age_exactly_max_age_is_accepted(self):
        policy = make_policy(max_age_seconds=3600)
        request = make_request(policy, now_epoch=1000 + 3600)
        result = cq.assess(make_envelope(policy, request=request))
        self.assertEqual(result["verdict"], cq.CALCULATED)


class UnknownEvidenceTests(unittest.TestCase):
    def test_empty_missions_is_unknown_with_no_missions(self):
        policy = make_policy()
        result = cq.assess(make_envelope(policy, missions=[]))
        self.assertEqual(result["verdict"], cq.UNKNOWN)
        self.assertIn("NO_MISSIONS", result["reasons"])
        self.assertEqual(result["total_missions"], 0)
        self.assertEqual(result["qualified_missions"], cq.UNKNOWN)
        self.assertEqual(result["total_cost_micros"], cq.UNKNOWN)
        self.assertEqual(result["cost_per_qualified"], cq.UNKNOWN)
        self.assertEqual(result["cost_per_qualified_ratio_micros"], cq.UNKNOWN)
        self.assertEqual(result["missions"], [])

    def test_absent_cost_evidence_is_unknown_not_zero(self):
        policy = make_policy()
        missions = [make_mission("m1", cost=False)]
        result = cq.assess(make_envelope(policy, missions=missions))
        self.assertEqual(result["verdict"], cq.UNKNOWN)
        self.assertIn("COST_EVIDENCE_ABSENT", result["reasons"])
        self.assertEqual(result["total_cost_micros"], cq.UNKNOWN)
        self.assertEqual(result["cost_per_qualified"], cq.UNKNOWN)
        self.assertEqual(result["qualified_missions"], 1)
        self.assertEqual(result["missions"][0]["cost_micros"], cq.UNKNOWN)
        self.assertEqual(result["missions"][0]["currency"], cq.UNKNOWN)
        self.assertEqual(result["missions"][0]["cost_receipt_sha256"], cq.UNKNOWN)

    def test_absent_qualification_evidence_is_unknown(self):
        policy = make_policy()
        missions = [make_mission("m1", qualify=False)]
        result = cq.assess(make_envelope(policy, missions=missions))
        self.assertEqual(result["verdict"], cq.UNKNOWN)
        self.assertIn("QUALIFICATION_EVIDENCE_ABSENT", result["reasons"])
        self.assertEqual(result["qualified_missions"], cq.UNKNOWN)
        self.assertEqual(result["total_cost_micros"], 1_000_000)
        self.assertEqual(result["cost_per_qualified"], cq.UNKNOWN)
        self.assertEqual(result["missions"][0]["qualification_status"], cq.UNKNOWN)
        self.assertEqual(
            result["missions"][0]["qualification_receipt_sha256"], cq.UNKNOWN
        )

    def test_all_not_qualified_is_unknown_no_qualified_mission(self):
        policy = make_policy()
        missions = [
            make_mission("m1", status=cq.NOT_QUALIFIED),
            make_mission("m2", status=cq.NOT_QUALIFIED),
        ]
        result = cq.assess(make_envelope(policy, missions=missions))
        self.assertEqual(result["verdict"], cq.UNKNOWN)
        self.assertEqual(result["reasons"], ["NO_QUALIFIED_MISSION"])
        self.assertEqual(result["qualified_missions"], 0)
        self.assertEqual(result["cost_per_qualified"], cq.UNKNOWN)
        self.assertEqual(result["cost_per_qualified_ratio_micros"], cq.UNKNOWN)

    def test_partial_missing_evidence_marks_whole_ratio_unknown(self):
        policy = make_policy()
        missions = [
            make_mission("m1", micros=1_000_000),
            make_mission("m2", cost=False),
        ]
        result = cq.assess(make_envelope(policy, missions=missions))
        self.assertEqual(result["verdict"], cq.UNKNOWN)
        self.assertIn("COST_EVIDENCE_ABSENT", result["reasons"])
        self.assertEqual(result["total_cost_micros"], cq.UNKNOWN)
        self.assertEqual(result["cost_per_qualified"], cq.UNKNOWN)


class RefusalShapeTests(unittest.TestCase):
    def assertRefused(self, envelope, code):
        result = cq.assess(envelope)
        self.assertEqual(result["verdict"], cq.REFUSE)
        self.assertIn(code, result["reasons"])
        self.assertEqual(result["cost_per_qualified"], cq.UNKNOWN)
        self.assertEqual(result["cost_per_qualified_ratio_micros"], cq.UNKNOWN)
        self.assertEqual(result["missions"], [])
        return result

    def test_non_dict_envelope_refused(self):
        for bad in (None, [], "x", 1, True):
            with self.subTest(bad=bad):
                self.assertRefused(bad, "INPUT_MALFORMED")

    def test_missing_envelope_key_refused(self):
        env = make_envelope()
        del env["request"]
        self.assertRefused(env, "INPUT_MALFORMED")

    def test_extra_envelope_key_refused(self):
        env = make_envelope()
        env["extra"] = 1
        self.assertRefused(env, "INPUT_MALFORMED")

    def test_wrong_request_schema_refused(self):
        policy = make_policy()
        request = make_request(policy, schema="WRONG/1")
        self.assertRefused(make_envelope(policy, request=request), "REQUEST_SHAPE_INVALID")

    def test_missing_request_field_refused(self):
        policy = make_policy()
        request = make_request(policy)
        del request["now_epoch"]
        self.assertRefused(make_envelope(policy, request=request), "REQUEST_FIELDS_MISSING")

    def test_extra_request_field_refused(self):
        policy = make_policy()
        request = make_request(policy)
        request["unexpected"] = True
        self.assertRefused(make_envelope(policy, request=request), "REQUEST_FIELDS_UNEXPECTED")

    def test_missions_must_be_list_and_bounded(self):
        policy = make_policy()
        request = make_request(policy, missions={"x": 1})
        self.assertRefused(make_envelope(policy, request=request), "MISSIONS_SHAPE_INVALID")
        too_many = [make_mission(f"m{i:03d}", micros=0) for i in range(cq.MAX_MISSIONS + 1)]
        request = make_request(policy, missions=too_many)
        self.assertRefused(make_envelope(policy, request=request), "TOO_MANY_MISSIONS")

    def test_missing_policy_field_refused(self):
        policy = make_policy()
        del policy["currency"]
        self.assertRefused(make_envelope(policy), "POLICY_FIELDS_MISSING")

    def test_extra_policy_field_refused(self):
        policy = make_policy()
        policy["extra"] = 1
        self.assertRefused(make_envelope(policy), "POLICY_FIELDS_UNEXPECTED")

    def test_bad_policy_schema_refused(self):
        policy = make_policy(schema="OTHER/1")
        self.assertRefused(make_envelope(policy), "POLICY_SHAPE_INVALID")

    def test_bad_policy_manifest_digest_refused(self):
        policy = make_policy(manifest_sha256="0" * 64)
        self.assertRefused(make_envelope(policy), "POLICY_DIGEST_MISMATCH")

    def test_policy_manifest_must_be_hex64(self):
        policy = make_policy(manifest_sha256="XYZ")
        self.assertRefused(make_envelope(policy), "PIN_SHAPE_INVALID")
        with self.assertRaises(cq.Refusal) as ctx:
            cq.parse_policy(policy)
        self.assertEqual(ctx.exception.code, "POLICY_SHAPE_INVALID")

    def test_bad_types_for_integers_refused(self):
        for field in ("revision", "issued_at_epoch", "max_age_seconds", "max_total_micros"):
            with self.subTest(field=field):
                policy = make_policy(**{field: True})
                with self.assertRaises(cq.Refusal) as ctx:
                    cq.parse_policy(policy)
                self.assertEqual(ctx.exception.code, "POLICY_SHAPE_INVALID")
                self.assertEqual(cq.assess(make_envelope(policy))["verdict"], cq.REFUSE)
        for bad_policy in (
            make_policy(max_total_micros=-1),
            make_policy(max_age_seconds=0),
            make_policy(max_age_seconds=cq.MAX_AGE + 1),
        ):
            with self.assertRaises(cq.Refusal) as ctx:
                cq.parse_policy(bad_policy)
            self.assertEqual(ctx.exception.code, "POLICY_SHAPE_INVALID")
            self.assertEqual(cq.assess(make_envelope(bad_policy))["verdict"], cq.REFUSE)

    def test_bad_project_and_currency_codes_refused(self):
        policy = make_policy(project=" bad project")
        self.assertRefused(make_envelope(policy), "PROJECT_INVALID")
        policy = make_policy(currency="eur")
        self.assertRefused(make_envelope(policy), "CURRENCY_INVALID")
        policy = make_policy(currency="EURO")
        self.assertRefused(make_envelope(policy), "CURRENCY_INVALID")

    def test_bad_base_sha_refused(self):
        policy = make_policy(base_sha="127728F6EFA631D7D2988340688DE92F6722BC10")
        self.assertRefused(make_envelope(policy), "BASE_SHA_INVALID")
        policy = make_policy(base_sha="abc")
        self.assertRefused(make_envelope(policy), "BASE_SHA_INVALID")

    def test_bad_mission_shape_refused(self):
        policy = make_policy()
        for bad_mission, code in (
            (["not", "dict"], "MISSION_SHAPE_INVALID"),
            ({"id": "m1"}, "MISSION_FIELDS_MISSING"),
            ({**make_mission("m1"), "extra": 1}, "MISSION_FIELDS_UNEXPECTED"),
        ):
            with self.subTest(code=code):
                request = make_request(policy, missions=[bad_mission])
                self.assertRefused(make_envelope(policy, request=request), code)

    def test_bad_mission_id_and_project_refused(self):
        policy = make_policy()
        for bad_id in ("", "-bad", "has space", "x" * 97, 7):
            with self.subTest(bad_id=bad_id):
                request = make_request(policy, missions=[make_mission(bad_id)])
                self.assertRefused(make_envelope(policy, request=request), "MISSION_ID_INVALID")
        request = make_request(policy, missions=[make_mission("m1", project="OTHER")])
        self.assertRefused(make_envelope(policy, request=request), "PROJECT_SCOPE_MISMATCH")

    def test_duplicate_mission_id_refused(self):
        policy = make_policy()
        missions = [make_mission("m1"), make_mission("m1", micros=2)]
        request = make_request(policy, missions=missions)
        self.assertRefused(make_envelope(policy, request=request), "DUPLICATE_MISSION_ID")

    def test_bad_qualification_values_refused(self):
        policy = make_policy()
        for qualification, code in (
            ("QUALIFIED", "QUALIFICATION_SHAPE_INVALID"),
            ({"status": "MAYBE", "receipt_sha256": RECEIPT_A},
             "QUALIFICATION_STATUS_INVALID"),
            ({"status": cq.QUALIFIED, "receipt_sha256": "short"},
             "QUALIFICATION_RECEIPT_INVALID"),
            ({"status": cq.QUALIFIED}, "QUALIFICATION_FIELDS_MISSING"),
        ):
            with self.subTest(code=code):
                mission = make_mission("m1")
                mission["qualification"] = qualification
                request = make_request(policy, missions=[mission])
                self.assertRefused(make_envelope(policy, request=request), code)

    def test_bad_cost_values_refused(self):
        policy = make_policy()
        for cost, code in (
            ([], "COST_SHAPE_INVALID"),
            ({"micros": -1, "currency": "EUR", "receipt_sha256": RECEIPT_B},
             "COST_INVALID"),
            ({"micros": True, "currency": "EUR", "receipt_sha256": RECEIPT_B},
             "COST_INVALID"),
            ({"micros": 1.5, "currency": "EUR", "receipt_sha256": RECEIPT_B},
             "COST_INVALID"),
            ({"micros": 1, "currency": "USD", "receipt_sha256": RECEIPT_B},
             "CURRENCY_MISMATCH"),
            ({"micros": 1, "currency": "EUR", "receipt_sha256": "bad"},
             "COST_RECEIPT_INVALID"),
            ({"micros": 1, "currency": "EUR"}, "COST_FIELDS_MISSING"),
        ):
            with self.subTest(code=code):
                mission = make_mission("m1")
                mission["cost"] = cost
                request = make_request(policy, missions=[mission])
                self.assertRefused(make_envelope(policy, request=request), code)

    def test_budget_cap_exceeded_refused(self):
        policy = make_policy(max_total_micros=999)
        missions = [make_mission("m1", micros=1000)]
        request = make_request(policy, missions=missions)
        self.assertRefused(make_envelope(policy, request=request), "BUDGET_CAP_EXCEEDED")


class RefusalPinTests(unittest.TestCase):
    def assess_with(self, policy, request):
        return cq.assess({"policy": policy, "request": request})

    def test_project_scope_mismatch_between_request_and_policy(self):
        policy = make_policy()
        request = make_request(policy, project="OTHER")
        result = self.assess_with(policy, request)
        self.assertEqual(result["verdict"], cq.REFUSE)
        self.assertIn("PROJECT_SCOPE_MISMATCH", result["reasons"])

    def test_stale_base_sha_mismatch(self):
        policy = make_policy()
        request = make_request(policy, base_sha="f" * 40)
        result = self.assess_with(policy, request)
        self.assertEqual(result["verdict"], cq.REFUSE)
        self.assertIn("STALE_BASE_SHA_PIN", result["reasons"])

    def test_pin_revision_and_digest_mismatch(self):
        policy = make_policy()
        request = make_request(policy)
        request["pin"] = {
            "sha256": "e" * 64,
            "revision": policy["revision"] + 1,
            "observed_at_epoch": 1000,
        }
        result = self.assess_with(policy, request)
        self.assertEqual(result["verdict"], cq.REFUSE)
        self.assertIn("PIN_REVISION_MISMATCH", result["reasons"])
        self.assertIn("PIN_DIGEST_MISMATCH", result["reasons"])

    def test_stale_sha_pin_after_max_age(self):
        policy = make_policy(max_age_seconds=3600)
        request = make_request(policy, now_epoch=1000 + 3601)
        result = self.assess_with(policy, request)
        self.assertEqual(result["verdict"], cq.REFUSE)
        self.assertEqual(result["reasons"], ["STALE_SHA_PIN"])

    def test_pin_observed_in_future(self):
        policy = make_policy()
        request = make_request(policy, now_epoch=999)
        result = self.assess_with(policy, request)
        self.assertEqual(result["verdict"], cq.REFUSE)
        self.assertIn("PIN_FROM_FUTURE", result["reasons"])

    def test_bad_pin_shape_fields_refused(self):
        policy = make_policy()
        request = make_request(policy)
        request["pin"]["extra"] = 1
        result = self.assess_with(policy, request)
        self.assertEqual(result["verdict"], cq.REFUSE)
        self.assertIn("PIN_FIELDS_UNEXPECTED", result["reasons"])
        request = make_request(policy)
        del request["pin"]["revision"]
        result = self.assess_with(policy, request)
        self.assertEqual(result["verdict"], cq.REFUSE)
        self.assertIn("PIN_FIELDS_MISSING", result["reasons"])
        request = make_request(policy)
        request["pin"]["sha256"] = "nothex"
        result = self.assess_with(policy, request)
        self.assertEqual(result["verdict"], cq.REFUSE)
        self.assertIn("PIN_SHAPE_INVALID", result["reasons"])


class ProvenanceAndDeterminismTests(unittest.TestCase):
    def test_identical_envelopes_produce_identical_canonical_json(self):
        env = make_envelope(missions=[
            make_mission("b", micros=20),
            make_mission("a", micros=10),
        ])
        first = cq.assess(env)
        second = cq.assess(copy.deepcopy(env))
        self.assertEqual(cq.canonical_json(first), cq.canonical_json(second))
        self.assertEqual(first["result_sha256"], second["result_sha256"])

    def test_mission_input_order_does_not_change_calculation_fields(self):
        env1 = make_envelope(missions=[
            make_mission("b", micros=20),
            make_mission("a", micros=10),
        ])
        env2 = make_envelope(missions=[
            make_mission("a", micros=10),
            make_mission("b", micros=20),
        ])
        first = cq.assess(env1)
        second = cq.assess(env2)
        self.assertEqual(first["verdict"], cq.CALCULATED)
        self.assertEqual(second["verdict"], cq.CALCULATED)
        self.assertEqual(first["missions"], second["missions"])
        self.assertEqual(first["total_cost_micros"], second["total_cost_micros"])
        self.assertEqual(first["cost_per_qualified"], second["cost_per_qualified"])
        # Envelope provenance honestly reflects the differing input order.
        self.assertNotEqual(
            first["provenance"]["envelope_sha256"],
            second["provenance"]["envelope_sha256"],
        )

    def test_result_digest_matches_recomputed_body(self):
        result = cq.assess(make_envelope())
        expected = cq.result_digest(result)
        self.assertEqual(result["result_sha256"], expected)
        self.assertEqual(len(result["result_sha256"]), 64)
        self.assertNotIn("result_sha256", json.loads(cq.canonical_json(result))["provenance"])

    def test_manifest_digest_excludes_manifest_field(self):
        policy = make_policy()
        tampered = dict(policy)
        tampered["manifest_sha256"] = "0" * 64
        self.assertEqual(cq.manifest_digest(policy), cq.manifest_digest(tampered))
        self.assertEqual(policy["manifest_sha256"], cq.manifest_digest(policy))

    def test_success_provenance_contains_all_digests_and_pin(self):
        policy = make_policy()
        request = make_request(policy)
        env = make_envelope(policy, request)
        result = cq.assess(env)
        prov = result["provenance"]
        self.assertEqual(prov["envelope_sha256"], cq.provenance_digest(env))
        self.assertEqual(prov["request_sha256"], cq.provenance_digest(request))
        self.assertEqual(prov["policy_sha256"], cq.provenance_digest(policy))
        self.assertEqual(prov["policy_manifest_sha256"], policy["manifest_sha256"])
        self.assertEqual(prov["policy_revision"], policy["revision"])
        self.assertEqual(prov["pin"], request["pin"])

    def test_mission_digest_matches_normalized_fields(self):
        policy = make_policy()
        env = make_envelope(policy, missions=[make_mission("m1", micros=123)])
        result = cq.assess(env)
        mission = result["missions"][0]
        expected = cq.provenance_digest({
            "id": "m1",
            "project": "JARVIS",
            "qualification": {"status": cq.QUALIFIED, "receipt_sha256": RECEIPT_A},
            "cost": {"micros": 123, "currency": "EUR", "receipt_sha256": RECEIPT_B},
        })
        self.assertEqual(mission["mission_sha256"], expected)

    def test_refused_envelope_keeps_known_digests(self):
        policy = make_policy()
        request = make_request(policy, project="OTHER")
        env = {"policy": policy, "request": request}
        result = cq.assess(env)
        self.assertEqual(result["verdict"], cq.REFUSE)
        prov = result["provenance"]
        self.assertEqual(prov["envelope_sha256"], cq.provenance_digest(env))
        self.assertEqual(prov["request_sha256"], cq.provenance_digest(request))
        self.assertEqual(prov["policy_sha256"], cq.provenance_digest(policy))

    def test_malformed_envelope_provenance_is_explicit_unknown(self):
        result = cq.assess(["not", "an", "envelope"])
        self.assertEqual(result["verdict"], cq.REFUSE)
        prov = result["provenance"]
        self.assertEqual(prov["envelope_sha256"], cq.provenance_digest(["not", "an", "envelope"]))
        self.assertEqual(prov["request_sha256"], cq.UNKNOWN)
        self.assertEqual(prov["policy_sha256"], cq.UNKNOWN)
        self.assertEqual(prov["policy_manifest_sha256"], cq.UNKNOWN)
        self.assertEqual(prov["pin"]["sha256"], cq.UNKNOWN)

    def test_safe_digest_returns_unknown_for_unsafe_values(self):
        self.assertEqual(cq.safe_digest({"x": object()}), cq.UNKNOWN)
        self.assertEqual(cq.safe_digest({"x": float("nan")}), cq.UNKNOWN)
        cyclic = {}
        cyclic["self"] = cyclic
        self.assertEqual(cq.safe_digest(cyclic), cq.UNKNOWN)

    def test_canonical_json_rejects_nan(self):
        with self.assertRaises(ValueError):
            cq.canonical_json({"x": float("nan")})

    def test_assess_does_not_mutate_input(self):
        env = make_envelope()
        snapshot = copy.deepcopy(env)
        cq.assess(env)
        self.assertEqual(env, snapshot)

    def test_parse_envelope_returns_parsed_request_and_policy(self):
        policy = make_policy()
        env = make_envelope(policy)
        request, parsed_policy = cq.parse_envelope(env)
        self.assertEqual(request["project"], policy["project"])
        self.assertEqual(parsed_policy["manifest_sha256"], policy["manifest_sha256"])

    def test_parse_envelope_raises_refusal_on_defect(self):
        with self.assertRaises(cq.Refusal) as ctx:
            cq.parse_envelope({"policy": make_policy(), "request": {}})
        self.assertEqual(ctx.exception.code, "REQUEST_FIELDS_MISSING")


class CliTests(unittest.TestCase):
    def run_cli(self, raw, argv=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = cq.main(argv or [], source=io.BytesIO(raw))
        return rc, out.getvalue()

    def test_cli_calculated_exit_zero(self):
        env = make_envelope()
        rc, out = self.run_cli(cq.canonical_json(env).encode("utf-8"))
        self.assertEqual(rc, 0)
        doc = json.loads(out)
        self.assertEqual(doc["verdict"], cq.CALCULATED)
        self.assertEqual(out, cq.canonical_json(doc) + "\n")

    def test_cli_unknown_exit_three(self):
        env = make_envelope(missions=[])
        rc, out = self.run_cli(cq.canonical_json(env).encode("utf-8"))
        self.assertEqual(rc, 3)
        doc = json.loads(out)
        self.assertEqual(doc["verdict"], cq.UNKNOWN)
        self.assertIn("NO_MISSIONS", doc["reasons"])

    def test_cli_refused_exit_two(self):
        env = make_envelope()
        env["request"]["project"] = "OTHER"
        rc, out = self.run_cli(cq.canonical_json(env).encode("utf-8"))
        self.assertEqual(rc, 2)
        doc = json.loads(out)
        self.assertEqual(doc["verdict"], cq.REFUSE)

    def test_cli_empty_input_refused(self):
        rc, out = self.run_cli(b"")
        doc = json.loads(out)
        self.assertEqual(rc, 2)
        self.assertEqual(doc["verdict"], cq.REFUSE)
        self.assertIn("INPUT_EMPTY", doc["reasons"])

    def test_cli_undecodable_json_refused(self):
        rc, out = self.run_cli(b"{not json")
        doc = json.loads(out)
        self.assertEqual(rc, 2)
        self.assertEqual(doc["verdict"], cq.REFUSE)
        self.assertIn("INPUT_UNDECODABLE", doc["reasons"])
        self.assertEqual(
            doc["provenance"]["envelope_sha256"],
            hashlib.sha256(b"{not json").hexdigest(),
        )

    def test_cli_invalid_utf8_refused(self):
        rc, out = self.run_cli(b"\xff\xfe")
        doc = json.loads(out)
        self.assertEqual(rc, 2)
        self.assertIn("INPUT_UNDECODABLE", doc["reasons"])

    def test_cli_input_too_large_refused(self):
        rc, out = self.run_cli(b" " * (cq.MAX_ENVELOPE + 1))
        doc = json.loads(out)
        self.assertEqual(rc, 2)
        self.assertIn("INPUT_TOO_LARGE", doc["reasons"])


if __name__ == "__main__":
    unittest.main()
