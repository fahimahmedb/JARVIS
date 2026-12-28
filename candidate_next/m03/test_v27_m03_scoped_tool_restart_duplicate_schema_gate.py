"""Acceptance, boundary and adversarial tests for scoped residual completion.

All state is synthetic and in memory.  There are zero skips: restart is modeled
by exact snapshots, and process death by the reference M03 ``SimulatedCrash``.
The same duplicate-completion assertion is run RED against the naive current
path and GREEN against the fixed gate.  DEV_CANDIDATE_ONLY, not product
qualification (PRODUCT:F02, PRODUCT:F04).
"""

import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m03_scoped_tool_restart_duplicate_schema_gate as m  # noqa: E402

KEY = "0123456789abcdef0123456789abcdef"
KEY2 = "fedcba9876543210fedcba9876543210"


def completion(key=KEY, **payload_overrides):
    result = m.build_completion(key)
    result["payload"].update(payload_overrides)
    return result


def restart(gate):
    return m.ScopedToolCompletionGate.from_snapshot(gate.snapshot())


class NominalReplayTests(unittest.TestCase):
    def test_duplicate_after_restart_has_one_residual_and_one_rollback_receipt(self):
        gate = m.ScopedToolCompletionGate()
        first = gate.complete(completion(total_minor_units=101))
        self.assertEqual(first["status"], "committed")

        gate = restart(gate)
        second = gate.complete(completion(total_minor_units=101))
        third = gate.complete(completion(total_minor_units=101))

        self.assertEqual(second["status"], "replayed")
        self.assertEqual(third["status"], "replayed")
        self.assertEqual(first["receipt"], second["receipt"])
        self.assertEqual(second["receipt"], third["receipt"])
        self.assertEqual(len(gate.target.applications), 1)
        self.assertEqual(gate.target.mutation_count, 1)
        self.assertEqual(len(gate.store.receipts), 1)
        self.assertEqual(len(gate.store.rollback_receipts), 1)
        self.assertEqual(gate.store.replay_count, 2)
        self.assertEqual(
            [event["event"] for event in gate.store.events],
            ["journal_append", "rollback_receipt"],
        )
        m.assert_duplicate_completion_contract(m.completion_trace(gate.store, gate.target))

    def test_replay_returns_detached_copies_without_mutating_stored_receipt(self):
        gate = m.ScopedToolCompletionGate()
        first = gate.complete(completion())
        first["receipt"]["result"]["allocations"][0]["allocated_units"] = 999999
        replay = gate.complete(completion())
        self.assertEqual(replay["status"], "replayed")
        self.assertNotEqual(
            replay["receipt"]["result"]["allocations"][0]["allocated_units"], 999999
        )
        self.assertEqual(len(gate.target.applications), 1)
        self.assertEqual(len(gate.store.rollback_receipts), 1)

    def test_real_m04_largest_remainder_allocation_is_connected(self):
        gate = m.ScopedToolCompletionGate()
        outcome = gate.complete(completion(total_minor_units=101))
        result = outcome["receipt"]["result"]
        self.assertEqual(m.allocate_phases.__module__, "civil_allocation_residual")
        self.assertEqual(
            [row["allocated_units"] for row in result["allocations"]],
            [25, 51, 25],
        )
        self.assertEqual(
            [row["unrounded_share"] for row in result["allocations"]],
            ["25.25", "50.5", "25.25"],
        )
        self.assertEqual([row["residual"] for row in result["allocations"]], [0, 1, 0])
        self.assertEqual(result["distributed_residual_units"], 1)
        self.assertEqual(sum(row["allocated_units"] for row in result["allocations"]), 101)

    def test_rollback_receipt_binds_before_after_and_residual_digests(self):
        gate = m.ScopedToolCompletionGate()
        before = gate.target.snapshot()
        outcome = gate.complete(completion())
        receipt = outcome["receipt"]
        after = gate.target.snapshot()
        body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
        self.assertEqual(receipt["kind"], "M04_RESIDUAL_ROLLBACK_BOUNDARY")
        self.assertEqual(receipt["rollback_snapshot"], before)
        self.assertEqual(receipt["before_residual_sha256"], m.value_sha256(before))
        self.assertEqual(receipt["after_residual_sha256"], m.value_sha256(after))
        self.assertEqual(receipt["receipt_sha256"], m.value_sha256(body))
        self.assertEqual(receipt["source_refs"], list(m.SOURCE_REFS))

    def test_independent_executions_have_deterministic_receipts(self):
        first_gate = m.ScopedToolCompletionGate()
        second_gate = m.ScopedToolCompletionGate()
        first = first_gate.complete(completion())
        second = second_gate.complete(completion())
        self.assertEqual(first, second)

    def test_distinct_completion_ids_are_isolated_and_old_receipts_remain_valid(self):
        gate = m.ScopedToolCompletionGate()
        first = gate.complete(completion(KEY, total_minor_units=10))
        second = gate.complete(completion(KEY2, total_minor_units=20))
        replay = gate.complete(completion(KEY, total_minor_units=10))
        self.assertNotEqual(
            first["receipt"]["application_id"], second["receipt"]["application_id"]
        )
        self.assertEqual(replay["receipt"], first["receipt"])
        self.assertEqual(len(gate.target.applications), 2)
        self.assertEqual(len(gate.store.rollback_receipts), 2)
        m.assert_duplicate_completion_contract(m.completion_trace(gate.store, gate.target))

    def test_zero_total_is_a_valid_boundary_allocation(self):
        gate = m.ScopedToolCompletionGate()
        outcome = gate.complete(completion(total_minor_units=0))
        self.assertEqual(outcome["status"], "committed")
        self.assertTrue(
            all(
                row["allocated_units"] == 0
                for row in outcome["receipt"]["result"]["allocations"]
            )
        )
        self.assertEqual(outcome["receipt"]["result"]["distributed_residual_units"], 0)


