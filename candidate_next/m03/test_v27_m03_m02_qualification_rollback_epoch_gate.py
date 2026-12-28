"""Tests for the M02/M03 qualification receipt bound to the M01 rollback epoch.

Acceptance mapping (PRODUCT:F19, strict_audit tier):

* Nominal -- ``handle_turn`` refuses a qualification receipt whose rollback
  epoch is older than the current M01 rollback manifest epoch
  (``RefusalOfStaleEpochTests``), the refusal receipt records both observed
  interfaces (M02 grounding qualification SHA, M03 qualification receipt
  epoch) plus the M01 rollback epoch (same class), and a qualified M02/M03
  integration at the current rollback epoch still succeeds and emits exactly
  one receipt (``NominalQualifiedIntegrationTests``).
* Negative -- a receipt with matching M02/M03 SHAs but a stale M01 rollback
  epoch is never accepted (``AdversarialAndTamperTests``: the assertion fails
  if integration proceeds), a missing rollback epoch is refused and never
  defaulted to the current epoch (``MissingRollbackEpochTests``), and the
  stale-epoch regression fails against the pre-change baseline and passes
  against the gated caller (``RegressionBaselineTests``).
* Boundary -- epoch 0, one-behind, one-ahead, far offsets and malformed epoch
  types without any coercion (``RollbackEpochBoundaryTests``).

All fixtures are local and deterministic.  No test is skipped; the production
module is never imported or mutated and no external service is contacted.
"""

from __future__ import annotations

import ast
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m03_m02_qualification_rollback_epoch_gate as gate  # noqa: E402

CID = "1" * 32
TID = "2" * 32
TID_B = "3" * 32
QUESTION = "Quel est l'état de la qualification M02/M03 ?"
OTHER_QUESTION = "Quel est le nouvel état après repli M01 ?"

M02_SHA = "a" * 64
M03_SHA = "b" * 64
OTHER_M02_SHA = "c" * 64
OTHER_M03_SHA = "d" * 64

EPOCH = 7
STALE_EPOCH = 6
AHEAD_EPOCH = 8

HERE = pathlib.Path(__file__).resolve().parent
MODULE_PATH = HERE / "v27_m03_m02_qualification_rollback_epoch_gate.py"
TEST_PATH = HERE / "test_v27_m03_m02_qualification_rollback_epoch_gate.py"
REPO_ROOT = HERE.parent.parent


# ------------------------------------------------------------- fixtures ----
_UNSET = object()


def turn(**changes):
    value = {"cid": CID, "tid": TID, "question": QUESTION}
    value.update(changes)
    return value


def receipt(rollback_epoch=EPOCH, m02=M02_SHA, m03=M03_SHA):
    return gate.issue_m02_m03_qualification_receipt(
        m02_grounding_qualification_sha256=m02,
        m03_qualification_sha256=m03,
        rollback_epoch=rollback_epoch,
    )


def current_receipt():
    return receipt(rollback_epoch=EPOCH)


def stale_receipt():
    return receipt(rollback_epoch=STALE_EPOCH)


def missing_epoch_receipt():
    """A correctly re-signed receipt that carries no rollback epoch at all."""
    value = {
        key: value
        for key, value in current_receipt().items()
        if key != "rollback_epoch"
    }
    value["receipt_sha256"] = gate.qualification_receipt_digest(value)
    return value


def reforged(receipt_value, **changes):
    """Apply changes and recompute only the digest (not the epoch truth)."""
    value = dict(receipt_value, **changes)
    value["receipt_sha256"] = gate.qualification_receipt_digest(value)
    return value


def tampered(receipt_value, **changes):
    """Apply changes without re-signing: a post-hoc content tamper."""
    return dict(receipt_value, **changes)


def resigned_helper(*keys):
    """Drop fields from the nominal receipt and re-sign the remainder."""
    value = {
        key: item
        for key, item in current_receipt().items()
        if key not in keys
    }
    value["receipt_sha256"] = gate.qualification_receipt_digest(value)
    return value


def manifest(epoch=EPOCH):
    return gate.make_m01_rollback_manifest(epoch)


def broken_manifest(**changes):
    value = dict(manifest(), **changes)
    return value


def make_caller():
    return gate.QualificationRollbackEpochCaller()


def call(
    caller,
    *,
    turn_value=_UNSET,
    receipt_value=_UNSET,
    manifest_value=_UNSET,
    expected_m02=M02_SHA,
    expected_m03=M03_SHA,
):
    return caller.handle_turn(
        turn() if turn_value is _UNSET else turn_value,
        receipt() if receipt_value is _UNSET else receipt_value,
        manifest() if manifest_value is _UNSET else manifest_value,
        expected_m02_grounding_qualification_sha256=expected_m02,
        expected_m03_qualification_sha256=expected_m03,
    )


def call_baseline(*, turn_value=_UNSET, receipt_value=_UNSET):
    return gate.NaiveInterfaceShaCaller().handle_turn(
        turn() if turn_value is _UNSET else turn_value,
        receipt() if receipt_value is _UNSET else receipt_value,
        expected_m02_grounding_qualification_sha256=M02_SHA,
        expected_m03_qualification_sha256=M03_SHA,
    )


