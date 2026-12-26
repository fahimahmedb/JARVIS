"""Nominal, boundary, adversarial, and M01-integration tests for R09."""
from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_rollback_safety_guard import (  # noqa: E402
    BLOCKED,
    CODE_CURRENT_MISMATCH,
    CODE_DEPENDENCY_CYCLE,
    CODE_DUPLICATE_INVENTORY_PATH,
    CODE_DUPLICATE_STEP,
    CODE_EMPTY_PLAN,
    CODE_INVALID_CURRENT_STATE,
    CODE_INVALID_DEPENDENCY,
    CODE_INVALID_INVENTORY,
    CODE_INVALID_INVENTORY_ENTRY,
    CODE_INVALID_PLAN,
    CODE_INVALID_STEP,
    CODE_INVALID_STEP_CHECKSUM,
    CODE_INVENTORY_BINDING,
    CODE_INVENTORY_MISMATCH,
    CODE_MISSING_CURRENT_STATE,
    CODE_MISSING_UNDO,
    CODE_NON_REVERSIBLE_STEP,
    CODE_ORDER_MISMATCH,
    CODE_PLAN_NOT_REVERSIBLE,
    CODE_TARGET_MISMATCH,
    CODE_TARGET_MISSING,
    CODE_UNKNOWN_DEPENDENCY,
    READY,
    apply_configuration_rollback,
    apply_rollback,
    authorize_configuration_rollback,
    evaluate_rollback,
    guard_rollback,
    inventory_checksum,
    sha256_hex,
    validate_rollback_plan,
)


def build_inventory_fixture(source_version, contents):
    """Build the exact M01 ``release_inventory/1`` shape without a repo dependency.

    Verification may copy only this mission's two owned files.  Keeping this
    fixture in-memory and self-contained makes discovery deterministic there,
    while ``inventory_checksum`` still pins the same M01 canonical projection.
    """
    records = [
        {
            "path": path,
            "sha256": sha256_hex(content),
            "size": len(content),
            "source_version": source_version,
            "containment": "package-contained",
        }
        for path, content in sorted(contents.items())
    ]
    inventory = {
        "schema": "jarvis.release_inventory/1",
        "source_version": source_version,
        "files": records,
        "package_contained": records,
        "external_refs": [],
        "counts": {
            "total": len(records),
            "package_contained": len(records),
            "external_refs": 0,
        },
        "total_bytes": sum(record["size"] for record in records),
    }
    inventory["inventory_sha256"] = inventory_checksum(inventory)
    return inventory


