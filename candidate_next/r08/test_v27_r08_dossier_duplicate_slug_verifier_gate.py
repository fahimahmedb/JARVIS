"""Acceptance tests for the R08 dossier duplicate-slug verifier gate.

Dimensions matching the SFD acceptance exactly:

* N1 nominal   -- the verifier validates ``source_refs``, ``integration_targets``
  and ``deps`` as lists of non-empty strings and a well-formed dossier is
  verified (PRODUCT:F01).
* N2 nominal   -- the controller verification caller stores a verified dossier
  exactly once, unchanged (PRODUCT:F01).
* X1 negative  -- a dossier with duplicate mission slugs fails with the explicit
  ``duplicate mission slug`` diagnostic (``DUPLICATE_MISSION_SLUG``) and the
  caller rejects it *before* storage (PRODUCT:F01).
* X2 negative  -- malformed ``source_refs`` or ``deps`` (and
  ``integration_targets``) fail the schema check instead of passing it
  (PRODUCT:F01).
* B  boundary  -- empty lists, single/maximum mission counts, slug shape and
  length bounds, exact root field set, control/padding rules, size limits.
* A  adversarial -- iterable traps (bare string, tuple, mapping), non-string and
  nested elements, case-alias slugs, hostile root values, oversized inputs,
  injected verifier/storage, no input mutation.

Interfaces are matched against the real repository (read-only): the reference
integration target ``controller/PREP-ARCH-EXP-73d76cd071c8/verification.json``
is inspected only if present, and its declared path is asserted either way.

Zero skips by design.  DEV_CANDIDATE_ONLY: local fixture tests, not product or
model qualification.  No network, no secrets, no production mutation.
"""

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_r08_dossier_duplicate_slug_verifier_gate as m  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
INTEGRATION_TARGET = (
    "controller/PREP-ARCH-EXP-73d76cd071c8/verification.json"
)

CRITERION = "V27-AI-R08-R08-DOSSIER-DUPLICATE-SLUG-23492fb1"
LONG_SLUG_OK = "a" + "b" * 126 + "c"  # 128 characters
LONG_SLUG_KO = "a" + "b" * 127 + "c"  # 129 characters


def dossier(**overrides):
    """A well-formed dossier; each override replaces one top-level field."""
    base = {
        "criterion_id": CRITERION,
        "missions": [
            {"slug": "m01-prep", "objective": "prepare the batch"},
            {"slug": "m02-prep"},
        ],
        "source_refs": ["PRODUCT:F01"],
        "integration_targets": [INTEGRATION_TARGET],
        "deps": ["sfd.json", "authorization.json"],
    }
    base.update(overrides)
    return base


def refs(*values):
    return list(values)


class RecordingStore:
    """Storage spy: records every call and returns a fake receipt."""

    def __init__(self, receipt=None):
        self.calls = []
        self.receipt = {"stored": True} if receipt is None else receipt

    def store(self, dossier):
        self.calls.append(dossier)
        return self.receipt


class ExplodingStore:
    """Storage that fails the test if the caller ever touches it."""

    def store(self, dossier):
        raise AssertionError("storage must not be touched for a rejected dossier")


class CallableStore:
    """Plain callable storage variant."""

    def __init__(self):
        self.calls = []

    def __call__(self, dossier):
        self.calls.append(dossier)
        return "callable-receipt"


class BareStore:
    """Neither callable nor ``store()``: the caller must refuse it."""

    untouched = True