class SchemaBoundaryTests(unittest.TestCase):
    def test_unsupported_schema_versions_are_rejected_before_any_mutation(self):
        gate = m.ScopedToolCompletionGate()
        before = gate.snapshot()
        for version in ("v2", "v0", "", None, 1, True):
            raw = completion()
            raw["schema_version"] = version
            # Malformed payload too: version ordering must remain deterministic.
            raw["payload"]["phases"] = []
            with self.subTest(version=version):
                outcome = gate.complete(raw)
                self.assertEqual(outcome["status"], "rejected")
                self.assertEqual(outcome["code"], "UNSUPPORTED_SCHEMA_VERSION")
                self.assertIsNone(outcome["receipt"])
                self.assertEqual(gate.snapshot(), before)

    def test_unsupported_version_cannot_overwrite_an_existing_commit(self):
        gate = m.ScopedToolCompletionGate()
        first = gate.complete(completion())
        before = gate.snapshot()
        raw = completion()
        raw["schema_version"] = "v2"
        outcome = gate.complete(raw)
        self.assertEqual(outcome["status"], "rejected")
        self.assertEqual(outcome["code"], "UNSUPPORTED_SCHEMA_VERSION")
        self.assertEqual(gate.snapshot(), before)
        self.assertEqual(gate.store.receipts[KEY], first["receipt"])

    def test_every_missing_envelope_field_is_refused_without_journal_or_m04(self):
        gate = m.ScopedToolCompletionGate()
        before = gate.snapshot()
        for field in m.COMPLETION_FIELDS:
            raw = completion()
            del raw[field]
            with self.subTest(missing=field):
                outcome = gate.complete(raw)
                self.assertEqual(outcome["status"], "rejected")
                self.assertEqual(outcome["code"], "COMPLETION_INVALID")
        self.assertEqual(gate.snapshot(), before)

    def test_extra_envelope_and_payload_fields_are_refused(self):
        for location in ("envelope", "payload", "phase"):
            gate = m.ScopedToolCompletionGate()
            before = gate.snapshot()
            raw = completion()
            if location == "envelope":
                raw["callback"] = "not-admitted"
            elif location == "payload":
                raw["payload"]["dry_run"] = True
            else:
                raw["payload"]["phases"][0]["source_date"] = "spoofed"
            with self.subTest(location=location):
                outcome = gate.complete(raw)
                self.assertEqual(outcome["status"], "rejected")
                self.assertEqual(gate.snapshot(), before)

    def test_non_object_and_wrong_constant_envelopes_are_refused(self):
        gate = m.ScopedToolCompletionGate()
        before = gate.snapshot()
        for raw in (None, [], "completion", 42):
            with self.subTest(raw=raw):
                self.assertEqual(gate.complete(raw)["status"], "rejected")
        for field, value in (
            ("schema", "other-schema"),
            ("scope", "M03->M05"),
            ("tool", "other_tool"),
        ):
            raw = completion()
            raw[field] = value
            with self.subTest(field=field):
                self.assertEqual(gate.complete(raw)["status"], "rejected")
        self.assertEqual(gate.snapshot(), before)

    def test_completion_id_shape_is_exact(self):
        for bad in ("", "0" * 31, "0" * 33, "A" * 32, "g" * 32, True, None):
            with self.subTest(key=bad):
                with self.assertRaises(m.CompletionRefusal):
                    m.validate_completion(completion(bad))
        self.assertEqual(m.validate_completion(completion("0" * 32))["completion_id"], "0" * 32)

    def test_malformed_allocations_never_reach_m04(self):
        cases = {
            "negative-total": {"total_minor_units": -1},
            "bool-total": {"total_minor_units": True},
            "float-total": {"total_minor_units": 1.0},
            "empty-currency": {"currency": ""},
            "empty-date": {"source_date": ""},
            "phases-not-list": {"phases": {}},
            "phases-empty": {"phases": []},
            "phase-not-object": {"phases": ["alpha"]},
            "duplicate-phase": {
                "phases": [
                    {"phase_id": "same", "weight": "1"},
                    {"phase_id": "same", "weight": "2"},
                ]
            },
            "zero-weight": {"phases": [{"phase_id": "a", "weight": "0"}]},
            "negative-weight": {"phases": [{"phase_id": "a", "weight": "-1"}]},
            "nan-weight": {"phases": [{"phase_id": "a", "weight": "NaN"}]},
            "infinite-weight": {"phases": [{"phase_id": "a", "weight": "Infinity"}]},
            "float-weight": {"phases": [{"phase_id": "a", "weight": 0.5}]},
            "huge-exponent": {"phases": [{"phase_id": "a", "weight": "1e1000000"}]},
        }
        for label, override in cases.items():
            gate = m.ScopedToolCompletionGate()
            before = gate.snapshot()
            with self.subTest(case=label):
                outcome = gate.complete(completion(**override))
                self.assertEqual(outcome["status"], "rejected")
                self.assertEqual(outcome["code"], "COMPLETION_INVALID")
                self.assertEqual(gate.snapshot(), before)

    def test_phase_count_and_decimal_notation_boundaries(self):
        too_many = [
            {"phase_id": f"p{index:02d}", "weight": "1"} for index in range(33)
        ]
        with self.assertRaises(m.CompletionRefusal):
            m.validate_completion(completion(phases=too_many))
        exactly_32 = too_many[:-1]
        gate = m.ScopedToolCompletionGate()
        outcome = gate.complete(completion(total_minor_units=31, phases=exactly_32))
        self.assertEqual(outcome["status"], "committed")
        self.assertEqual(len(outcome["receipt"]["result"]["allocations"]), 32)
        self.assertEqual(
            sum(
                row["allocated_units"]
                for row in outcome["receipt"]["result"]["allocations"]
            ),
            31,
        )
        scientific = m.ScopedToolCompletionGate()
        accepted = scientific.complete(
            completion(phases=[{"phase_id": "small", "weight": "1e-2"}])
        )
        self.assertEqual(accepted["status"], "committed")

    def test_canonical_digest_ignores_mapping_insertion_order(self):
        gate = m.ScopedToolCompletionGate()
        raw = completion()
        first = gate.complete(raw)
        reordered = dict(reversed(list(raw.items())))
        reordered["payload"] = dict(reversed(list(raw["payload"].items())))
        replay = gate.complete(reordered)
        self.assertEqual(replay["status"], "replayed")
        self.assertEqual(replay["receipt"], first["receipt"])
        self.assertEqual(len(gate.target.applications), 1)


