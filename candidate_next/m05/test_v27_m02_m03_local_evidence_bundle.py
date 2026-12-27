"""Tests for the M05 V27 local M02/M03 cross-module evidence bundle.

Covers the nominal acceptance (deterministic bundle mapping F01-F03 onto the
M02/M03 integration targets; missing and stale receipt checks recorded; the
five external channels explicitly unresolved) and the negative acceptance
(no product-qualification or external-evidence assertion without local
receipts; nothing touching authorization, grants or free-only missions is
admitted; malformed input fails closed). Zero skipped tests.
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_m03_local_evidence_bundle as bundle_module

AS_OF = 1_767_000_000
FRESH_SHA = "a1" * 32
STALE_SHA = "b2" * 32
MISSING_SHA = "c3" * 32  # referenced by a check, no receipt entry
FAIL_SHA = "d4" * 32

F01, F02, F03 = bundle_module.REQUIRED_FEATURES
TARGET_CHAT, TARGET_TESTS = bundle_module.REQUIRED_TARGETS
STALE = bundle_module.STALE_AFTER_SECONDS


def both_targets():
    return [
        {"target": TARGET_CHAT, "module": "M02"},
        {"target": TARGET_TESTS, "module": "M03"},
    ]


def feature(name, integrations=None, checks=None):
    entry = {"feature": name, "integrations": both_targets()
             if integrations is None else integrations}
    if checks is not None:
        entry["checks"] = checks
    return entry


def check(check_id, result="unknown", sha=None):
    entry = {"check_id": check_id, "result": result}
    if sha is not None:
        entry["receipt_sha256"] = sha
    return entry


def receipt(feat, check_id, result="pass", issued=None):
    return {
        "feature": feat,
        "check_id": check_id,
        "result": result,
        "issued": AS_OF - 60 if issued is None else issued,
    }


def make_bundle(features=None, receipts=None, external=None, as_of=AS_OF):
    bundle = {"as_of": as_of,
              "features": features if features is not None
              else [feature(F01), feature(F02), feature(F03)]}
    if receipts is not None:
        bundle["receipts"] = receipts
    if external is not None:
        bundle["external"] = external
    return bundle


def nominal_bundle():
    """One fresh pass (F01), one stale check (F02), one missing receipt (F03)."""
    return make_bundle(
        features=[
            feature(F01, checks=[check("f01-chat", "pass", FRESH_SHA)]),
            feature(F02, checks=[check("f02-queue", "unknown", STALE_SHA)]),
            feature(F03, checks=[check("f03-review", "unknown", MISSING_SHA)]),
        ],
        receipts={
            FRESH_SHA: receipt(F01, "f01-chat", "pass"),
            STALE_SHA: receipt(F02, "f02-queue", "pass", issued=AS_OF - STALE - 1),
        },
    )


class BuilderTestCase(unittest.TestCase):
    maxDiff = None

    def assert_refuses(self, bundle_input, reason):
        with self.assertRaises(bundle_module.Refusal) as caught:
            bundle_module.build(bundle_input)
        self.assertEqual(caught.exception.reason, reason)


class TestBundleShape(BuilderTestCase):
    def test_constants_match_controller_documents(self):
        self.assertEqual((F01, F02, F03),
                         ("PRODUCT:F01", "PRODUCT:F02", "PRODUCT:F03"))
        self.assertEqual((TARGET_CHAT, TARGET_TESTS),
                         ("deploy/conversation/chat.py",
                          "tests/integration/test_cross_module_qualification.py"))
        self.assertEqual(bundle_module.MODULES, ("M02", "M03"))
        self.assertEqual(set(bundle_module.EXTERNAL_CHANNELS),
                         {"safari", "iphone", "firefox_f24", "oracle", "qwen"})
        # Exact scope wording of the controller receipt.json.
        self.assertEqual(bundle_module.SCOPE,
                         "local input readiness, not product qualification")

    def test_nominal_bundle_maps_f01_f03_to_m02_m03_targets(self):
        built = bundle_module.build(nominal_bundle())
        document = built.document
        self.assertEqual(document["schema"], bundle_module.SCHEMA)
        self.assertEqual(document["scope"], bundle_module.SCOPE)
        self.assertEqual([f["feature"] for f in document["features"]],
                         [F01, F02, F03])
        for entry in document["features"]:
            targets = {i["target"] for i in entry["integrations"]}
            modules = {i["module"] for i in entry["integrations"]}
            self.assertEqual(targets, {TARGET_CHAT, TARGET_TESTS})
            self.assertEqual(modules, {"M02", "M03"})
        self.assertEqual(document["target_coverage"][TARGET_CHAT], [F01, F02, F03])
        self.assertEqual(document["target_coverage"][TARGET_TESTS], [F01, F02, F03])

    def test_product_qualification_never_asserted(self):
        document = bundle_module.build(nominal_bundle()).document
        self.assertEqual(document["product_qualification"], "not_asserted")
        self.assertNotIn(True, json.loads(
            bundle_module.build(nominal_bundle()).to_json()).values())

    def test_digest_is_sha256_of_canonical_document_without_digest(self):
        built = bundle_module.build(nominal_bundle())
        canonical = json.dumps(built.document, sort_keys=True,
                               separators=(",", ":"), ensure_ascii=False)
        self.assertEqual(built.digest,
                         hashlib.sha256(canonical.encode("utf-8")).hexdigest())
        exported = built.to_dict()
        self.assertEqual(exported["digest"], built.digest)
        without = {k: v for k, v in exported.items() if k != "digest"}
        self.assertEqual(
            hashlib.sha256(json.dumps(without, sort_keys=True,
                                      separators=(",", ":"),
                                      ensure_ascii=False).encode("utf-8")
                           ).hexdigest(),
            built.digest,
        )

    def test_equal_inputs_render_byte_identical_json(self):
        first = bundle_module.build(nominal_bundle())
        second = bundle_module.build(nominal_bundle())
        self.assertEqual(first.to_json(), second.to_json())
        self.assertEqual(first.digest, second.digest)

    def test_reordered_equivalent_input_renders_identically(self):
        reordered = {
            "receipts": {
                STALE_SHA: receipt(F02, "f02-queue", "pass", issued=AS_OF - STALE - 1),
                FRESH_SHA: receipt(F01, "f01-chat", "pass"),
            },
            "features": [
                feature(F03, list(reversed(both_targets())),
                        [check("f03-review", "unknown", MISSING_SHA)]),
                feature(F01, both_targets(),
                        [check("f01-chat", "pass", FRESH_SHA)]),
                feature(F02, both_targets(),
                        [check("f02-queue", "unknown", STALE_SHA)]),
            ],
            "as_of": AS_OF,
        }
        reference = bundle_module.build(nominal_bundle())
        variant = bundle_module.build(reordered)
        self.assertEqual(variant.to_json(), reference.to_json())
        self.assertEqual(variant.digest, reference.digest)

    def test_integration_ordering_is_canonical(self):
        built = bundle_module.build(make_bundle(features=[
            feature(F01, list(reversed(both_targets()))),
            feature(F02, both_targets()),
            feature(F03, both_targets()),
        ]))
        for entry in built.document["features"]:
            self.assertEqual([(i["module"], i["target"]) for i in entry["integrations"]],
                             sorted((i["module"], i["target"])
                                    for i in entry["integrations"]))

    def test_to_dict_and_to_json_are_detached_copies(self):
        built = bundle_module.build(nominal_bundle())
        exported = built.to_dict()
        exported["schema"] = "tampered"
        exported["features"].append({"feature": "PRODUCT:F09"})
        self.assertEqual(built.document["schema"], bundle_module.SCHEMA)
        self.assertEqual(len(built.document["features"]), 3)
        self.assertEqual(built.to_dict(), built.to_dict())
        parsed = json.loads(built.to_json())
        self.assertEqual(parsed["schema"], bundle_module.SCHEMA)

    def test_build_never_mutates_its_input(self):
        supplied = nominal_bundle()
        before = copy.deepcopy(supplied)
        bundle_module.build(supplied)
        self.assertEqual(supplied, before)


class TestReceiptGapRecording(BuilderTestCase):
    def test_counts_and_gap_lists_for_nominal_bundle(self):
        document = bundle_module.build(nominal_bundle()).document
        self.assertEqual(document["receipt_status_counts"],
                         {"ok": 1, "missing": 1, "stale": 1, "absent": 0})
        self.assertEqual(document["missing_receipt_checks"], [f"{F03}::f03-review"])
        self.assertEqual(document["stale_receipt_checks"], [f"{F02}::f02-queue"])
        self.assertEqual(document["unmatched_receipts"], [])

    def test_effective_status_never_becomes_verified_without_fresh_receipt(self):
        statuses = {
            entry["check_id"]: entry["status"]
            for entry in bundle_module.build(nominal_bundle()).document["features"][0]
            ["checks"]
        }
        self.assertEqual(statuses["f01-chat"], bundle_module.STATUS_VERIFIED_PASS)
        f02 = bundle_module.build(nominal_bundle()).document["features"][1]["checks"][0]
        f03 = bundle_module.build(nominal_bundle()).document["features"][2]["checks"][0]
        self.assertEqual(f02["status"], bundle_module.STATUS_UNVERIFIED)
        self.assertEqual(f02["receipt"], bundle_module.RECEIPT_STALE)
        self.assertEqual(f03["status"], bundle_module.STATUS_UNVERIFIED)
        self.assertEqual(f03["receipt"], bundle_module.RECEIPT_MISSING)

    def test_receipt_exactly_stale_after_seconds_is_still_fresh(self):
        built = bundle_module.build(make_bundle(
            features=[feature(F01, checks=[check("edge", "unknown", FRESH_SHA)]),
                      feature(F02), feature(F03)],
            receipts={FRESH_SHA: receipt(F01, "edge", "pass", issued=AS_OF - STALE)},
        ))
        self.assertEqual(built.document["stale_receipt_checks"], [])
        self.assertEqual(built.document["receipt_status_counts"]["ok"], 1)

    def test_receipt_one_second_past_the_limit_is_stale(self):
        built = bundle_module.build(make_bundle(
            features=[feature(F01, checks=[check("edge", "unknown", FRESH_SHA)]),
                      feature(F02), feature(F03)],
            receipts={FRESH_SHA: receipt(F01, "edge", "pass", issued=AS_OF - STALE - 1)},
        ))
        self.assertEqual(built.document["stale_receipt_checks"], [f"{F01}::edge"])
        self.assertEqual(built.document["receipt_status_counts"]["stale"], 1)

    def test_fail_without_receipt_is_absent_not_missing_and_fails(self):
        built = bundle_module.build(make_bundle(
            features=[feature(F01, checks=[check("boom", "fail")]),
                      feature(F02), feature(F03)],
        ))
        rendered = built.document["features"][0]["checks"][0]
        self.assertEqual(rendered["receipt"], bundle_module.RECEIPT_ABSENT)
        self.assertEqual(rendered["status"], bundle_module.STATUS_FAIL)
        self.assertNotIn(f"{F01}::boom", built.document["missing_receipt_checks"])
        self.assertEqual(built.document["receipt_status_counts"]["absent"], 1)

    def test_unknown_without_any_receipt_is_a_missing_receipt_check(self):
        built = bundle_module.build(make_bundle(
            features=[feature(F01, checks=[check("pending")]),
                      feature(F02), feature(F03)],
        ))
        self.assertEqual(built.document["missing_receipt_checks"], [f"{F01}::pending"])
        rendered = built.document["features"][0]["checks"][0]
        self.assertEqual(rendered["status"], bundle_module.STATUS_UNVERIFIED)

    def test_dangling_reference_is_missing_and_does_not_verify(self):
        built = bundle_module.build(make_bundle(
            features=[feature(F01, checks=[check("ghost", "unknown", MISSING_SHA)]),
                      feature(F02), feature(F03)],
        ))
        self.assertEqual(built.document["missing_receipt_checks"], [f"{F01}::ghost"])

    def test_unreferenced_receipt_is_reported_as_unmatched(self):
        built = bundle_module.build(make_bundle(
            features=[feature(F01), feature(F02), feature(F03)],
            receipts={FAIL_SHA: receipt(F03, "never-referenced", "fail")},
        ))
        self.assertEqual(built.document["unmatched_receipts"], [FAIL_SHA])

    def test_receipt_attached_to_the_wrong_check_is_invalid(self):
        self.assert_refuses(
            make_bundle(
                features=[feature(F01, checks=[check("f01-chat", "unknown", FRESH_SHA)]),
                          feature(F02), feature(F03)],
                receipts={FRESH_SHA: receipt(F02, "f01-chat")},
            ),
            bundle_module.INPUT_INVALID,
        )

    def test_pass_claim_needs_a_fresh_matching_pass_receipt(self):
        without_reference = make_bundle(
            features=[feature(F01, checks=[check("solo", "pass")]),
                      feature(F02), feature(F03)])
        self.assert_refuses(without_reference,
                            bundle_module.PASS_WITHOUT_RECEIPT_NOT_ADMITTED)
        dangling = make_bundle(
            features=[feature(F01, checks=[check("solo", "pass", MISSING_SHA)]),
                      feature(F02), feature(F03)])
        self.assert_refuses(dangling,
                            bundle_module.PASS_WITHOUT_RECEIPT_NOT_ADMITTED)
        fail_receipt = make_bundle(
            features=[feature(F01, checks=[check("solo", "pass", FRESH_SHA)]),
                      feature(F02), feature(F03)],
            receipts={FRESH_SHA: receipt(F01, "solo", "fail")})
        self.assert_refuses(fail_receipt,
                            bundle_module.PASS_WITHOUT_RECEIPT_NOT_ADMITTED)
        stale_receipt = make_bundle(
            features=[feature(F01, checks=[check("solo", "pass", FRESH_SHA)]),
                      feature(F02), feature(F03)],
            receipts={FRESH_SHA: receipt(F01, "solo", "pass", issued=AS_OF - STALE - 1)})
        self.assert_refuses(stale_receipt,
                            bundle_module.PASS_WITHOUT_RECEIPT_NOT_ADMITTED)

    def test_pass_with_receipt_exactly_at_stale_boundary_is_admitted(self):
        built = bundle_module.build(make_bundle(
            features=[feature(F01, checks=[check("edge", "pass", FRESH_SHA)]),
                      feature(F02), feature(F03)],
            receipts={FRESH_SHA: receipt(F01, "edge", "pass", issued=AS_OF - STALE)},
        ))
        rendered = built.document["features"][0]["checks"][0]
        self.assertEqual(rendered["status"], bundle_module.STATUS_VERIFIED_PASS)


class TestExternalChannelsUnresolved(BuilderTestCase):
    def test_all_five_channels_always_reported_unresolved(self):
        for supplied in (None, [], [{"channel": "safari"}, {"channel": "qwen"}]):
            kwargs = {} if supplied is None else {"external": supplied}
            document = bundle_module.build(
                make_bundle(**kwargs)).document["external"]
            self.assertEqual([e["channel"] for e in document],
                             list(bundle_module.EXTERNAL_CHANNELS))
            for entry in document:
                self.assertEqual(entry["status"],
                                 bundle_module.EXTERNAL_UNRESOLVED)
                self.assertIn("local receipt", entry["reason"])

    def test_channel_declaring_itself_unresolved_is_admitted(self):
        built = bundle_module.build(make_bundle(
            external=[{"channel": "oracle", "status": "unresolved"},
                      {"channel": "iphone", "status": None}]))
        rendered = {e["channel"]: e["status"] for e in built.document["external"]}
        self.assertTrue(all(s == "unresolved" for s in rendered.values()))

    def test_any_claim_of_resolved_external_evidence_is_refused(self):
        for claimed in ("verified", "resolved", "pass", "ok"):
            self.assert_refuses(
                make_bundle(external=[{"channel": "qwen", "status": claimed}]),
                bundle_module.EXTERNAL_EVIDENCE_NOT_ADMITTED,
            )

    def test_external_claim_refused_before_pass_receipt_check(self):
        self.assert_refuses(
            make_bundle(
                features=[feature(F01, checks=[check("solo", "pass")]),
                          feature(F02), feature(F03)],
                external=[{"channel": "safari", "status": "verified"}],
            ),
            bundle_module.EXTERNAL_EVIDENCE_NOT_ADMITTED,
        )


class TestNegativeAcceptance(BuilderTestCase):
    def test_qualification_keys_are_refused_at_every_level(self):
        for key in ("qualified", "qualification", "product_qualified",
                    "product_qualification", "assert_product_qualification"):
            self.assert_refuses(make_bundle(**{"receipts": {}}) | {key: True},
                                bundle_module.PRODUCT_QUALIFICATION_NOT_ADMITTED)
            inside = make_bundle(features=[feature(F01) | {key: True},
                                           feature(F02), feature(F03)])
            self.assert_refuses(inside,
                                bundle_module.PRODUCT_QUALIFICATION_NOT_ADMITTED)

    def test_qualification_flag_is_refused_even_when_false(self):
        self.assert_refuses(make_bundle() | {"qualified": False},
                            bundle_module.PRODUCT_QUALIFICATION_NOT_ADMITTED)

    def test_external_assertion_keys_are_refused(self):
        for key in ("external_verified", "external_resolved", "external_pass",
                    "remote_evidence_verified"):
            self.assert_refuses(make_bundle() | {key: True},
                                bundle_module.EXTERNAL_EVIDENCE_NOT_ADMITTED)

    def test_authorization_and_grant_keys_are_refused(self):
        for key in ("modify_authorization", "extend_authorization",
                    "modify_grants", "extend_grants", "widen_authorized_paths"):
            self.assert_refuses(make_bundle() | {key: True},
                                bundle_module.AUTHORIZATION_NOT_ADMITTED)

    def test_free_only_mission_keys_are_refused(self):
        for key in ("modify_free_only_missions", "convert_free_only_mission",
                    "extend_free_only_mission", "duplicate_free_only_mission"):
            self.assert_refuses(make_bundle() | {key: True},
                                bundle_module.FREE_ONLY_NOT_ADMITTED)

    def test_forbidden_key_inside_nested_entry_is_refused(self):
        self.assert_refuses(
            make_bundle(features=[feature(F01, checks=[
                check("c", "unknown") | {"modify_grants": True}]),
                feature(F02), feature(F03)]),
            bundle_module.AUTHORIZATION_NOT_ADMITTED,
        )
        self.assert_refuses(
            make_bundle(receipts={FRESH_SHA: receipt(F01, "c")
                                  | {"external_verified": True}}),
            bundle_module.EXTERNAL_EVIDENCE_NOT_ADMITTED,
        )

    def test_root_forbidden_key_wins_over_malformed_features(self):
        self.assert_refuses({"as_of": AS_OF, "features": "not-a-list",
                             "qualified": True},
                            bundle_module.PRODUCT_QUALIFICATION_NOT_ADMITTED)

    def test_forbidden_keys_are_reported_in_documented_order(self):
        # sorted scan: "modify_grants" precedes "qualified"
        self.assert_refuses(make_bundle() | {"qualified": True,
                                             "modify_grants": True},
                            bundle_module.AUTHORIZATION_NOT_ADMITTED)
        # sorted scan: "external_verified" precedes "qualified"
        self.assert_refuses(make_bundle() | {"qualified": True,
                                             "external_verified": True},
                            bundle_module.EXTERNAL_EVIDENCE_NOT_ADMITTED)

    def test_missing_required_feature_is_refused(self):
        self.assert_refuses(make_bundle(features=[feature(F01), feature(F02)]),
                            bundle_module.MISSING_FEATURE)

    def test_uncovered_target_is_refused(self):
        chat_only = [{"target": TARGET_CHAT, "module": "M02"}]
        self.assert_refuses(make_bundle(features=[
            feature(F01, copy.deepcopy(chat_only)),
            feature(F02, copy.deepcopy(chat_only)),
            feature(F03, copy.deepcopy(chat_only)),
        ]), bundle_module.MISSING_TARGET)

    def test_missing_feature_precedes_missing_target(self):
        chat_only = [{"target": TARGET_CHAT, "module": "M02"}]
        self.assert_refuses(make_bundle(features=[
            feature(F01, copy.deepcopy(chat_only)),
            feature(F02, copy.deepcopy(chat_only)),
        ]), bundle_module.MISSING_FEATURE)

    def test_missing_target_precedes_external_claim(self):
        chat_only = [{"target": TARGET_CHAT, "module": "M02"}]
        self.assert_refuses(make_bundle(
            features=[feature(F01, copy.deepcopy(chat_only)),
                      feature(F02, copy.deepcopy(chat_only)),
                      feature(F03, copy.deepcopy(chat_only))],
            external=[{"channel": "oracle", "status": "verified"}],
        ), bundle_module.MISSING_TARGET)


class TestInputValidation(BuilderTestCase):
    def test_bundle_level_malformations(self):
        for bad in (None, [], "bundle", 7,
                    {},                                   # no features, no as_of
                    {"as_of": AS_OF},                     # no features
                    {"features": [feature(F01), feature(F02), feature(F03)]},
                    make_bundle() | {"extra": 1},
                    make_bundle(features=[]),
                    make_bundle(as_of=-1),
                    make_bundle(as_of=True),
                    make_bundle(as_of="1767000000")):
            self.assert_refuses(bad, bundle_module.INPUT_INVALID)

    def test_as_of_zero_boundary_is_valid(self):
        built = bundle_module.build(make_bundle(as_of=0))
        self.assertEqual(built.document["as_of"], 0)
        self.assertEqual(built.document["receipt_status_counts"],
                         {"ok": 0, "missing": 0, "stale": 0, "absent": 0})

    def test_feature_level_malformations(self):
        for bad in (
            [feature("PRODUCT:F04"), feature(F02), feature(F03)],
            [feature("product:f01"), feature(F02), feature(F03)],
            [{"integrations": both_targets()}, feature(F02), feature(F03)],
            [feature(F01, []), feature(F02), feature(F03)],
            [feature(F01, integrations="chat.py"), feature(F02), feature(F03)],
            [feature(F01) | {"extra": 1}, feature(F02), feature(F03)],
            [feature(F01), feature(F01), feature(F02), feature(F03)],
            [feature(F01), feature(F02), feature(F03),
             feature("not-a-feature")],
        ):
            self.assert_refuses(make_bundle(features=bad),
                                bundle_module.INPUT_INVALID)

    def test_too_many_features(self):
        padded = [feature(F01), feature(F02), feature(F03)]
        padded += [feature(F01), feature(F02), feature(F03),
                   feature(F01), feature(F02), feature(F03)]
        self.assert_refuses(make_bundle(features=padded),
                            bundle_module.INPUT_INVALID)

    def test_integration_level_malformations(self):
        for bad in (
            [{"target": TARGET_CHAT}],
            [{"module": "M02"}],
            [{"target": "deploy/other.py", "module": "M02"}],
            [{"target": TARGET_CHAT, "module": "M04"}],
            [{"target": TARGET_CHAT, "module": "M02"},
             {"target": TARGET_CHAT, "module": "M02"}],
        ):
            self.assert_refuses(
                make_bundle(features=[feature(F01, bad), feature(F02),
                                      feature(F03)]),
                bundle_module.INPUT_INVALID,
            )

    def test_check_level_malformations(self):
        for bad in (
            [check("")],
            [check("-lead")],
            [check("has/slash")],
            [check("x" * 121)],
            [check("c", "PASS")],
            [check("c", True)],
            [check("c") | {"extra": 1}],
            [{"result": "unknown"}],
            [check("dup"), check("dup")],
            [check("c", sha="abc123")],
            [check("c", sha="A1" * 32)],
            [check("c", sha=FRESH_SHA[:-1])],
            [check("c", sha=123)],
        ):
            self.assert_refuses(
                make_bundle(features=[feature(F01, checks=bad), feature(F02),
                                      feature(F03)]),
                bundle_module.INPUT_INVALID,
            )

    def test_max_check_id_length_is_admitted(self):
        long_id = "x" * 120
        built = bundle_module.build(make_bundle(
            features=[feature(F01, checks=[check(long_id)]),
                      feature(F02), feature(F03)]))
        self.assertEqual(built.document["missing_receipt_checks"],
                         [f"{F01}::{long_id}"])

    def test_receipt_level_malformations(self):
        for key, raw in (
            ("not-a-sha", receipt(F01, "c")),
            (FRESH_SHA, receipt(F01, "c") | {"extra": 1}),
            (FRESH_SHA, receipt(F01, "c", result="unknown")),
            (FRESH_SHA, receipt("PRODUCT:F09", "c")),
            (FRESH_SHA, {"feature": F01, "check_id": "c", "result": "pass"}),
        ):
            self.assert_refuses(
                make_bundle(receipts={key: raw}),
                bundle_module.INPUT_INVALID,
            )

    def test_future_or_negative_issue_times_are_invalid(self):
        for issued in (AS_OF + 1, -1, True, "60"):
            self.assert_refuses(
                make_bundle(receipts={FRESH_SHA: receipt(F01, "c", issued=issued)}),
                bundle_module.INPUT_INVALID,
            )

    def test_too_many_receipts(self):
        flooded = {("%02x" % i) * 32: receipt(F01, "c%02d" % i)
                   for i in range(bundle_module.MAX_RECEIPTS + 1)}
        self.assert_refuses(make_bundle(receipts=flooded),
                            bundle_module.INPUT_INVALID)

    def test_external_level_malformations(self):
        for bad in (
            [{"channel": "edge"}],
            [{"channel": "safari"}, {"channel": "safari"}],
            [{"channel": "safari", "status": 5}],
            [{"channel": "safari", "extra": 1}],
            [{"status": "unresolved"}],
            [{"channel": channel} for channel in
             bundle_module.EXTERNAL_CHANNELS] + [{"channel": "safari"}],
            "safari",
        ):
            self.assert_refuses(make_bundle(external=bad),
                                bundle_module.INPUT_INVALID)

    def test_receipts_must_be_a_mapping(self):
        self.assert_refuses(make_bundle(receipts=[receipt(F01, "c")]),
                            bundle_module.INPUT_INVALID)


class TestDefaultInput(BuilderTestCase):
    def test_default_input_builds_and_is_pure_data(self):
        first = bundle_module.default_input(AS_OF)
        second = bundle_module.default_input(AS_OF)
        self.assertEqual(first, second)
        before = copy.deepcopy(first)
        built = bundle_module.build(first)
        self.assertEqual(first, before)
        document = built.document
        self.assertEqual(document["receipt_status_counts"],
                         {"ok": 1, "missing": 1, "stale": 1, "absent": 0})
        self.assertEqual(document["missing_receipt_checks"],
                         [f"{F03}::f03-proof-review"])
        self.assertEqual(document["stale_receipt_checks"],
                         [f"{F02}::f02-queue-replay"])
        self.assertEqual(document["unmatched_receipts"], [])

    def test_default_input_digest_is_stable(self):
        self.assertEqual(bundle_module.build(bundle_module.default_input(AS_OF)).digest,
                         bundle_module.build(bundle_module.default_input(AS_OF)).digest)

    def test_default_input_with_tiny_clock_refuses_negative_issue_times(self):
        self.assert_refuses(bundle_module.default_input(0),
                            bundle_module.INPUT_INVALID)


class TestSummaryRendering(BuilderTestCase):
    def test_summary_reports_gaps_and_external_channels(self):
        text = bundle_module.build(nominal_bundle()).summary()
        self.assertIn(bundle_module.SCHEMA, text)
        self.assertIn(bundle_module.SCOPE, text)
        self.assertIn("non affirmée", text)
        self.assertIn(f"{F03}::f03-review", text)
        self.assertIn(f"{F02}::f02-queue", text)
        for channel in bundle_module.EXTERNAL_CHANNELS:
            self.assertIn(channel, text)
        self.assertIn("aucune exécution ni qualification produit", text)

    def test_summary_omits_empty_gap_lines(self):
        text = bundle_module.build(make_bundle()).summary()
        self.assertNotIn("Receipts manquants", text)
        self.assertNotIn("Receipts périmés", text)


if __name__ == "__main__":
    unittest.main()