def probe(*, turn_value=_UNSET, receipt_value=_UNSET, manifest_value=_UNSET):
    return gate.stale_epoch_regression_probe(
        turn() if turn_value is _UNSET else turn_value,
        receipt() if receipt_value is _UNSET else receipt_value,
        manifest() if manifest_value is _UNSET else manifest_value,
        expected_m02_grounding_qualification_sha256=M02_SHA,
        expected_m03_qualification_sha256=M03_SHA,
    )


def binding(receipt_value=_UNSET, *, epoch=EPOCH):
    return gate.evaluate_rollback_epoch_binding(
        receipt() if receipt_value is _UNSET else receipt_value,
        current_rollback_epoch=epoch,
        expected_m02_grounding_qualification_sha256=M02_SHA,
        expected_m03_qualification_sha256=M03_SHA,
    )


# ------------------------------------------------- module shape / purity ---
class ModuleShapeTests(unittest.TestCase):
    """Structural proof: stable surface, stdlib-only, no shadowing."""

    OWNED_BASENAMES = (
        "v27_m03_m02_qualification_rollback_epoch_gate.py",
        "test_v27_m03_m02_qualification_rollback_epoch_gate.py",
    )

    @classmethod
    def setUpClass(cls):
        with open(MODULE_PATH, "r", encoding="utf-8") as handle:
            cls.tree = ast.parse(handle.read(), filename=str(MODULE_PATH))

    def _imported_roots(self):
        roots = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                roots.add(node.module.split(".")[0])
        return roots

    def test_source_refs_point_at_f19(self):
        self.assertEqual(gate.SOURCE_REFS, ("PRODUCT:F19",))

    def test_schemas_are_distinct_and_stable(self):
        schemas = {
            gate.M01_MANIFEST_SCHEMA,
            gate.QUALIFICATION_RECEIPT_SCHEMA,
            gate.INTEGRATION_RECEIPT_SCHEMA,
            gate.DECISION_SCHEMA,
            gate.REGRESSION_PROBE_SCHEMA,
        }
        self.assertEqual(len(schemas), 5)
        self.assertTrue(all(isinstance(s, str) and s for s in schemas))

    def test_decision_records_both_observed_interfaces_and_m01_epoch(self):
        self.assertLessEqual(
            {
                "observed_m02_grounding_qualification_sha256",
                "observed_m03_qualification_receipt_epoch",
                "m01_rollback_epoch",
            },
            gate.DECISION_FIELDS,
        )

    def test_module_imports_only_stdlib(self):
        roots = self._imported_roots()
        self.assertTrue(roots)
        self.assertEqual(roots - set(sys.stdlib_module_names), set())

    def test_no_shell_network_or_state_service_imports(self):
        forbidden_roots = {
            "subprocess", "socket", "ssl", "urllib", "http", "ftplib",
            "smtplib", "telnetlib", "multiprocessing", "ctypes", "asyncio",
            "shelve", "sqlite3", "dbm", "tkinter", "importlib",
        }
        self.assertEqual(self._imported_roots() & forbidden_roots, set())

    def test_no_dynamic_execution_or_process_apis_called(self):
        forbidden_calls = {"eval", "exec", "compile", "__import__", "open"}
        forbidden_attrs = {
            "system", "popen", "execv", "execve", "execvp", "execvpe",
            "spawnl", "spawnle", "spawnv", "fork", "forkpty", "kill",
            "killpg", "remove", "unlink", "mkdir", "write_text",
        }
        for node in ast.walk(self.tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Name):
                self.assertNotIn(func.id, forbidden_calls, ast.dump(node))
            elif isinstance(func, ast.Attribute):
                self.assertNotIn(func.attr, forbidden_attrs, ast.dump(node))

    def test_module_names_shadow_no_existing_repo_file(self):
        hits = []
        for current, dirs, files in os.walk(REPO_ROOT):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
            for name in files:
                if name in self.OWNED_BASENAMES:
                    hits.append(os.path.join(current, name))
        self.assertEqual(
            sorted(os.path.abspath(hit) for hit in hits),
            sorted([str(MODULE_PATH), str(TEST_PATH)]),
        )


