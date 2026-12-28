"""F11 journey tests: real broker + real brief compiler, provenance required.

No mocks replace the pair; the wiring spy only wraps the real functions to
prove they are actually called. No external I/O, no skips.
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import grounded_multitool_brief as brief_module
import journey_f11_1d582141f0 as journey
import v28_w2_doc_pipeline as broker_module

EPOCH = 1_766_000_000


def make_registry(revision=7, max_age=86400, max_len=64):
    return journey.build_registry(
        projects=["alpha-doc"], revision=revision,
        issued_at_epoch=EPOCH - 3600, max_age_seconds=max_age,
        allowed_types=["bigint", "varchar"],
        arity={"bigint": 0, "varchar": 1}, max_len=max_len)


def make_request(registry, now=EPOCH, evidence_age=60, pin_age=120):
    columns = [
        {"name": "id", "type": "bigint",
         "source_evidence": {"snapshot_sha256": "a" * 64,
                             "observed_at_epoch": now - evidence_age,
                             "observed_type": "bigint"}},
        {"name": "label", "type": "varchar(32)",
         "source_evidence": {"snapshot_sha256": "b" * 64,
                             "observed_at_epoch": now - evidence_age,
                             "observed_type": "varchar(32)"}},
    ]
    return {"schema": broker_module.REQUEST, "project": "alpha-doc",
            "table": {"name": "events", "columns": columns},
            "pin": {"sha256": registry["manifest_sha256"],
                    "revision": registry["revision"],
                    "observed_at_epoch": now - pin_age},
            "now_epoch": now}


class TestRealPairWiring(unittest.TestCase):
    """The journey must call the two real modules, not copies of them."""

    def test_modules_are_the_real_siblings(self):
        self.assertIs(journey.broker_module, broker_module)
        self.assertIs(journey.brief_module, brief_module)
        for module in (broker_module, brief_module):
            self.assertIn("candidate_next/m04", pathlib.Path(module.__file__).as_posix())

    def test_journey_calls_real_broker_and_real_compiler(self):
        calls = {"assess": 0, "compile": 0}
        real_assess, real_compile = broker_module.assess, brief_module.compile_brief

        def spy_assess(envelope):
            calls["assess"] += 1
            return real_assess(envelope)

        def spy_compile(request, evidence):
            calls["compile"] += 1
            return real_compile(request, evidence)

        broker_module.assess, brief_module.compile_brief = spy_assess, spy_compile
        try:
            result = journey.compile_documented_brief(make_request(make_registry()),
                                                      make_registry())
        finally:
            broker_module.assess, brief_module.compile_brief = real_assess, real_compile
        self.assertGreaterEqual(calls["assess"], 2)  # issue + adapter re-run
        self.assertEqual(calls["compile"], 1)
        self.assertEqual(result["brief"]["schema"], brief_module.OUTPUT)
        self.assertEqual(result["receipt"]["broker_output"], broker_module.OUTPUT)


class TestNominalJourney(unittest.TestCase):
    def setUp(self):
        self.registry = make_registry()
        self.request = make_request(self.registry)

    def test_receipt_binds_request_registry_and_revision(self):
        receipt = journey.issue_receipt(self.request, self.registry)
        self.assertEqual(len(receipt["receipt_sha256"]), 64)
        self.assertEqual(receipt["registry_revision"], self.registry["revision"])
        self.assertEqual(receipt["registry_manifest_sha256"],
                         self.registry["manifest_sha256"])
        self.assertEqual(receipt["request_sha256"],
                         broker_module.digest_value(self.request))
        payload = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
        self.assertEqual(receipt["receipt_sha256"], broker_module.digest_value(payload))

    def test_receipt_is_deterministic(self):
        first = journey.issue_receipt(self.request, self.registry)
        second = journey.issue_receipt(self.request, self.registry)
        self.assertEqual(first, second)

    def test_receipt_binds_registry_revision(self):
        other = make_registry(revision=8)
        other_request = make_request(other)
        first = journey.issue_receipt(self.request, self.registry)
        second = journey.issue_receipt(other_request, other)
        self.assertNotEqual(first["receipt_sha256"], second["receipt_sha256"])
        self.assertEqual(second["registry_revision"], 8)

    def test_receipt_binds_registry_content(self):
        # Same revision, different registry content: manifest digest must move.
        other = make_registry(max_len=32)
        same = make_registry(revision=7, max_len=64)
        self.assertNotEqual(other["manifest_sha256"], same["manifest_sha256"])
        first = journey.issue_receipt(make_request(same), same)
        second = journey.issue_receipt(make_request(other), other)
        self.assertNotEqual(first["registry_manifest_sha256"],
                            second["registry_manifest_sha256"])
        self.assertNotEqual(first["receipt_sha256"], second["receipt_sha256"])

    def test_full_journey_final_output_and_traceable_steps(self):
        result = journey.compile_documented_brief(self.request, self.registry)
        brief, receipt, evidence = result["brief"], result["receipt"], result["evidence"]
        self.assertTrue(result["accepted"])
        self.assertEqual(brief["sufficiency"]["decision"], "BRIEF_USABLE")
        self.assertTrue(brief["sufficiency"]["met"])
        self.assertEqual(brief["refusals"], [])
        self.assertEqual([row["state"] for row in brief["coverage"]],
                         [brief_module.COVERED, brief_module.COVERED])
        # Step 1 evidence: every brief claim cites the broker receipt.
        self.assertEqual(len(brief["claims"]), 2)
        for claim in brief["claims"]:
            self.assertEqual(claim["citation"]["receipt_sha256"],
                             receipt["receipt_sha256"])
        # Step 2 evidence: the compiler pins each declared quote by digest.
        for claim, source_claim in zip(brief["claims"], evidence[0]["claims"]):
            self.assertEqual(claim["citation"]["quote_sha256"],
                             brief_module.digest(source_claim["citation"]["quote"]
                                                 .encode("utf-8")))
        self.assertEqual(brief["sources"][0]["tool"], "F11")
        self.assertEqual(brief["sources"][0]["receipt_sha256"],
                         receipt["receipt_sha256"])

    def test_adapter_emits_real_compiler_admissible_evidence(self):
        receipt = journey.issue_receipt(self.request, self.registry)
        evidence = journey.to_brief_evidence(receipt, self.request, self.registry)
        # The real compiler's own parser must accept the adapter output.
        parsed = brief_module.parse_evidence(evidence)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["tool"], "F11")
        self.assertEqual(parsed[0]["status"], "ADMITTED")
        self.assertEqual(parsed[0]["receipt_sha256"], receipt["receipt_sha256"])


class TestProvenanceRefused(unittest.TestCase):
    """A present hash is not provenance: the adapter re-derives the receipt."""

    def setUp(self):
        self.registry = make_registry()
        self.request = make_request(self.registry)
        self.receipt = journey.issue_receipt(self.request, self.registry)

    def test_bare_receipt_sha_without_origin_refused(self):
        with self.assertRaises(journey.Refusal):
            journey.to_brief_evidence({"receipt_sha256": self.receipt["receipt_sha256"]},
                                      self.request, self.registry)

    def test_fabricated_self_consistent_receipt_refused(self):
        # Attacker builds a payload and computes its true digest: the sha is
        # internally valid but no broker run issued it -> origin refusal.
        payload = {"schema": journey.RECEIPT, "project": "alpha-doc",
                   "table": "events", "registry_revision": 7,
                   "registry_manifest_sha256": self.registry["manifest_sha256"],
                   "request_sha256": broker_module.digest_value(self.request),
                   "broker_output": broker_module.OUTPUT,
                   "columns": [{"name": "id", "canonical_type": "bigint",
                                "type_sha256": broker_module.digest_str("bigint"),
                                "snapshot_sha256": "a" * 64}]}
        forged = dict(payload)
        forged["receipt_sha256"] = broker_module.digest_value(payload)
        with self.assertRaises(journey.Refusal):
            journey.to_brief_evidence(forged, self.request, self.registry)

    def test_plausible_random_receipt_sha_refused(self):
        tampered = dict(self.receipt)
        tampered["receipt_sha256"] = "f" * 64
        with self.assertRaises(journey.Refusal) as caught:
            journey.to_brief_evidence(tampered, self.request, self.registry)
        self.assertIn("RECEIPT_DIGEST_INVALID", str(caught.exception))

    def test_tampered_column_type_recomputing_sha_refused(self):
        tampered = dict(self.receipt)
        tampered["columns"] = [dict(row) for row in self.receipt["columns"]]
        tampered["columns"][0]["canonical_type"] = "varchar(64)"
        payload = {k: v for k, v in tampered.items() if k != "receipt_sha256"}
        tampered["receipt_sha256"] = broker_module.digest_value(payload)
        with self.assertRaises(journey.Refusal) as caught:
            journey.to_brief_evidence(tampered, self.request, self.registry)
        self.assertIn("RECEIPT_ORIGIN_UNPROVEN", str(caught.exception))

    def test_stale_receipt_for_newer_registry_refused(self):
        newer = make_registry(revision=8)
        newer_request = make_request(newer)
        with self.assertRaises(journey.Refusal) as caught:
            journey.to_brief_evidence(self.receipt, newer_request, newer)
        self.assertIn("RECEIPT_ORIGIN_UNPROVEN", str(caught.exception))

    def test_receipt_for_other_project_refused(self):
        other = journey.build_registry(
            projects=["beta-doc"], revision=7, issued_at_epoch=EPOCH - 3600,
            max_age_seconds=86400, allowed_types=["bigint", "varchar"],
            arity={"bigint": 0, "varchar": 1}, max_len=64)
        other_request = make_request(other)
        other_request["project"] = "beta-doc"
        with self.assertRaises(journey.Refusal):
            journey.to_brief_evidence(self.receipt, other_request, other)

    def test_non_dict_receipt_refused(self):
        for hostile in (None, "x" * 64, [], self.receipt["receipt_sha256"]):
            with self.assertRaises(journey.Refusal):
                journey.to_brief_evidence(hostile, self.request, self.registry)


class TestBoundaryFailures(unittest.TestCase):
    """The stated F11 failure at the boundary: no GRANT, no downstream brief."""

    def test_stale_snapshot_evidence_refused_with_reason(self):
        registry = make_registry()
        request = make_request(registry, evidence_age=86401)
        decision = broker_module.assess({"request": request, "registry": registry})
        self.assertEqual(decision["decision"], broker_module.UNKNOWN)
        self.assertIn("SNAPSHOT_EVIDENCE_STALE", decision["reasons"])
        with self.assertRaises(journey.Refusal) as caught:
            journey.issue_receipt(request, registry)
        self.assertIn("SNAPSHOT_EVIDENCE_STALE", str(caught.exception))

    def test_absent_snapshot_evidence_never_grants(self):
        registry = make_registry()
        request = make_request(registry)
        request["table"]["columns"][0]["source_evidence"] = None
        with self.assertRaises(journey.Refusal) as caught:
            journey.issue_receipt(request, registry)
        self.assertIn("SNAPSHOT_EVIDENCE_ABSENT", str(caught.exception))

    def test_stale_sha_pin_refused(self):
        registry = make_registry()
        request = make_request(registry, pin_age=86401)
        with self.assertRaises(journey.Refusal) as caught:
            journey.issue_receipt(request, registry)
        self.assertIn("STALE_SHA_PIN", str(caught.exception))

    def test_future_pin_refused(self):
        registry = make_registry()
        request = make_request(registry, pin_age=-10)
        with self.assertRaises(journey.Refusal) as caught:
            journey.issue_receipt(request, registry)
        self.assertIn("PIN_FROM_FUTURE", str(caught.exception))

    def test_pin_revision_mismatch_refused(self):
        registry = make_registry()
        request = make_request(registry)
        request["pin"]["revision"] = registry["revision"] + 1
        with self.assertRaises(journey.Refusal) as caught:
            journey.issue_receipt(request, registry)
        self.assertIn("PIN_REVISION_MISMATCH", str(caught.exception))

    def test_pin_digest_mismatch_refused(self):
        registry = make_registry()
        request = make_request(registry)
        request["pin"]["sha256"] = "e" * 64
        with self.assertRaises(journey.Refusal) as caught:
            journey.issue_receipt(request, registry)
        self.assertIn("PIN_DIGEST_MISMATCH", str(caught.exception))

    def test_project_scope_mismatch_refused(self):
        registry = make_registry()
        request = make_request(registry)
        request["project"] = "beta-doc"
        with self.assertRaises(journey.Refusal) as caught:
            journey.issue_receipt(request, registry)
        self.assertIn("PROJECT_SCOPE_MISMATCH", str(caught.exception))

    def test_tampered_registry_manifest_refused(self):
        registry = make_registry()
        request = make_request(registry)
        registry["max_len"] = 12  # content changed under the pinned manifest
        with self.assertRaises(journey.Refusal) as caught:
            journey.issue_receipt(request, registry)
        self.assertIn("REGISTRY_DIGEST_MISMATCH", str(caught.exception))


class TestNoPartialSuccess(unittest.TestCase):
    def test_mixed_fresh_and_stale_columns_refuses_whole_journey(self):
        registry = make_registry()
        request = make_request(registry)
        request["table"]["columns"][1]["source_evidence"]["observed_at_epoch"] = \
            request["now_epoch"] - 86401
        decision = broker_module.assess({"request": request, "registry": registry})
        self.assertEqual(decision["decision"], broker_module.UNKNOWN)

        # The brief compiler must never even be reached with half-evidence.
        real_compile = brief_module.compile_brief

        def tripwire(request_, evidence_):
            raise AssertionError("brief compiler reached without provenance")

        brief_module.compile_brief = tripwire
        try:
            with self.assertRaises(journey.Refusal):
                journey.compile_documented_brief(request, registry)
            with self.assertRaises(journey.Refusal):
                journey.to_brief_evidence(
                    journey.issue_receipt(make_request(make_registry()),
                                          make_registry()),
                    request, registry)
        finally:
            brief_module.compile_brief = real_compile

    def test_type_drift_refused_whole_envelope(self):
        registry = make_registry()
        request = make_request(registry)
        request["table"]["columns"][0]["source_evidence"]["observed_type"] = "varchar(8)"
        with self.assertRaises(journey.Refusal) as caught:
            journey.compile_documented_brief(request, registry)
        self.assertIn("TYPE_DRIFT", str(caught.exception))


class TestMalformedEmptyStaleInputs(unittest.TestCase):
    def test_empty_and_malformed_envelopes_never_imply_success(self):
        registry = make_registry()
        request = make_request(registry)
        hostiles = [
            ({}, {}),
            (request, {}),
            ({}, registry),
            (None, registry),
            (request, None),
            ([], []),
            ("request", "registry"),
        ]
        for hostile_request, hostile_registry in hostiles:
            with self.assertRaises(journey.Refusal):
                journey.issue_receipt(hostile_request, hostile_registry)
            with self.assertRaises(journey.Refusal):
                journey.compile_documented_brief(hostile_request, hostile_registry)

    def test_malformed_request_fields_refused(self):
        registry = make_registry()
        mutations = [
            lambda r: r.pop("now_epoch"),
            lambda r: r.update(schema="doc-input/v1"),
            lambda r: r.update(project="Alpha-Doc"),
            lambda r: r["table"].update(name="Events"),
            lambda r: r["table"].update(columns=[]),
            lambda r: r["pin"].update(revision=0),
            lambda r: r["table"]["columns"][0].update(type="VARCHAR(10)"),
            lambda r: r["table"]["columns"][0].update(type="bigint(20)"),
            lambda r: r["table"]["columns"].append(
                {"name": "id", "type": "bigint", "source_evidence": None}),
        ]
        for mutate in mutations:
            mutated = broker_module.json.loads(
                broker_module.canonical({"request": make_request(registry),
                                         "registry": registry}))["request"]
            mutate(mutated)
            with self.assertRaises(journey.Refusal):
                journey.issue_receipt(mutated, registry)

    def test_malformed_registry_refused(self):
        broken = make_registry()
        broken["revision"] = 0
        with self.assertRaises(journey.Refusal):
            journey.issue_receipt(make_request(make_registry()), broken)
        broken = make_registry()
        broken["schema"] = "registry/v1"
        with self.assertRaises(journey.Refusal):
            journey.issue_receipt(make_request(make_registry()), broken)

    def test_invalid_mission_refused_before_broker(self):
        registry = make_registry()
        request = make_request(registry)
        for mission in ("", "F11", "f11_broker", None, "x" * 40):
            with self.assertRaises(journey.Refusal):
                journey.compile_documented_brief(request, registry, mission=mission)

    def test_stale_receipt_never_compiles_a_brief(self):
        receipt = journey.issue_receipt(make_request(make_registry()), make_registry())
        newer = make_registry(revision=8)
        # A fresh self-consistent run yields a different, revision-bound receipt;
        # the older one is still not usable against the newer registry revision.
        fresh = journey.issue_receipt(make_request(newer), newer)
        self.assertNotEqual(receipt["receipt_sha256"], fresh["receipt_sha256"])
        with self.assertRaises(journey.Refusal):
            journey.to_brief_evidence(receipt, make_request(newer), newer)


if __name__ == "__main__":
    unittest.main()