class NominalAcceptanceTests(unittest.TestCase):
    """N1/N2: reference lists validated, duplicate slugs refused before storage."""

    def test_valid_dossier_is_verified(self):
        report = m.verify_dossier(dossier())
        self.assertTrue(report.ok)
        self.assertEqual(report.code, m.VERIFIED)
        self.assertEqual(report.duplicates, ())
        self.assertEqual(report.schema, m.SCHEMA)

    def test_verifier_validates_reference_lists_as_lists_of_non_empty_strings(self):
        for name in ("source_refs", "integration_targets", "deps"):
            with self.subTest(field=name):
                report = m.verify_dossier(dossier(**{name: refs("a", "b.b", "C-9")}))
                self.assertTrue(report.ok, report.detail)
                empty = m.verify_dossier(dossier(**{name: []}))
                self.assertTrue(empty.ok, empty.detail)

    def test_duplicate_mission_slugs_fail_with_explicit_diagnostic(self):
        report = m.verify_dossier(
            dossier(
                missions=[
                    {"slug": "alpha"},
                    {"slug": "beta"},
                    {"slug": "alpha"},
                ]
            )
        )
        self.assertFalse(report.ok)
        self.assertEqual(report.code, m.DUPLICATE_MISSION_SLUG)
        self.assertIn("duplicate mission slug", report.detail)
        self.assertIn("alpha", report.detail)
        self.assertIn("$.missions[0]", report.detail)
        self.assertIn("$.missions[2]", report.detail)
        self.assertEqual(report.duplicates, ("alpha",))

    def test_caller_stores_a_verified_dossier_exactly_once(self):
        store = RecordingStore(receipt={"id": 7})
        submitted = dossier()
        outcome = m.ControllerVerificationCaller(store).submit(submitted)
        self.assertTrue(outcome.stored)
        self.assertTrue(outcome.report.ok)
        self.assertEqual(outcome.report.code, m.VERIFIED)
        self.assertEqual(outcome.storage_result, {"id": 7})
        self.assertEqual(len(store.calls), 1)

    def test_caller_rejects_duplicate_slugs_before_storage(self):
        caller = m.ControllerVerificationCaller(ExplodingStore())
        bad = dossier(
            missions=[{"slug": "alpha"}, {"slug": "alpha"}],
        )
        with self.assertRaises(m.DossierRejected) as caught:
            caller.submit(bad)
        self.assertEqual(caught.exception.report.code, m.DUPLICATE_MISSION_SLUG)
        self.assertIn("duplicate mission slug", str(caught.exception))
        self.assertFalse(caught.exception.report.ok)

    def test_caller_rejects_malformed_source_refs_before_storage(self):
        store = RecordingStore()
        caller = m.ControllerVerificationCaller(store)
        with self.assertRaises(m.DossierRejected) as caught:
            caller.submit(dossier(source_refs="PRODUCT:F01"))
        self.assertEqual(caught.exception.report.code, m.MALFORMED_SOURCE_REFS)
        self.assertEqual(store.calls, [])

    def test_caller_rejects_malformed_deps_before_storage(self):
        store = RecordingStore()
        caller = m.ControllerVerificationCaller(store)
        with self.assertRaises(m.DossierRejected) as caught:
            caller.submit(dossier(deps={"sfd.json": True}))
        self.assertEqual(caught.exception.report.code, m.MALFORMED_DEPS)
        self.assertEqual(store.calls, [])

    def test_caller_rejects_malformed_integration_targets_before_storage(self):
        store = RecordingStore()
        caller = m.ControllerVerificationCaller(store)
        with self.assertRaises(m.DossierRejected) as caught:
            caller.submit(dossier(integration_targets=["ok", 3]))
        self.assertEqual(
            caught.exception.report.code, m.MALFORMED_INTEGRATION_TARGETS
        )
        self.assertEqual(store.calls, [])