# --------------------------------------------------- M01 rollback manifest --
class M01RollbackManifestTests(unittest.TestCase):
    """The current epoch is read strictly; nothing is ever defaulted."""

    def test_current_epoch_roundtrip(self):
        for epoch in (0, 1, EPOCH, 10**9):
            self.assertEqual(
                gate.current_m01_rollback_epoch(manifest(epoch)), epoch
            )

    def test_epoch_zero_manifest_is_valid(self):
        self.assertEqual(gate.current_m01_rollback_epoch(manifest(0)), 0)

    def test_manifest_missing_epoch_is_refused_not_defaulted(self):
        value = {
            "schema": gate.M01_MANIFEST_SCHEMA,
            "manifest_sha256": gate.manifest_digest(EPOCH),
        }
        self.assertIsNone(gate.current_m01_rollback_epoch(value))
        decision = call(
            make_caller(), receipt_value=current_receipt(), manifest_value=value
        )
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertFalse(decision["accepted"])
        self.assertIsNone(decision["m01_rollback_epoch"])
        self.assertIsNone(decision["integration_receipt"])

    def test_manifest_tampered_epoch_fails_closed(self):
        value = broken_manifest(rollback_epoch=STALE_EPOCH)
        self.assertIsNone(gate.current_m01_rollback_epoch(value))
        decision = call(
            make_caller(), receipt_value=current_receipt(), manifest_value=value
        )
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertEqual(
            decision["reason"], gate.REASON_MANIFEST_DIGEST_MISMATCH
        )

    def test_manifest_shape_and_schema_failures(self):
        cases = [
            None,
            42,
            "manifest",
            [],
            {},
            broken_manifest(extra="field"),
            broken_manifest(schema="OTHER/1"),
            {"schema": gate.M01_MANIFEST_SCHEMA, "rollback_epoch": EPOCH},
            broken_manifest(manifest_sha256="not-hex"),
            broken_manifest(manifest_sha256=gate.manifest_digest(STALE_EPOCH)),
        ]
        for value in cases:
            with self.subTest(value=value):
                self.assertIsNone(gate.current_m01_rollback_epoch(value))

    def test_manifest_epoch_type_failures(self):
        for epoch in (True, False, "7", 7.0, -1, None):
            with self.subTest(epoch=epoch):
                value = broken_manifest(rollback_epoch=epoch)
                self.assertIsNone(gate.current_m01_rollback_epoch(value))

    def test_manifest_reasons_are_precise(self):
        missing = {
            "schema": gate.M01_MANIFEST_SCHEMA,
            "manifest_sha256": gate.manifest_digest(EPOCH),
        }
        self.assertEqual(
            gate._manifest_reason(missing),
            gate.REASON_MISSING_M01_ROLLBACK_EPOCH,
        )
        self.assertEqual(
            gate._manifest_reason(broken_manifest(rollback_epoch="7")),
            gate.REASON_INVALID_M01_ROLLBACK_EPOCH,
        )
        self.assertEqual(
            gate._manifest_reason(broken_manifest(rollback_epoch=STALE_EPOCH)),
            gate.REASON_MANIFEST_DIGEST_MISMATCH,
        )
        self.assertEqual(
            gate._manifest_reason(broken_manifest(schema="OTHER/1")),
            gate.REASON_MANIFEST_INVALID,
        )

    def test_manifest_builder_rejects_invalid_epochs(self):
        for epoch in (True, False, "7", 7.0, -1, None):
            with self.subTest(epoch=epoch):
                with self.assertRaises(ValueError):
                    gate.make_m01_rollback_manifest(epoch)


# ------------------------------------------- qualification receipt fixture --
class QualificationReceiptFixtureTests(unittest.TestCase):
    """The receipt builder is deterministic and digest-bound."""

    def test_issue_receipt_is_deterministic(self):
        first = current_receipt()
        second = current_receipt()
        self.assertEqual(first, second)
        self.assertRegex(first["receipt_sha256"], r"^[a-f0-9]{64}$")

    def test_issue_receipt_binds_epoch_and_interfaces(self):
        value = current_receipt()
        self.assertEqual(value["schema"], gate.QUALIFICATION_RECEIPT_SCHEMA)
        self.assertEqual(
            value["m02_grounding_qualification_sha256"], M02_SHA
        )
        self.assertEqual(value["m03_qualification_sha256"], M03_SHA)
        self.assertEqual(value["rollback_epoch"], EPOCH)

    def test_receipt_digest_excludes_only_its_own_field(self):
        value = current_receipt()
        content = {
            key: item
            for key, item in value.items()
            if key != "receipt_sha256"
        }
        self.assertEqual(
            gate.qualification_receipt_digest(content),
            value["receipt_sha256"],
        )

    def test_builder_rejects_bad_args(self):
        bad_hashes = ["A" * 64, "a" * 63, "z" * 64, "", None, 123]
        for bad in bad_hashes:
            with self.subTest(m02=bad):
                with self.assertRaises(ValueError):
                    gate.issue_m02_m03_qualification_receipt(
                        m02_grounding_qualification_sha256=bad,
                        m03_qualification_sha256=M03_SHA,
                        rollback_epoch=EPOCH,
                    )
            with self.subTest(m03=bad):
                with self.assertRaises(ValueError):
                    gate.issue_m02_m03_qualification_receipt(
                        m02_grounding_qualification_sha256=M02_SHA,
                        m03_qualification_sha256=bad,
                        rollback_epoch=EPOCH,
                    )
        for bad_epoch in (True, False, "7", 7.0, -1, None):
            with self.subTest(epoch=bad_epoch):
                with self.assertRaises(ValueError):
                    gate.issue_m02_m03_qualification_receipt(
                        m02_grounding_qualification_sha256=M02_SHA,
                        m03_qualification_sha256=M03_SHA,
                        rollback_epoch=bad_epoch,
                    )

    def test_epoch_zero_receipt_is_valid(self):
        value = receipt(rollback_epoch=0)
        self.assertEqual(value["rollback_epoch"], 0)
        self.assertEqual(
            gate.qualification_receipt_digest(
                {k: v for k, v in value.items() if k != "receipt_sha256"}
            ),
            value["receipt_sha256"],
        )