class RollbackSafetyGuardTests(unittest.TestCase):
    """All fixtures are in-memory; no test reads or writes live configuration."""

    def setUp(self):
        self.target_contents = {
            "etc/database.conf": b"database-v1\n",
            "etc/app.conf": b"application-v1\n",
            "etc/web.conf": b"web-v1\n",
        }
        self.current_contents = {
            "etc/database.conf": b"database-v2\n",
            "etc/app.conf": b"application-v2\n",
            "etc/web.conf": b"web-v2\n",
        }
        self.inventory = build_inventory_fixture("release-v1", self.target_contents)
        self.current_state = {
            path: sha256_hex(content) for path, content in self.current_contents.items()
        }
        self.dependencies = {
            "etc/database.conf": [],
            "etc/app.conf": ["etc/database.conf"],
            "etc/web.conf": ["etc/app.conf"],
        }
        self.plan = self.make_plan()

    def make_plan(self, paths=None):
        paths = list(paths or (
            "etc/database.conf",
            "etc/web.conf",
            "etc/app.conf",
        ))
        target_by_path = {entry["path"]: entry for entry in self.inventory["files"]}
        steps = []
        for path in paths:
            current_digest = self.current_state[path]
            target_digest = target_by_path[path]["sha256"]
            steps.append({
                "path": path,
                "dependencies": list(self.dependencies[path]),
                "from_sha256": current_digest,
                "to_sha256": target_digest,
                "undo": {
                    "path": path,
                    "from_sha256": target_digest,
                    "to_sha256": current_digest,
                },
            })
        return {
            "plan_id": "restore-release-v1",
            "reversible": True,
            "inventory_sha256": self.inventory["inventory_sha256"],
            "steps": steps,
        }

    def evaluate(self, plan=None, inventory=None, current_state=None):
        return guard_rollback(
            self.plan if plan is None else plan,
            self.inventory if inventory is None else inventory,
            self.current_state if current_state is None else current_state,
        )

    def step(self, plan, path):
        return next(step for step in plan["steps"] if step["path"] == path)

    def rebind_inventory(self, plan, inventory):
        """Recompute consistency after a fixture mutation, isolating another guard."""
        inventory["inventory_sha256"] = inventory_checksum(inventory)
        plan["inventory_sha256"] = inventory["inventory_sha256"]

    def assertBlocked(self, decision, code):
        self.assertEqual(BLOCKED, decision.status)
        self.assertFalse(decision.approved)
        self.assertFalse(decision.executed)
        self.assertFalse(decision.production_mutated)
        self.assertIn(code, decision.error_codes)

    def test_nominal_real_m01_inventory_is_ready_in_reverse_dependency_order(self):
        decision = self.evaluate()
        self.assertEqual(READY, decision.status)
        self.assertTrue(decision.approved)
        self.assertEqual((), decision.error_codes)
        self.assertEqual(
            ("etc/web.conf", "etc/app.conf", "etc/database.conf"),
            decision.rollback_order,
        )
        self.assertFalse(decision.executed)
        self.assertFalse(decision.production_mutated)

    def test_every_public_gate_uses_the_same_fail_closed_implementation(self):
        gates = (
            validate_rollback_plan,
            authorize_configuration_rollback,
            evaluate_rollback,
            apply_configuration_rollback,
            apply_rollback,
        )
        for gate in gates:
            with self.subTest(gate=gate.__name__):
                decision = gate(self.plan, self.inventory, self.current_state)
                self.assertTrue(decision.approved)
                self.assertFalse(decision.executed)

    def test_guard_does_not_mutate_inputs_and_receipt_is_json_serializable(self):
        original_plan = copy.deepcopy(self.plan)
        original_inventory = copy.deepcopy(self.inventory)
        original_state = copy.deepcopy(self.current_state)
        decision = self.evaluate()
        self.assertEqual(original_plan, self.plan)
        self.assertEqual(original_inventory, self.inventory)
        self.assertEqual(original_state, self.current_state)
        encoded = json.dumps(decision.as_dict(), sort_keys=True)
        self.assertIn('"approved": true', encoded)
        self.assertEqual(decision.as_dict(), decision.to_payload())
        self.assertRegex(decision.plan_sha256, r"^[0-9a-f]{64}$")

    def test_inventory_checksum_uses_the_exact_m01_canonical_projection(self):
        projection = {
            "schema": "jarvis.release_inventory/1",
            "source_version": "release-v1",
            "files": self.inventory["files"],
        }
        canonical_projection = json.dumps(
            projection,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        # Extra M01 handoff fields must not alter the inventory identity.
        self.assertNotIn("package_contained", projection)
        self.assertNotIn("counts", projection)
        self.assertEqual(
            sha256_hex(canonical_projection.encode("utf-8")),
            inventory_checksum(self.inventory),
        )

    def test_scoped_plan_can_restore_one_artifact_with_unrelated_state_present(self):
        plan = self.make_plan(["etc/database.conf"])
        state = dict(self.current_state)
        state["etc/unrelated.conf"] = "f" * 64
        decision = self.evaluate(plan=plan, current_state=state)
        self.assertTrue(decision.approved)
        self.assertEqual(("etc/database.conf",), decision.rollback_order)

    def test_independent_paths_have_deterministic_lexical_tie_breaking(self):
        for path in self.dependencies:
            self.dependencies[path] = []
        first_plan = self.make_plan()
        second_plan = self.make_plan(reversed(tuple(self.dependencies)))
        first = self.evaluate(plan=first_plan)
        second = self.evaluate(plan=second_plan)
        expected = ("etc/web.conf", "etc/database.conf", "etc/app.conf")
        self.assertEqual(expected, first.rollback_order)
        self.assertEqual(expected, second.rollback_order)
        self.assertTrue(first.approved)
        self.assertTrue(second.approved)

    def test_correct_declared_order_is_accepted(self):
        self.plan["rollback_order"] = [
            "etc/web.conf", "etc/app.conf", "etc/database.conf"
        ]
        self.assertTrue(self.evaluate().approved)

    def test_incorrect_declared_order_is_rejected_even_though_graph_is_acyclic(self):
        self.plan["rollback_order"] = [
            "etc/database.conf", "etc/app.conf", "etc/web.conf"
        ]
        self.assertBlocked(self.evaluate(), CODE_ORDER_MISMATCH)

    def test_uppercase_sha256_hex_is_normalized_at_all_comparison_boundaries(self):
        for step in self.plan["steps"]:
            step["from_sha256"] = step["from_sha256"].upper()
            step["to_sha256"] = step["to_sha256"].upper()
            step["undo"]["from_sha256"] = step["undo"]["from_sha256"].upper()
            step["undo"]["to_sha256"] = step["undo"]["to_sha256"].upper()
            self.current_state[step["path"]] = self.current_state[step["path"]].upper()
        self.assertTrue(self.evaluate().approved)

    def test_boolean_reversibility_marker_is_mandatory(self):
        for marker in (False, None, 1, "true"):
            with self.subTest(marker=marker):
                plan = copy.deepcopy(self.plan)
                plan["reversible"] = marker
                self.assertBlocked(self.evaluate(plan=plan), CODE_PLAN_NOT_REVERSIBLE)

    def test_missing_undo_is_not_made_reversible_by_a_true_marker(self):
        del self.step(self.plan, "etc/app.conf")["undo"]
        self.assertBlocked(self.evaluate(), CODE_MISSING_UNDO)

    def test_undo_must_exactly_reverse_both_digests_and_path(self):
        mutations = (
            ("path", "etc/other.conf"),
            ("from_sha256", "0" * 64),
            ("to_sha256", "1" * 64),
            ("from_sha256", "invalid"),
        )
        for field, value in mutations:
            with self.subTest(field=field, value=value):
                plan = copy.deepcopy(self.plan)
                self.step(plan, "etc/app.conf")["undo"][field] = value
                self.assertBlocked(self.evaluate(plan=plan), CODE_NON_REVERSIBLE_STEP)

    def test_empty_or_structurally_invalid_plans_fail_closed(self):
        cases = (
            ({**self.plan, "steps": []}, CODE_EMPTY_PLAN),
            ({**self.plan, "steps": {}}, CODE_INVALID_PLAN),
            ({**self.plan, "plan_id": "  "}, CODE_INVALID_PLAN),
            ({**self.plan, "plan_id": " untrimmed "}, CODE_INVALID_PLAN),
        )
        for plan, code in cases:
            with self.subTest(code=code, plan_id=plan.get("plan_id")):
                self.assertBlocked(self.evaluate(plan=plan), code)

    def test_non_mapping_and_non_canonical_plans_are_refused_without_exception(self):
        decision = self.evaluate(plan=[])
        self.assertBlocked(decision, CODE_INVALID_PLAN)
        self.assertIsNone(decision.plan_sha256)
        plan = copy.deepcopy(self.plan)
        plan["extension"] = float("nan")
        self.assertBlocked(self.evaluate(plan=plan), CODE_INVALID_PLAN)

    def test_current_checksum_mismatch_blocks_application(self):
        self.current_state["etc/app.conf"] = "0" * 64
        self.assertBlocked(self.evaluate(), CODE_CURRENT_MISMATCH)

    def test_missing_or_malformed_current_observation_blocks_application(self):
        del self.current_state["etc/app.conf"]
        self.assertBlocked(self.evaluate(), CODE_MISSING_CURRENT_STATE)
        self.current_state["etc/app.conf"] = "not-a-sha256"
        self.assertBlocked(self.evaluate(), CODE_CURRENT_MISMATCH)

    def test_non_mapping_current_state_is_refused(self):
        decision = self.evaluate(current_state=[])
        self.assertBlocked(decision, CODE_INVALID_CURRENT_STATE)
        self.assertIn(CODE_MISSING_CURRENT_STATE, decision.error_codes)

    def test_target_checksum_must_match_bound_inventory(self):
        self.step(self.plan, "etc/app.conf")["to_sha256"] = "0" * 64
        decision = self.evaluate()
        self.assertBlocked(decision, CODE_TARGET_MISMATCH)
        # Changing the forward digest also invalidates the previously valid inverse.
        self.assertIn(CODE_NON_REVERSIBLE_STEP, decision.error_codes)

    def test_target_must_be_present_as_a_valid_inventory_artifact(self):
        self.plan["steps"].append({
            "path": "etc/missing.conf",
            "dependencies": [],
            "from_sha256": "a" * 64,
            "to_sha256": "b" * 64,
            "undo": {
                "path": "etc/missing.conf",
                "from_sha256": "b" * 64,
                "to_sha256": "a" * 64,
            },
        })
        self.current_state["etc/missing.conf"] = "a" * 64
        self.assertBlocked(self.evaluate(), CODE_TARGET_MISSING)

    def test_inventory_checksum_mismatch_is_an_unwaivable_negative(self):
        self.inventory["files"][0]["size"] += 1
        decision = self.evaluate()
        self.assertBlocked(decision, CODE_INVENTORY_MISMATCH)

    def test_plan_must_be_bound_to_the_supplied_inventory(self):
        self.plan["inventory_sha256"] = "0" * 64
        self.assertBlocked(self.evaluate(), CODE_INVENTORY_BINDING)

    def test_invalid_or_non_mapping_inventory_is_refused(self):
        decision = self.evaluate(inventory=[])
        self.assertBlocked(decision, CODE_INVALID_INVENTORY)
        inventory = copy.deepcopy(self.inventory)
        inventory["schema"] = "lookalike/1"
        self.rebind_inventory(self.plan, inventory)
        self.assertBlocked(self.evaluate(inventory=inventory), CODE_INVALID_INVENTORY)

    def test_internally_consistent_malformed_inventory_entry_is_still_refused(self):
        self.inventory["files"][0]["sha256"] = "invalid"
        self.rebind_inventory(self.plan, self.inventory)
        self.assertBlocked(self.evaluate(), CODE_INVALID_INVENTORY_ENTRY)

    def test_duplicate_inventory_path_is_refused_even_with_recomputed_hash(self):
        self.inventory["files"].append(copy.deepcopy(self.inventory["files"][0]))
        self.rebind_inventory(self.plan, self.inventory)
        self.assertBlocked(self.evaluate(), CODE_DUPLICATE_INVENTORY_PATH)

    def test_two_node_cycle_blocks_and_exposes_no_partial_execution_order(self):
        self.step(self.plan, "etc/database.conf")["dependencies"] = ["etc/web.conf"]
        decision = self.evaluate()
        self.assertBlocked(decision, CODE_DEPENDENCY_CYCLE)
        self.assertEqual((), decision.rollback_order)

    def test_self_dependency_is_a_cycle(self):
        self.step(self.plan, "etc/app.conf")["dependencies"] = ["etc/app.conf"]
        decision = self.evaluate()
        self.assertBlocked(decision, CODE_DEPENDENCY_CYCLE)
        self.assertEqual((), decision.rollback_order)

    def test_cycle_with_independent_component_cannot_leak_partial_order(self):
        for path in self.dependencies:
            self.dependencies[path] = []
        self.dependencies["etc/app.conf"] = ["etc/web.conf"]
        self.dependencies["etc/web.conf"] = ["etc/app.conf"]
        plan = self.make_plan()
        decision = self.evaluate(plan=plan)
        self.assertBlocked(decision, CODE_DEPENDENCY_CYCLE)
        self.assertEqual((), decision.rollback_order)

    def test_unknown_dependency_cannot_be_silently_ignored(self):
        self.step(self.plan, "etc/app.conf")["dependencies"] = ["etc/absent.conf"]
        decision = self.evaluate()
        self.assertBlocked(decision, CODE_UNKNOWN_DEPENDENCY)
        self.assertEqual((), decision.rollback_order)

    def test_malformed_and_duplicate_dependencies_are_refused(self):
        cases = ("etc/database.conf", [""], ["etc/database.conf", "etc/database.conf"])
        for dependencies in cases:
            with self.subTest(dependencies=dependencies):
                plan = copy.deepcopy(self.plan)
                self.step(plan, "etc/app.conf")["dependencies"] = dependencies
                self.assertBlocked(self.evaluate(plan=plan), CODE_INVALID_DEPENDENCY)

    def test_duplicate_rollback_paths_are_refused(self):
        self.plan["steps"].append(copy.deepcopy(self.plan["steps"][0]))
        self.assertBlocked(self.evaluate(), CODE_DUPLICATE_STEP)

    def test_invalid_step_paths_and_malformed_step_records_are_refused(self):
        plan = copy.deepcopy(self.plan)
        plan["steps"].append("not-a-mapping")
        self.assertBlocked(self.evaluate(plan=plan), CODE_INVALID_STEP)
        for path in ("/etc/app.conf", "../app.conf", "etc//app.conf", "C:/app.conf"):
            with self.subTest(path=path):
                plan = copy.deepcopy(self.plan)
                self.step(plan, "etc/app.conf")["path"] = path
                self.assertBlocked(self.evaluate(plan=plan), CODE_INVALID_STEP)

    def test_invalid_forward_checksum_is_refused_before_any_application(self):
        self.step(self.plan, "etc/app.conf")["from_sha256"] = "xyz"
        decision = self.evaluate()
        self.assertBlocked(decision, CODE_INVALID_STEP_CHECKSUM)
        self.assertFalse(decision.approved)

    def test_repeated_evaluation_is_deterministic(self):
        first = self.evaluate().as_dict()
        second = self.evaluate().as_dict()
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