class ConflictTests(unittest.TestCase):
    def test_changed_payload_digest_is_deterministic_conflict_and_preserves_first(self):
        gate = m.ScopedToolCompletionGate()
        first = gate.complete(completion(total_minor_units=100))
        before = gate.snapshot()
        conflicting = completion(total_minor_units=999)
        first_conflict = gate.complete(conflicting)
        second_conflict = gate.complete(conflicting)

        self.assertEqual(first_conflict["status"], "conflict")
        self.assertEqual(first_conflict["code"], "IDEMPOTENCY_PAYLOAD_CONFLICT")
        self.assertEqual(first_conflict, second_conflict)
        self.assertNotEqual(
            first_conflict["stored_payload_sha256"],
            first_conflict["incoming_payload_sha256"],
        )
        self.assertEqual(first_conflict["receipt"], first["receipt"])
        self.assertEqual(gate.snapshot(), before)
        self.assertEqual(gate.store.receipts[KEY], first["receipt"])
        self.assertEqual(gate.target.applications[0]["result"], first["receipt"]["result"])
        self.assertEqual(len(gate.target.applications), 1)
        self.assertEqual(len(gate.store.rollback_receipts), 1)

    def test_changed_payload_conflict_survives_restart(self):
        gate = m.ScopedToolCompletionGate()
        first = gate.complete(completion())
        gate = restart(gate)
        outcome = gate.complete(completion(currency="USD"))
        self.assertEqual(outcome["status"], "conflict")
        self.assertEqual(outcome["receipt"], first["receipt"])
        self.assertEqual(len(gate.target.applications), 1)
        self.assertEqual(gate.store.replay_count, 0)

    def test_conflict_on_pending_intent_does_not_replace_original_payload(self):
        gate = m.ScopedToolCompletionGate(crash_at="after_journal")
        with self.assertRaises(m.SimulatedCrash):
            gate.complete(completion(total_minor_units=100))
        conflict = gate.complete(completion(total_minor_units=200))
        self.assertEqual(conflict["status"], "conflict")
        self.assertIsNone(conflict["receipt"])
        self.assertEqual(gate.target.applications, [])
        gate = restart(gate)
        recovered = gate.recover()
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0]["receipt"]["result"]["total_minor_units"], 100)
        self.assertEqual(len(gate.target.applications), 1)

    def test_changed_semantically_distinct_decimal_spelling_is_also_bound(self):
        gate = m.ScopedToolCompletionGate()
        gate.complete(completion())
        changed = completion()
        changed["payload"]["phases"][0]["weight"] = "1.0"
        outcome = gate.complete(changed)
        self.assertEqual(outcome["status"], "conflict")
        self.assertEqual(len(gate.target.applications), 1)