# ----------------------------------------------- nominal qualified flow ----
class NominalQualifiedIntegrationTests(unittest.TestCase):
    """Qualified integration at the current rollback epoch still succeeds."""

    def test_qualified_integration_succeeds_and_emits_one_receipt(self):
        caller = make_caller()
        decision = call(caller, receipt_value=current_receipt())

        self.assertEqual(decision["schema"], gate.DECISION_SCHEMA)
        self.assertEqual(decision["source_refs"], ["PRODUCT:F19"])
        self.assertEqual(decision["verdict"], gate.ACCEPTED)
        self.assertTrue(decision["accepted"])
        self.assertFalse(decision["refused"])
        self.assertEqual(decision["reason"], gate.REASON_NONE)
        self.assertEqual(decision["cid"], CID)
        self.assertEqual(decision["tid"], TID)
        self.assertEqual(decision["m01_rollback_epoch"], EPOCH)

        integration = decision["integration_receipt"]
        self.assertIsNotNone(integration)
        self.assertEqual(set(integration), gate.INTEGRATION_FIELDS)
        self.assertEqual(integration["schema"], gate.INTEGRATION_RECEIPT_SCHEMA)
        self.assertEqual(integration["cid"], CID)
        self.assertEqual(integration["tid"], TID)
        self.assertEqual(
            integration["question_sha256"], gate.question_sha256(QUESTION)
        )
        self.assertEqual(
            integration["m02_grounding_qualification_sha256"], M02_SHA
        )
        self.assertEqual(integration["m03_qualification_sha256"], M03_SHA)
        self.assertEqual(integration["rollback_epoch"], EPOCH)
        self.assertEqual(
            integration["qualification_receipt_sha256"],
            current_receipt()["receipt_sha256"],
        )
        self.assertEqual(
            integration["receipt_sha256"],
            gate.integration_receipt_digest(
                {
                    key: value
                    for key, value in integration.items()
                    if key != "receipt_sha256"
                }
            ),
        )

        self.assertEqual(caller.integration_count, 1)
        self.assertEqual(caller.integration_receipts, (integration,))

    def test_lost_ack_resend_is_acknowledged_without_second_receipt(self):
        caller = make_caller()
        first = call(caller, receipt_value=current_receipt())
        second = call(caller, receipt_value=current_receipt())
        self.assertEqual(first, second)
        self.assertEqual(caller.integration_count, 1)

    def test_resend_ack_survives_returned_decision_mutation(self):
        caller = make_caller()
        first = call(caller, receipt_value=current_receipt())
        first["reason"] = "MUTATED-IN-PLACE"
        first["integration_receipt"]["tid"] = "MUTATED"
        second = call(caller, receipt_value=current_receipt())
        self.assertEqual(second["reason"], gate.REASON_NONE)
        self.assertEqual(second["integration_receipt"]["tid"], TID)
        self.assertEqual(caller.integration_count, 1)

    def test_decision_shape_and_digest_are_verifiable(self):
        decision = call(make_caller(), receipt_value=current_receipt())
        self.assertEqual(set(decision), gate.DECISION_FIELDS)
        self.assertEqual(
            gate.decision_digest(decision), decision["decision_sha256"]
        )

    def test_stateless_evaluate_handle_turn_matches_first_admission(self):
        caller = make_caller()
        from_caller = call(caller, receipt_value=current_receipt())
        from_function = gate.evaluate_handle_turn(
            turn(),
            current_receipt(),
            manifest(),
            expected_m02_grounding_qualification_sha256=M02_SHA,
            expected_m03_qualification_sha256=M03_SHA,
        )
        self.assertEqual(from_caller, from_function)
        self.assertEqual(caller.integration_count, 1)