class ReferenceListShapeTests(unittest.TestCase):
    """X2: a malformed reference list never passes the schema check."""

    FIELDS = ("source_refs", "integration_targets", "deps")
    CODES = {
        "source_refs": m.MALFORMED_SOURCE_REFS,
        "integration_targets": m.MALFORMED_INTEGRATION_TARGETS,
        "deps": m.MALFORMED_DEPS,
    }
    BAD_VALUES = (
        "abc",  # iterable trap: a bare string
        ("a",),  # tuple, not list
        frozenset({"a"}),  # set, not list
        {"a": 1},  # mapping (controller receipt deps shape)
        None,
        5,
        3.5,
        True,
        b"bytes",
        [""],  # empty element
        [" "],  # whitespace-only element
        ["a", ""],
        ["a", "  padded"],
        ["a", "padded  "],
        ["a", "with\ttab"],
        ["a", "with\nnewline"],
        ["a", "nul\x00inside"],
        ["a", 1],
        ["a", None],
        ["a", True],
        ["a", b"bytes"],
        ["a", ["nested"]],
        ["a", {"nested": "mapping"}],
    )

    def test_every_malformed_reference_list_fails_with_its_field_code(self):
        for name in self.FIELDS:
            for value in self.BAD_VALUES:
                with self.subTest(field=name, value=value):
                    report = m.verify_dossier(dossier(**{name: value}))
                    self.assertFalse(report.ok, f"{name}={value!r} passed")
                    self.assertEqual(report.code, self.CODES[name], report.detail)

    def test_reference_list_must_really_be_a_list(self):
        for name in self.FIELDS:
            with self.subTest(field=name):
                report = m.verify_dossier(dossier(**{name: "abc"}))
                self.assertFalse(report.ok)
                self.assertEqual(report.code, self.CODES[name])
                self.assertIn("must be a list of non-empty strings", report.detail)

    def test_list_element_diagnostics_name_the_offending_path(self):
        report = m.verify_dossier(dossier(deps=["ok", ""]))
        self.assertEqual(report.code, m.MALFORMED_DEPS)
        self.assertIn("$.deps[1]", report.detail)

    def test_controller_receipt_deps_mapping_shape_is_refused(self):
        report = m.verify_dossier(dossier(deps={}))
        self.assertFalse(report.ok)
        self.assertEqual(report.code, m.MALFORMED_DEPS)

    def test_reference_elements_may_carry_interior_spaces(self):
        report = m.verify_dossier(dossier(source_refs=["docs/with space/ref.txt"]))
        self.assertTrue(report.ok, report.detail)


class MissionSlugTests(unittest.TestCase):
    """Duplicate mission slugs and slug shape."""

    def test_unique_slugs_are_accepted(self):
        report = m.verify_dossier(
            dossier(missions=[{"slug": "a"}, {"slug": "b"}, {"slug": "a-b"}])
        )
        self.assertTrue(report.ok, report.detail)

    def test_triple_duplicate_is_reported_once(self):
        report = m.verify_dossier(
            dossier(
                missions=[
                    {"slug": "alpha"},
                    {"slug": "alpha"},
                    {"slug": "alpha"},
                ]
            )
        )
        self.assertEqual(report.code, m.DUPLICATE_MISSION_SLUG)
        self.assertEqual(report.duplicates, ("alpha",))
        self.assertIn("$.missions[1]", report.detail)

    def test_several_duplicate_groups_are_all_reported(self):
        report = m.verify_dossier(
            dossier(
                missions=[
                    {"slug": "a"},
                    {"slug": "b"},
                    {"slug": "a"},
                    {"slug": "b"},
                ]
            )
        )
        self.assertEqual(report.code, m.DUPLICATE_MISSION_SLUG)
        self.assertEqual(report.duplicates, ("a", "b"))
        self.assertIn("duplicate mission slug 'a'", report.detail)
        self.assertIn("duplicate mission slug 'b'", report.detail)

    def test_case_alias_slugs_are_duplicates(self):
        report = m.verify_dossier(dossier(missions=[{"slug": "M1"}, {"slug": "m1"}]))
        self.assertEqual(report.code, m.DUPLICATE_MISSION_SLUG)
        self.assertIn("case alias", report.detail)
        self.assertEqual(report.duplicates, ("M1",))

    def test_duplicate_detection_runs_before_the_other_schema_checks(self):
        broken = dossier(
            missions=[{"slug": "alpha"}, {"slug": "alpha"}],
            source_refs=["", ""],
            deps={"a": 1},
        )
        report = m.verify_dossier(broken)
        self.assertEqual(report.code, m.DUPLICATE_MISSION_SLUG)
        self.assertIn("duplicate mission slug", report.detail)

    def test_empty_mission_list_is_structurally_valid(self):
        report = m.verify_dossier(dossier(missions=[]))
        self.assertTrue(report.ok, report.detail)

    def test_single_mission_dossier_is_verified(self):
        report = m.verify_dossier(dossier(missions=[{"slug": "only"}]))
        self.assertTrue(report.ok, report.detail)

    def test_valid_slug_shapes(self):
        for slug in ("a", "0", "m01-prep", "a_b.c", "A1.x-9", LONG_SLUG_OK):
            with self.subTest(slug=slug):
                report = m.verify_dossier(dossier(missions=[{"slug": slug}]))
                self.assertTrue(report.ok, report.detail)

    def test_invalid_slug_shapes(self):
        for slug in (
            "",
            " ",
            " padded",
            "padded ",
            "has space",
            "has/slash",
            "has:colon",
            "-leading-separator",
            ".leading-separator",
            "_leading-separator",
            "trailing-separator-",
            "trailing-separator.",
            "unicode-\u00e9",
            "tab\there",
            "control\x00",
            "trailing-newline\n",
        ):
            with self.subTest(slug=slug):
                report = m.verify_dossier(dossier(missions=[{"slug": slug}]))
                self.assertFalse(report.ok, f"slug {slug!r} accepted")
                self.assertEqual(report.code, m.MALFORMED_MISSION_SLUG, report.detail)

    def test_non_string_slug_is_refused(self):
        for value in (None, 5, True, ["a"], {"slug": "a"}):
            with self.subTest(value=value):
                report = m.verify_dossier(dossier(missions=[{"slug": value}]))
                self.assertEqual(report.code, m.MALFORMED_MISSION_SLUG)

    def test_over_long_slug_hits_the_size_bound(self):
        report = m.verify_dossier(dossier(missions=[{"slug": LONG_SLUG_KO}]))
        self.assertEqual(report.code, m.LIMIT_EXCEEDED)
        self.assertIn("$.missions[0].slug", report.detail)