class CrashRecoveryTests(unittest.TestCase):
    def test_crash_after_journal_has_no_partial_allocation_and_resumes_once(self):
        gate = m.ScopedToolCompletionGate(crash_at="after_journal")
        before_target = gate.target.snapshot()
        with self.assertRaises(m.SimulatedCrash):
            gate.complete(completion(total_minor_units=101))

        self.assertEqual(gate.target.snapshot(), before_target)
        self.assertEqual(gate.target.applications, [])
        self.assertEqual(gate.store.receipts, {})
        self.assertEqual(len(gate.store.journal), 1)
        self.assertEqual(gate.store.journal[KEY]["status"], "JOURNALED")

        gate = restart(gate)
        recovered = gate.recover()
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0]["status"], "recovered")
        self.assertEqual(gate.recover(), [])
        replay = gate.complete(completion(total_minor_units=101))
        self.assertEqual(replay["status"], "replayed")
        self.assertEqual(replay["receipt"], recovered[0]["receipt"])
        self.assertEqual(len(gate.target.applications), 1)
        self.assertEqual(len(gate.store.rollback_receipts), 1)
        self.assertEqual(
            [event["event"] for event in gate.store.events],
            ["journal_append", "rollback_receipt"],
        )

    def test_valid_retry_directly_resumes_after_restart(self):
        gate = m.ScopedToolCompletionGate(crash_at="after_journal")
        with self.assertRaises(m.SimulatedCrash):
            gate.complete(completion())
        gate = restart(gate)
        resumed = gate.complete(completion())
        self.assertEqual(resumed["status"], "recovered")
        replayed = gate.complete(completion())
        self.assertEqual(replayed["status"], "replayed")
        self.assertEqual(resumed["receipt"], replayed["receipt"])
        self.assertEqual(len(gate.target.applications), 1)
        self.assertEqual(len(gate.store.rollback_receipts), 1)

    def test_recovery_of_multiple_pending_intents_is_deterministic_and_idempotent(self):
        gate = m.ScopedToolCompletionGate(crash_at="after_journal")
        with self.assertRaises(m.SimulatedCrash):
            gate.complete(completion(KEY2, total_minor_units=20))
        gate.crash_at = "after_journal"
        with self.assertRaises(m.SimulatedCrash):
            gate.complete(completion(KEY, total_minor_units=10))
        self.assertEqual(gate.target.applications, [])

        gate = restart(gate)
        recovered = gate.recover()
        self.assertEqual([row["completion_id"] for row in recovered], sorted([KEY2, KEY]))
        self.assertEqual(gate.recover(), [])
        self.assertEqual(len(gate.target.applications), 2)
        self.assertEqual(len(gate.store.rollback_receipts), 2)
        m.assert_duplicate_completion_contract(m.completion_trace(gate.store, gate.target))

    def test_recovery_reconstructs_receipt_if_m04_commit_preceded_process_loss(self):
        # This is the wider crash window: journal and M04 are durable, receipt is not.
        gate = m.ScopedToolCompletionGate(crash_at="after_journal")
        with self.assertRaises(m.SimulatedCrash):
            gate.complete(completion())
        record = gate.store.journal[KEY]
        normalized = m.validate_completion(record["completion"])
        gate.target.apply(normalized)
        gate = restart(gate)
        recovered = gate.recover()
        self.assertEqual(len(recovered), 1)
        self.assertEqual(len(gate.target.applications), 1)
        self.assertEqual(gate.recover(), [])
        self.assertEqual(len(gate.store.rollback_receipts), 1)