# ------------------------------------------------- refusal of stale epoch ---
class RefusalOfStaleEpochTests(unittest.TestCase):
    """The rollback gate: stale receipts are refused, with observed facts."""

    def test_stale_epoch_receipt_is_refused_and_emits_nothing(self):
        caller = make_caller()
        decision = call(caller, receipt_value=stale_receipt())

        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertFalse(decision["accepted"])
        self.assertTrue(decision["refused"])
        self.assertEqual(
            decision["reason"], gate.REASON_STALE_ROLLBACK_EPOCH
        )
        self.assertIsNone(decision["integration_receipt"])
        self.assertEqual(caller.integration_count, 0)
        self.assertEqual(caller.integration_receipts, ())

    def test_refusal_receipt_records_both_observed_interfaces_plus_m01(self):
        stale = stale_receipt()
        decision = call(make_caller(), receipt_value=stale)

        self.assertEqual(
            decision["observed_m02_grounding_qualification_sha256"], M02_SHA
        )
        self.assertEqual(decision["observed_m03_qualification_sha256"], M03_SHA)
        self.assertEqual(
            decision["observed_m03_qualification_receipt_epoch"], STALE_EPOCH
        )
        self.assertEqual(
            decision["observed_qualification_receipt_sha256"],
            stale["receipt_sha256"],
        )
        self.assertEqual(decision["m01_rollback_epoch"], EPOCH)
        self.assertEqual(
            gate.decision_digest(decision), decision["decision_sha256"]
        )

    def test_refusal_keeps_cid_and_tid_identified(self):
        decision = call(make_caller(), receipt_value=stale_receipt())
        self.assertEqual(decision["cid"], CID)
        self.assertEqual(decision["tid"], TID)

    def test_new_rollback_makes_previous_qualification_stale_for_new_turns(self):
        caller = make_caller()
        bumped = manifest(EPOCH + 1)
        decision = call(
            caller,
            turn_value=turn(tid=TID_B),
            receipt_value=current_receipt(),
            manifest_value=bumped,
        )
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertEqual(
            decision["reason"], gate.REASON_STALE_ROLLBACK_EPOCH
        )
        self.assertEqual(decision["m01_rollback_epoch"], EPOCH + 1)
        self.assertEqual(caller.integration_count, 0)

    def test_requalification_at_new_epoch_admits_new_turns_again(self):
        caller = make_caller()
        bumped = manifest(EPOCH + 1)
        decision = call(
            caller,
            turn_value=turn(tid=TID_B),
            receipt_value=receipt(rollback_epoch=EPOCH + 1),
            manifest_value=bumped,
        )
        self.assertEqual(decision["verdict"], gate.ACCEPTED)
        self.assertEqual(decision["integration_receipt"]["rollback_epoch"], EPOCH + 1)
        self.assertEqual(caller.integration_count, 1)

    def test_refusals_leave_ledger_untouched_then_admission_works(self):
        caller = make_caller()
        self.assertEqual(
            call(caller, receipt_value=stale_receipt())["verdict"], gate.REFUSED
        )
        self.assertEqual(
            call(
                caller, receipt_value=receipt(m02=OTHER_M02_SHA)
            )["verdict"],
            gate.REFUSED,
        )
        self.assertEqual(
            call(caller, turn_value=turn(question=" "))["verdict"], gate.REFUSED
        )
        self.assertEqual(caller.integration_count, 0)
        decision = call(caller, receipt_value=current_receipt())
        self.assertEqual(decision["verdict"], gate.ACCEPTED)
        self.assertEqual(caller.integration_count, 1)


# ---------------------------------------------------- epoch boundary tests --
class RollbackEpochBoundaryTests(unittest.TestCase):
    """Equality binds; every offset or type drift refuses without coercion."""

    def test_epoch_zero_binding_accepts(self):
        caller = make_caller()
        decision = call(
            caller,
            receipt_value=receipt(rollback_epoch=0),
            manifest_value=manifest(0),
        )
        self.assertEqual(decision["verdict"], gate.ACCEPTED)
        self.assertEqual(decision["m01_rollback_epoch"], 0)
        self.assertEqual(decision["integration_receipt"]["rollback_epoch"], 0)

    def test_one_epoch_behind_is_refused(self):
        decision = call(
            make_caller(), receipt_value=receipt(rollback_epoch=EPOCH - 1)
        )
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertEqual(
            decision["reason"], gate.REASON_STALE_ROLLBACK_EPOCH
        )

    def test_one_epoch_ahead_is_refused(self):
        decision = call(
            make_caller(), receipt_value=receipt(rollback_epoch=AHEAD_EPOCH)
        )
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertEqual(
            decision["reason"], gate.REASON_ROLLBACK_EPOCH_AHEAD
        )
        self.assertIsNone(decision["integration_receipt"])

    def test_far_stale_epoch_is_refused(self):
        # 100 epochs behind: stale, never wrapped or defaulted to current.
        decision = call(
            make_caller(),
            receipt_value=receipt(rollback_epoch=100),
            manifest_value=manifest(200),
        )
        self.assertEqual(
            decision["reason"], gate.REASON_STALE_ROLLBACK_EPOCH
        )
        self.assertEqual(decision["m01_rollback_epoch"], 200)

    def test_huge_epoch_ahead_is_refused(self):
        decision = call(
            make_caller(),
            receipt_value=receipt(rollback_epoch=EPOCH + 10**9),
        )
        self.assertEqual(
            decision["reason"], gate.REASON_ROLLBACK_EPOCH_AHEAD
        )

    def test_epoch_types_are_refused_without_coercion(self):
        for bogus in ("7", 7.0, True, False, None):
            with self.subTest(epoch=bogus):
                caller = make_caller()
                value = reforged(current_receipt(), rollback_epoch=bogus)
                decision = call(caller, receipt_value=value)
                self.assertEqual(decision["verdict"], gate.REFUSED)
                self.assertEqual(
                    decision["reason"], gate.REASON_INVALID_ROLLBACK_EPOCH
                )
                self.assertIsNone(decision["integration_receipt"])
                self.assertEqual(caller.integration_count, 0)

    def test_binding_core_matches_caller_on_boundaries(self):
        self.assertEqual(binding(epoch=EPOCH)["verdict"], gate.ACCEPTED)
        self.assertEqual(
            binding(receipt_value=stale_receipt(), epoch=EPOCH)["verdict"],
            gate.REFUSED,
        )
        self.assertEqual(
            binding(receipt_value=receipt(rollback_epoch=AHEAD_EPOCH), epoch=EPOCH)[
                "verdict"
            ],
            gate.REFUSED,
        )
        self.assertEqual(binding(epoch=0)["verdict"], gate.REFUSED)
        self.assertEqual(
            binding(receipt_value=receipt(rollback_epoch=0), epoch=0)["verdict"],
            gate.ACCEPTED,
        )