class MissionShapeTests(unittest.TestCase):
    """Mission entry shape: list of mappings with one validated slug."""

    def test_missions_must_be_a_list(self):
        for value in ({"slug": "a"}, ("slug",), "missions", None, 5, b"x"):
            with self.subTest(value=value):
                report = m.verify_dossier(dossier(missions=value))
                self.assertEqual(report.code, m.MALFORMED_MISSIONS)

    def test_mission_entry_must_be_a_mapping(self):
        for value in ("alpha", 5, None, ["alpha"], ("alpha",)):
            with self.subTest(value=value):
                report = m.verify_dossier(dossier(missions=[value]))
                self.assertEqual(report.code, m.MALFORMED_MISSIONS)
                self.assertIn("$.missions[0]", report.detail)

    def test_mission_entry_without_slug_is_refused(self):
        report = m.verify_dossier(dossier(missions=[{"objective": "no slug"}]))
        self.assertEqual(report.code, m.MALFORMED_MISSION_SLUG)
        self.assertIn("$.missions[0].slug", report.detail)

    def test_unknown_mission_field_is_refused(self):
        report = m.verify_dossier(dossier(missions=[{"slug": "a", "title": "x"}]))
        self.assertEqual(report.code, m.UNSUPPORTED_FIELD)
        self.assertIn("$.missions[0]", report.detail)
        self.assertIn("'title'", report.detail)

    def test_objective_must_be_clean_text_when_present(self):
        for value in (None, 5, "", " ", " padded", "tab\tinside", "a\x00b"):
            with self.subTest(value=value):
                report = m.verify_dossier(
                    dossier(missions=[{"slug": "a", "objective": value}])
                )
                self.assertFalse(report.ok)
                self.assertEqual(report.code, m.MALFORMED_MISSIONS, report.detail)

    def test_objective_size_bound(self):
        report = m.verify_dossier(
            dossier(missions=[{"slug": "a", "objective": "o" * 1025}])
        )
        self.assertEqual(report.code, m.LIMIT_EXCEEDED)
        self.assertIn("$.missions[0].objective", report.detail)

    def test_mission_count_bound(self):
        many = [{"slug": "m%03d" % index} for index in range(m.MAX_MISSIONS)]
        self.assertTrue(m.verify_dossier(dossier(missions=many)).ok)
        too_many = [{"slug": "m%03d" % index} for index in range(m.MAX_MISSIONS + 1)]
        report = m.verify_dossier(dossier(missions=too_many))
        self.assertEqual(report.code, m.LIMIT_EXCEEDED)
        self.assertIn("$.missions", report.detail)