class RegressionDiscriminationTests(unittest.TestCase):
    def test_current_candidate_replay_fails_the_duplicate_completion_assertion(self):
        baseline = m.UngatedCompletionPath()
        first = baseline.complete(completion())
        second = baseline.complete(completion())
        self.assertNotEqual(
            first["receipt"]["receipt_sha256"], second["receipt"]["receipt_sha256"]
        )
        self.assertEqual(len(baseline.target.applications), 2)
        violations = m.duplicate_completion_violations(baseline.trace())
        self.assertIn(f"duplicate-residual-application:{KEY}", violations)
        self.assertIn(f"duplicate-rollback-receipt:{KEY}", violations)
        self.assertIn(f"unstable-rollback-receipt:{KEY}", violations)
        with self.assertRaises(AssertionError):
            m.assert_duplicate_completion_contract(baseline.trace())

    def test_fixed_gate_passes_the_same_duplicate_completion_assertion(self):
        gate = m.ScopedToolCompletionGate()
        gate.complete(completion())
        gate = restart(gate)
        gate.complete(completion())
        trace = m.completion_trace(gate.store, gate.target)
        self.assertEqual(m.duplicate_completion_violations(trace), [])
        m.assert_duplicate_completion_contract(trace)
        self.assertEqual(len(gate.target.applications), 1)
        self.assertEqual(len(gate.store.rollback_receipts), 1)

    def test_trace_checker_flags_missing_evidence_and_malformed_entries(self):
        violations = m.duplicate_completion_violations(
            [
                "junk",
                {"event": "rollback_receipt"},
                {
                    "event": "residual_application",
                    "completion_id": KEY,
                    "application_id": "a",
                },
                {
                    "event": "rollback_receipt",
                    "completion_id": KEY2,
                    "receipt_sha256": "b" * 64,
                },
            ]
        )
        self.assertIn("malformed-trace-event", violations)
        self.assertIn("trace-event-without-completion-id", violations)
        self.assertIn(f"residual-without-rollback-receipt:{KEY}", violations)
        self.assertIn(f"rollback-receipt-without-residual:{KEY2}", violations)
        self.assertEqual(m.duplicate_completion_violations({}), ["malformed-trace"])