# ------------------------------------------- missing rollback epoch (neg) ---
class MissingRollbackEpochTests(unittest.TestCase):
    """A missing epoch is refused, never defaulted to the current epoch."""

    def test_missing_epoch_is_refused_not_defaulted_to_current(self):
        caller = make_caller()
        decision = call(caller, receipt_value=missing_epoch_receipt())

        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertFalse(decision["accepted"])
        self.assertEqual(
            decision["reason"], gate.REASON_MISSING_ROLLBACK_EPOCH
        )
        self.assertIsNone(decision["integration_receipt"])
        self.assertEqual(caller.integration_count, 0)
        # The current epoch was known and still was not used as a default.
        self.assertEqual(decision["m01_rollback_epoch"], EPOCH)

    def test_same_content_with_explicit_epoch_is_accepted(self):
        caller = make_caller()
        refused = call(caller, receipt_value=missing_epoch_receipt())
        self.assertEqual(refused["verdict"], gate.REFUSED)
        accepted = call(
            caller,
            turn_value=turn(tid=TID_B),
            receipt_value=reforged(missing_epoch_receipt(), rollback_epoch=EPOCH),
        )
        self.assertEqual(accepted["verdict"], gate.ACCEPTED)
        self.assertEqual(caller.integration_count, 1)

    def test_binding_core_refuses_missing_epoch_directly(self):
        decision = binding(receipt_value=missing_epoch_receipt(), epoch=EPOCH)
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertEqual(
            decision["reason"], gate.REASON_MISSING_ROLLBACK_EPOCH
        )
        self.assertEqual(decision["m01_rollback_epoch"], EPOCH)

    def test_missing_epoch_without_resigning_is_refused_as_tamper(self):
        value = {
            key: item
            for key, item in current_receipt().items()
            if key != "rollback_epoch"
        }
        decision = call(make_caller(), receipt_value=value)
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertEqual(
            decision["reason"], gate.REASON_RECEIPT_DIGEST_MISMATCH
        )
        self.assertIsNone(decision["integration_receipt"])