class RootSchemaTests(unittest.TestCase):
    """Root type, exact field set and ``criterion_id`` shape."""

    def test_root_must_be_a_mapping(self):
        for value in (None, [], "dossier", 5, b"x", ("a",), object()):
            with self.subTest(value=value):
                report = m.verify_dossier(value)
                self.assertFalse(report.ok)
                self.assertEqual(report.code, m.MALFORMED_DOSSIER)

    def test_missing_required_field_is_refused(self):
        for name in m.DOSSIER_FIELDS:
            with self.subTest(field=name):
                payload = dossier()
                del payload[name]
                report = m.verify_dossier(payload)
                self.assertEqual(report.code, m.MISSING_FIELD)
                self.assertIn(name, report.detail)

    def test_unknown_root_field_is_refused(self):
        payload = dossier()
        payload["notes"] = "extra"
        report = m.verify_dossier(payload)
        self.assertEqual(report.code, m.UNSUPPORTED_FIELD)
        self.assertIn("'notes'", report.detail)

    def test_non_string_root_key_is_refused(self):
        payload = dossier()
        payload[5] = "extra"
        report = m.verify_dossier(payload)
        self.assertEqual(report.code, m.UNSUPPORTED_FIELD)

    def test_criterion_id_must_be_clean_text(self):
        for value in (None, 5, True, "", " ", " padded", "paded ", "a\x00b", "a\tb"):
            with self.subTest(value=value):
                report = m.verify_dossier(dossier(criterion_id=value))
                self.assertEqual(report.code, m.MALFORMED_CRITERION_ID)

    def test_criterion_id_size_bound(self):
        self.assertTrue(m.verify_dossier(dossier(criterion_id="c" * 1024)).ok)
        report = m.verify_dossier(dossier(criterion_id="c" * 1025))
        self.assertEqual(report.code, m.LIMIT_EXCEEDED)

    def test_reference_item_size_bound(self):
        self.assertTrue(m.verify_dossier(dossier(deps=["d" * 1024])).ok)
        report = m.verify_dossier(dossier(deps=["d" * 1025]))
        self.assertEqual(report.code, m.LIMIT_EXCEEDED)
        self.assertIn("$.deps[0]", report.detail)

    def test_reference_list_item_count_bound(self):
        many = ["ref-%03d" % index for index in range(m.MAX_LIST_ITEMS)]
        self.assertTrue(m.verify_dossier(dossier(source_refs=many)).ok)
        too_many = ["ref-%03d" % index for index in range(m.MAX_LIST_ITEMS + 1)]
        report = m.verify_dossier(dossier(source_refs=too_many))
        self.assertEqual(report.code, m.LIMIT_EXCEEDED)
        self.assertIn("$.source_refs", report.detail)

    def test_second_reference_list_item_count_bound(self):
        too_many = ["ref-%03d" % index for index in range(m.MAX_LIST_ITEMS + 1)]
        report = m.verify_dossier(dossier(integration_targets=too_many))
        self.assertEqual(report.code, m.LIMIT_EXCEEDED)