class AdversarialIntegrityTests(unittest.TestCase):
    def test_caller_mutation_after_commit_cannot_change_durable_identity(self):
        gate = m.ScopedToolCompletionGate()
        raw = completion()
        first = gate.complete(raw)
        raw["payload"]["total_minor_units"] = 777
        replay = gate.complete(completion())
        self.assertEqual(replay["receipt"], first["receipt"])
        self.assertEqual(gate.store.journal[KEY]["completion"]["payload"]["total_minor_units"], 100)
        self.assertEqual(len(gate.target.applications), 1)

    def test_tampered_journal_digest_is_refused_without_replaying_m04(self):
        gate = m.ScopedToolCompletionGate()
        gate.complete(completion())
        before_target = gate.target.snapshot()
        gate.store.journal[KEY]["completion"]["payload"]["total_minor_units"] = 999
        outcome = gate.complete(completion())
        self.assertEqual(outcome["status"], "rejected")
        self.assertEqual(outcome["code"], "DURABLE_RECORD_INTEGRITY")
        self.assertEqual(gate.target.snapshot(), before_target)
        self.assertEqual(len(gate.target.applications), 1)

    def test_tampered_receipt_is_not_accepted_or_overwritten(self):
        gate = m.ScopedToolCompletionGate()
        gate.complete(completion())
        gate.store.receipts[KEY]["result"]["allocations"][0]["allocated_units"] = 999
        tampered = copy.deepcopy(gate.store.receipts[KEY])
        before_target = gate.target.snapshot()
        outcome = gate.complete(completion())
        self.assertEqual(outcome["status"], "rejected")
        self.assertEqual(outcome["code"], "DURABLE_RECORD_INTEGRITY")
        self.assertEqual(gate.store.receipts[KEY], tampered)
        self.assertEqual(gate.target.snapshot(), before_target)

    def test_ambiguous_residual_history_fails_closed(self):
        gate = m.ScopedToolCompletionGate()
        gate.complete(completion())
        duplicate = copy.deepcopy(gate.target.applications[0])
        duplicate["application_id"] = "residual-forged"
        gate.target.applications.append(duplicate)
        outcome = gate.complete(completion())
        self.assertEqual(outcome["status"], "rejected")
        self.assertEqual(outcome["code"], "DURABLE_RECORD_INTEGRITY")
        self.assertEqual(len(gate.target.applications), 2)

    def test_orphan_receipt_and_invalid_snapshots_are_rejected(self):
        store = m.CompletionStore()
        store.receipts[KEY] = {"forged": True}
        gate = m.ScopedToolCompletionGate(store=store)
        outcome = gate.complete(completion())
        self.assertEqual(outcome["code"], "DURABLE_RECORD_INTEGRITY")
        self.assertEqual(gate.target.applications, [])
        with self.assertRaises(m.StoreIntegrityError):
            m.CompletionStore.from_snapshot({"journal": []})
        with self.assertRaises(m.StoreIntegrityError):
            m.M04ResidualTarget.from_snapshot({"schema": "wrong", "applications": []})

    def test_crash_configuration_is_bounded_and_not_durable(self):
        with self.assertRaises(ValueError):
            m.ScopedToolCompletionGate(crash_at="after_residual")
        gate = m.ScopedToolCompletionGate(crash_at="after_journal")
        with self.assertRaises(m.SimulatedCrash):
            gate.complete(completion())
        self.assertIsNone(gate.crash_at)
        gate = restart(gate)
        self.assertIsNone(gate.crash_at)
        outcome = gate.complete(completion())
        self.assertEqual(outcome["status"], "recovered")


if __name__ == "__main__":
    unittest.main()