# ------------------------------------------- adversarial and tamper tests ---
class AdversarialAndTamperTests(unittest.TestCase):
    """Fail-closed on every mismatch; the ledger never moves on refusal."""

    def test_matching_shas_with_stale_epoch_must_not_be_accepted(self):
        stale_with_matching_shas = receipt(
            rollback_epoch=STALE_EPOCH, m02=M02_SHA, m03=M03_SHA
        )
        self.assertEqual(stale_with_matching_shas["m02_grounding_qualification_sha256"], M02_SHA)
        self.assertEqual(stale_with_matching_shas["m03_qualification_sha256"], M03_SHA)

        caller = make_caller()
        decision = call(caller, receipt_value=stale_with_matching_shas)

        # If integration proceeded this test fails on every assertion below.
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertNotEqual(decision["verdict"], gate.ACCEPTED)
        self.assertFalse(decision["accepted"])
        self.assertEqual(
            decision["reason"], gate.REASON_STALE_ROLLBACK_EPOCH
        )
        self.assertIsNone(decision["integration_receipt"])
        self.assertEqual(caller.integration_count, 0)
        self.assertEqual(caller.integration_receipts, ())

    def test_resigned_tampered_epoch_does_not_bypass_the_gate(self):
        value = reforged(current_receipt(), rollback_epoch=STALE_EPOCH)
        self.assertEqual(
            value["receipt_sha256"], gate.qualification_receipt_digest(value)
        )
        decision = call(make_caller(), receipt_value=value)
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertEqual(
            decision["reason"], gate.REASON_STALE_ROLLBACK_EPOCH
        )

    def test_unsigned_tamper_is_refused_on_digest(self):
        value = tampered(
            current_receipt(), m02_grounding_qualification_sha256=OTHER_M02_SHA
        )
        decision = call(make_caller(), receipt_value=value)
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertEqual(
            decision["reason"], gate.REASON_RECEIPT_DIGEST_MISMATCH
        )

    def test_m02_sha_mismatch_is_refused(self):
        caller = make_caller()
        value = receipt(rollback_epoch=EPOCH, m02=OTHER_M02_SHA)
        decision = call(caller, receipt_value=value)
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertEqual(
            decision["reason"], gate.REASON_M02_INTERFACE_MISMATCH
        )
        self.assertEqual(
            decision["observed_m02_grounding_qualification_sha256"],
            OTHER_M02_SHA,
        )
        self.assertEqual(caller.integration_count, 0)

    def test_m03_sha_mismatch_is_refused(self):
        value = receipt(rollback_epoch=EPOCH, m03=OTHER_M03_SHA)
        decision = call(make_caller(), receipt_value=value)
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertEqual(
            decision["reason"], gate.REASON_M03_INTERFACE_MISMATCH
        )
        self.assertEqual(
            decision["observed_m03_qualification_sha256"], OTHER_M03_SHA
        )

    def test_malformed_receipts_fail_closed(self):
        cases = {
            "none": None,
            "int": 7,
            "str": "receipt",
            "list": [],
            "empty": {},
            "missing-m02": resigned_helper("m02_grounding_qualification_sha256"),
            "missing-m03": resigned_helper("m03_qualification_sha256"),
            "missing-digest": {
                key: item
                for key, item in current_receipt().items()
                if key != "receipt_sha256"
            },
            "extra-field": reforged(current_receipt(), extra="field"),
            "wrong-schema": reforged(current_receipt(), schema="OTHER/1"),
            "uppercase-sha": reforged(
                current_receipt(), m02_grounding_qualification_sha256=M02_SHA.upper()
            ),
            "short-sha": reforged(
                current_receipt(), m03_qualification_sha256=M03_SHA[:63]
            ),
            "non-hex-sha": tampered(current_receipt(), receipt_sha256="z" * 64),
        }
        for name, value in cases.items():
            with self.subTest(case=name):
                caller = make_caller()
                decision = call(caller, receipt_value=value)
                self.assertEqual(decision["verdict"], gate.REFUSED)
                self.assertEqual(
                    decision["reason"], gate.REASON_RECEIPT_INVALID
                )
                self.assertIsNone(decision["integration_receipt"])
                self.assertEqual(caller.integration_count, 0)

    def test_invalid_turns_fail_closed(self):
        cases = {
            "missing-tid": turn(tid=None),
            "short-cid": turn(cid=CID[:31]),
            "uppercase-cid": turn(cid=("a" * 32).upper()),
            "empty-question": turn(question=""),
            "blank-question": turn(question="   "),
            "non-str-question": turn(question=123),
            "extra-field": turn(extra="field"),
            "none-turn": None,
            "int-turn": 7,
            "list-turn": [],
        }
        for name, value in cases.items():
            with self.subTest(case=name):
                caller = make_caller()
                decision = call(caller, turn_value=value)
                self.assertEqual(decision["verdict"], gate.REFUSED)
                self.assertEqual(decision["reason"], gate.REASON_TURN_INVALID)
                self.assertIsNone(decision["integration_receipt"])
                self.assertEqual(caller.integration_count, 0)

    def test_oversized_question_is_refused_at_6001_bytes(self):
        oversized = "é" * 3001  # 6002 UTF-8 bytes
        decision = call(make_caller(), turn_value=turn(question=oversized))
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertEqual(decision["reason"], gate.REASON_TURN_INVALID)

    def test_question_of_exactly_6000_bytes_is_admitted(self):
        exact = "é" * 3000  # exactly 6000 UTF-8 bytes
        caller = make_caller()
        decision = call(caller, turn_value=turn(question=exact))
        self.assertEqual(decision["verdict"], gate.ACCEPTED)
        self.assertEqual(
            decision["integration_receipt"]["question_sha256"],
            gate.question_sha256(exact),
        )

    def test_turn_refusal_still_records_observed_interfaces(self):
        decision = call(make_caller(), turn_value=turn(question=" "))
        self.assertEqual(decision["reason"], gate.REASON_TURN_INVALID)
        self.assertEqual(
            decision["observed_m02_grounding_qualification_sha256"], M02_SHA
        )
        self.assertEqual(
            decision["observed_m03_qualification_receipt_epoch"], EPOCH
        )

    def test_invalid_caller_interfaces_fail_closed(self):
        for bad in (None, "", "A" * 64, "a" * 63, 7):
            with self.subTest(expected_m02=bad):
                caller = make_caller()
                decision = call(
                    caller,
                    receipt_value=current_receipt(),
                    expected_m02=bad,
                )
                self.assertEqual(decision["verdict"], gate.REFUSED)
                self.assertEqual(
                    decision["reason"], gate.REASON_CALLER_INTERFACE_INVALID
                )
                self.assertIsNone(decision["integration_receipt"])
                self.assertEqual(caller.integration_count, 0)

    def test_binding_core_fails_closed_on_bad_current_epoch(self):
        decision = binding(epoch=None)
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertEqual(
            decision["reason"], gate.REASON_INVALID_M01_ROLLBACK_EPOCH
        )
        self.assertIsNone(decision["m01_rollback_epoch"])

    def test_replay_conflict_preserves_original_receipt(self):
        caller = make_caller()
        first = call(caller, receipt_value=current_receipt())
        self.assertEqual(first["verdict"], gate.ACCEPTED)

        conflict = call(
            caller,
            turn_value=turn(question=OTHER_QUESTION),
            receipt_value=current_receipt(),
        )
        self.assertEqual(conflict["verdict"], gate.REFUSED)
        self.assertEqual(
            conflict["reason"], gate.REASON_TURN_REPLAY_CONFLICT
        )
        self.assertIsNone(conflict["integration_receipt"])
        self.assertEqual(caller.integration_count, 1)
        self.assertEqual(
            caller.integration_receipts[0]["question_sha256"],
            gate.question_sha256(QUESTION),
        )

    def test_replay_conflict_on_resend_with_different_receipt(self):
        caller = make_caller()
        first = call(caller, receipt_value=current_receipt())
        self.assertEqual(first["verdict"], gate.ACCEPTED)
        conflict = call(
            caller,
            receipt_value=reforged(
                current_receipt(), m03_qualification_sha256=OTHER_M03_SHA
            ),
        )
        self.assertEqual(conflict["verdict"], gate.REFUSED)
        self.assertEqual(
            conflict["reason"], gate.REASON_TURN_REPLAY_CONFLICT
        )
        self.assertEqual(caller.integration_count, 1)

    def test_resend_after_rollback_is_conflict_not_second_admission(self):
        caller = make_caller()
        first = call(caller, receipt_value=current_receipt())
        self.assertEqual(first["verdict"], gate.ACCEPTED)

        # Same turn, same receipt, but the M01 rollback manifest moved on.
        conflict = call(
            caller, receipt_value=current_receipt(), manifest_value=manifest(EPOCH + 1)
        )
        self.assertEqual(conflict["verdict"], gate.REFUSED)
        self.assertEqual(
            conflict["reason"], gate.REASON_TURN_REPLAY_CONFLICT
        )
        self.assertEqual(conflict["m01_rollback_epoch"], EPOCH + 1)
        self.assertEqual(caller.integration_count, 1)

        # The durable admission is still acknowledged under its own manifest.
        ack = call(caller, receipt_value=current_receipt())
        self.assertEqual(ack, first)
        self.assertEqual(caller.integration_count, 1)

    def test_resend_with_unreadable_manifest_is_refused(self):
        caller = make_caller()
        first = call(caller, receipt_value=current_receipt())
        self.assertEqual(first["verdict"], gate.ACCEPTED)
        conflict = call(
            caller,
            receipt_value=current_receipt(),
            manifest_value=broken_manifest(extra="field"),
        )
        self.assertEqual(conflict["verdict"], gate.REFUSED)
        self.assertEqual(
            conflict["reason"], gate.REASON_TURN_REPLAY_CONFLICT
        )
        self.assertEqual(caller.integration_count, 1)