class CallerBehaviourTests(unittest.TestCase):
    """The controller verification caller: verify first, store only when verified."""

    def test_check_never_touches_storage(self):
        store = ExplodingStore()
        caller = m.ControllerVerificationCaller(store)
        report = caller.check(dossier(missions=[{"slug": "a"}, {"slug": "a"}]))
        self.assertEqual(report.code, m.DUPLICATE_MISSION_SLUG)

    def test_verification_runs_before_storage(self):
        trace = []

        def verifier(payload):
            trace.append("verify")
            return m.verify_dossier(payload)

        def storage(payload):
            trace.append("store")
            return "receipt"

        outcome = m.ControllerVerificationCaller(storage, verifier=verifier).submit(
            dossier()
        )
        self.assertEqual(trace, ["verify", "store"])
        self.assertEqual(outcome.storage_result, "receipt")

    def test_injected_verifier_can_reject_without_touching_storage(self):
        store = RecordingStore()

        def verifier(payload):
            return m.VerificationReport(
                ok=False,
                code=m.DUPLICATE_MISSION_SLUG,
                detail="duplicate mission slug 'x' at $.missions[0], $.missions[1]",
            )

        with self.assertRaises(m.DossierRejected):
            m.ControllerVerificationCaller(store, verifier=verifier).submit(dossier())
        self.assertEqual(store.calls, [])

    def test_callable_storage_is_supported(self):
        store = CallableStore()
        outcome = m.ControllerVerificationCaller(store).submit(dossier())
        self.assertTrue(outcome.stored)
        self.assertEqual(len(store.calls), 1)
        self.assertEqual(outcome.storage_result, "callable-receipt")

    def test_storage_without_store_surface_is_refused(self):
        with self.assertRaises(TypeError):
            m.ControllerVerificationCaller(BareStore()).submit(dossier())

    def test_verifier_without_verify_surface_is_refused(self):
        with self.assertRaises(TypeError):
            m.ControllerVerificationCaller(RecordingStore(), verifier=object()).submit(
                dossier()
            )

    def test_verifier_returning_the_wrong_type_is_refused(self):
        with self.assertRaises(TypeError):
            m.ControllerVerificationCaller(
                RecordingStore(), verifier=lambda payload: {"ok": True}
            ).submit(dossier())

    def test_submitted_dossier_is_stored_unchanged_and_unmutated(self):
        store = RecordingStore()
        submitted = dossier()
        snapshot = copy.deepcopy(submitted)
        m.ControllerVerificationCaller(store).submit(submitted)
        self.assertEqual(submitted, snapshot)
        self.assertIs(store.calls[0], submitted)

    def test_rejected_dossier_leaves_storage_empty(self):
        store = RecordingStore()
        caller = m.ControllerVerificationCaller(store)
        for payload in (
            dossier(missions=[{"slug": "a"}, {"slug": "a"}]),
            dossier(source_refs="abc"),
            dossier(deps=[""]),
            None,
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(m.DossierRejected):
                    caller.submit(payload)
        self.assertEqual(store.calls, [])

    def test_default_verifier_object_matches_the_function(self):
        report = m.DEFAULT_VERIFIER.verify(dossier())
        self.assertEqual(report, m.verify_dossier(dossier()))
        self.assertEqual(m.DEFAULT_VERIFIER.schema, m.SCHEMA)


class ReportContractTests(unittest.TestCase):
    """Report shape: stable codes, purity, explicit execution boundary."""

    def test_verification_is_pure_and_deterministic(self):
        payload = dossier()
        snapshot = copy.deepcopy(payload)
        first = m.verify_dossier(payload)
        second = m.verify_dossier(payload)
        self.assertEqual(first, second)
        self.assertEqual(payload, snapshot)

    def test_rejected_verification_is_pure_and_deterministic(self):
        payload = dossier(missions=[{"slug": "a"}, {"slug": "a"}])
        snapshot = copy.deepcopy(payload)
        first = m.verify_dossier(payload)
        second = m.verify_dossier(payload)
        self.assertEqual(first, second)
        self.assertEqual(payload, snapshot)

    def test_hostile_inputs_never_raise(self):
        hostile = (
            None,
            5,
            "dossier",
            [],
            b"bytes",
            object(),
            dossier(missions=[{"slug": {"nested": 1}}]),
            dossier(criterion_id=object()),
            dossier(source_refs=[object()]),
        )
        for payload in hostile:
            with self.subTest(payload=payload):
                report = m.verify_dossier(payload)
                self.assertIsInstance(report, m.VerificationReport)
                self.assertFalse(report.ok)

    def test_execution_boundary_is_never_claimed(self):
        reports = (
            m.verify_dossier(dossier()),
            m.verify_dossier(dossier(deps="bad")),
            m.verify_dossier(None),
        )
        for report in reports:
            with self.subTest(code=report.code):
                self.assertEqual(report.execution_status, m.NOT_EXECUTED)
                self.assertIs(report.execution_admitted, False)

    def test_outcome_execution_boundary_is_never_claimed(self):
        outcome = m.ControllerVerificationCaller(RecordingStore()).submit(dossier())
        self.assertEqual(outcome.execution_status, m.NOT_EXECUTED)
        self.assertIs(outcome.execution_admitted, False)

    def test_report_as_dict_is_serializable_and_complete(self):
        report = m.verify_dossier(
            dossier(missions=[{"slug": "a"}, {"slug": "a"}])
        )
        payload = report.as_dict()
        self.assertEqual(
            sorted(payload),
            [
                "code",
                "detail",
                "duplicates",
                "execution_admitted",
                "execution_status",
                "ok",
                "schema",
            ],
        )
        self.assertEqual(json.loads(json.dumps(payload))["code"], m.DUPLICATE_MISSION_SLUG)

    def test_accepted_report_detail_is_explicit(self):
        report = m.verify_dossier(dossier())
        self.assertIn("mission slugs unique", report.detail)


class RepoInterfaceTests(unittest.TestCase):
    """Read-only anchors tying the candidate to the real repository contract."""

    def test_source_refs_and_schema_constants(self):
        self.assertEqual(m.SOURCE_REFS, ("PRODUCT:F01",))
        self.assertEqual(
            m.SCHEMA, "v27.r08.dossier_duplicate_slug_verifier_gate.v1"
        )
        self.assertEqual(
            m.LIST_FIELDS, ("source_refs", "integration_targets", "deps")
        )
        self.assertEqual(
            m.DOSSIER_FIELDS,
            (
                "criterion_id",
                "missions",
                "source_refs",
                "integration_targets",
                "deps",
            ),
        )
        self.assertEqual(m.MISSION_FIELDS, ("slug", "objective"))
        self.assertEqual(
            m.LIST_FIELD_CODES,
            {
                "source_refs": m.MALFORMED_SOURCE_REFS,
                "integration_targets": m.MALFORMED_INTEGRATION_TARGETS,
                "deps": m.MALFORMED_DEPS,
            },
        )

    def test_public_surface_matches_the_acceptance_vocabulary(self):
        for name in (
            "verify_dossier",
            "DossierVerifier",
            "ControllerVerificationCaller",
            "DossierRejected",
            "VerificationReport",
            "SubmissionOutcome",
            "DUPLICATE_MISSION_SLUG",
        ):
            with self.subTest(name=name):
                self.assertTrue(hasattr(m, name), f"missing {name}")

    def test_reference_integration_target_declared_and_inspected_if_present(self):
        self.assertIn(INTEGRATION_TARGET, m.INTEGRATION_TARGETS)
        path = REPO_ROOT / INTEGRATION_TARGET
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            argv = data.get("argv")
            self.assertIsInstance(argv, list)
            for command in argv:
                self.assertIsInstance(command, list)
                for token in command:
                    self.assertIsInstance(token, str)
                    self.assertTrue(token)
        else:
            # Recorded, never treated as proof of absence in another revision.
            self.assertEqual(m.INTEGRATION_TARGETS, (INTEGRATION_TARGET,))

    def test_module_is_stdlib_only_without_network_or_process_surface(self):
        source = pathlib.Path(m.__file__).read_text(encoding="utf-8")
        for forbidden in (
            "import socket",
            "urllib",
            "import requests",
            "subprocess",
            "http.client",
            "ftplib",
            "pathlib",
            "tempfile",
            "import os",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, source)
        self.assertIn("import re", source)

    def test_this_test_file_contains_zero_skips(self):
        own_source = pathlib.Path(__file__).read_text(encoding="utf-8")
        forbidden_names = (
            "skip" + "Test",
            "skip" + "Unless",
            "skip" + "If",
            "@unittest." + "skip",
        )
        for forbidden in forbidden_names:
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, own_source)


if __name__ == "__main__":
    unittest.main()