# ------------------------------------------------ regression baseline ------
class RegressionBaselineTests(unittest.TestCase):
    """The stale-epoch test fails before the change, passes after it."""

    def test_pre_change_baseline_accepts_stale_epoch_receipt(self):
        baseline = gate.NaiveInterfaceShaCaller()
        decision = baseline.handle_turn(
            turn(),
            stale_receipt(),
            expected_m02_grounding_qualification_sha256=M02_SHA,
            expected_m03_qualification_sha256=M03_SHA,
        )
        self.assertEqual(decision["verdict"], gate.ACCEPTED)
        self.assertTrue(decision["accepted"])
        self.assertEqual(
            decision["integration_receipt"]["observed_rollback_epoch"],
            STALE_EPOCH,
        )
        self.assertEqual(len(baseline.receipts), 1)

    def test_pre_change_baseline_ignores_missing_epoch(self):
        decision = call_baseline(receipt_value=missing_epoch_receipt())
        self.assertEqual(decision["verdict"], gate.ACCEPTED)
        self.assertIsNone(
            decision["integration_receipt"]["observed_rollback_epoch"]
        )

    def test_baseline_still_refuses_sha_mismatch(self):
        decision = call_baseline(receipt_value=receipt(m02=OTHER_M02_SHA))
        self.assertEqual(decision["verdict"], gate.REFUSED)
        self.assertEqual(
            decision["reason"], gate.REASON_M02_INTERFACE_MISMATCH
        )

    def test_gated_caller_refuses_what_the_baseline_accepted(self):
        value = stale_receipt()
        baseline_decision = call_baseline(receipt_value=value)
        caller = make_caller()
        gated_decision = call(caller, receipt_value=value)

        self.assertEqual(baseline_decision["verdict"], gate.ACCEPTED)
        self.assertEqual(gated_decision["verdict"], gate.REFUSED)
        self.assertEqual(
            gated_decision["reason"], gate.REASON_STALE_ROLLBACK_EPOCH
        )
        self.assertEqual(caller.integration_count, 0)

    def test_stale_epoch_regression_probe_discriminates(self):
        result = probe(receipt_value=stale_receipt())
        self.assertEqual(result["schema"], gate.REGRESSION_PROBE_SCHEMA)
        self.assertEqual(result["gated_verdict"], gate.REFUSED)
        self.assertEqual(
            result["gated_reason"], gate.REASON_STALE_ROLLBACK_EPOCH
        )
        self.assertEqual(result["baseline_verdict"], gate.ACCEPTED)
        self.assertTrue(result["regression_discriminated"])

    def test_probe_on_missing_epoch_also_discriminates(self):
        result = probe(receipt_value=missing_epoch_receipt())
        self.assertEqual(result["gated_verdict"], gate.REFUSED)
        self.assertEqual(
            result["gated_reason"], gate.REASON_MISSING_ROLLBACK_EPOCH
        )
        self.assertEqual(result["baseline_verdict"], gate.ACCEPTED)
        self.assertTrue(result["regression_discriminated"])

    def test_probe_shows_no_regression_at_current_epoch(self):
        result = probe(receipt_value=current_receipt())
        self.assertEqual(result["gated_verdict"], gate.ACCEPTED)
        self.assertEqual(result["baseline_verdict"], gate.ACCEPTED)
        self.assertFalse(result["regression_discriminated"])

    def test_probe_reports_the_observed_receipt_digest(self):
        value = stale_receipt()
        result = probe(receipt_value=value)
        self.assertEqual(
            result["observed_qualification_receipt_sha256"],
            value["receipt_sha256"],
        )


if __name__ == "__main__":
    unittest.main()
