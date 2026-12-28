"""Positive and negative tests for the M02 preclaim readback scope component.

Covers the three acceptance dimensions: the included data (exactly the
versioned 15-field M02 projection), the omitted data (named, never a value,
never an empty confirmation) and the exact mission perimeter. Negative
cases include tampered projections, authority rewrites, scope rewrites,
extended/incomplete records and contract drift.
"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import owner_1227h_advisory_preclaim_m02_readback_scope as mod
from jarvis.core import Refusal, canonical, digest
from jarvis.m03_advisory_preclaim import M02_FIELDS, SCHEMA, for_m02

EXPECTED_OMITTED = {
    "authority", "authority_granted", "basis_verified_by_projection",
    "controller_instance", "eligible_as_mission_result", "lease_issued",
    "planned_observations", "projection_sha256", "schema", "scope",
    "snapshot_event_count", "source_kind",
}

EXPECTED_SCOPE = {
    "target_role": "M02",
    "advisory_schema": SCHEMA,
    "scope": "POINT_IN_TIME_ADVICE_ONLY",
    "authority": "NONE",
    "authority_granted": False,
    "lease_issued": False,
    "eligible_as_mission_result": False,
    "execution_input": False,
    "source_kind": "SYNTHETIC_GIT_FIXTURE",
}


def leaves(value):
    """Every key and scalar reachable inside a readback payload."""
    if isinstance(value, dict):
        out = []
        for key, item in value.items():
            out.append(key)
            out.extend(leaves(item))
        return out
    if isinstance(value, (list, tuple)):
        out = []
        for item in value:
            out.extend(leaves(item))
        return out
    return [value]


class ReadbackScope(unittest.TestCase):
    def setUp(self):
        self.view = mod.synthetic_view()
        self.rb = mod.readback(self.view)

    # ------------------------------------------------------------------
    # Positive: included data
    # ------------------------------------------------------------------

    def test_synthetic_view_satisfies_the_real_for_m02_contract(self):
        projection = for_m02(self.view)
        self.assertEqual(tuple(projection), M02_FIELDS)
        self.assertEqual(len(projection), 15)

    def test_view_fields_partition_m02_from_omitted(self):
        self.assertEqual(len(M02_FIELDS), 15)
        self.assertTrue(frozenset(M02_FIELDS) < mod.VIEW_FIELDS)
        self.assertEqual(len(mod.VIEW_FIELDS), 27)
        self.assertEqual(mod.VIEW_FIELDS - set(M02_FIELDS), EXPECTED_OMITTED)

    def test_included_is_exactly_the_m02_view(self):
        self.assertEqual(self.rb["included"], for_m02(self.view))
        self.assertEqual(list(self.rb["included"]), list(M02_FIELDS))
        self.assertEqual(set(self.rb["included"]), set(M02_FIELDS))
        self.assertFalse(set(self.rb["included"]) & EXPECTED_OMITTED)

    def test_field_accessor_returns_every_included_value(self):
        for name in M02_FIELDS:
            with self.subTest(name=name):
                self.assertEqual(mod.field(self.view, name), self.view[name])

    # ------------------------------------------------------------------
    # Positive: omitted data
    # ------------------------------------------------------------------

    def test_omitted_fields_are_named_and_never_empty(self):
        self.assertEqual(set(self.rb["omitted"]), EXPECTED_OMITTED)
        self.assertEqual(list(self.rb["omitted"]), sorted(EXPECTED_OMITTED))
        for name, marker in self.rb["omitted"].items():
            with self.subTest(name=name):
                self.assertEqual(marker, mod.OMITTED_STATE)
                self.assertNotEqual(marker, "")
                self.assertIsNotNone(marker)

    def test_no_omitted_record_value_leaks_anywhere_in_the_readback(self):
        probes = (
            self.view["controller_instance"],
            self.view["snapshot_event_count"],
            self.view["planned_observations"],
            self.view["projection_sha256"],
        )
        items = leaves(self.rb)
        for probe in probes:
            with self.subTest(probe=probe):
                self.assertNotIn(probe, items)
        self.assertNotIn(self.view["controller_instance"], canonical(self.rb))
        self.assertEqual(self.rb["omitted"]["controller_instance"],
                         mod.OMITTED_STATE)

    # ------------------------------------------------------------------
    # Positive: exact mission perimeter
    # ------------------------------------------------------------------

    def test_mission_scope_is_the_exact_frozen_perimeter(self):
        self.assertEqual(self.rb["mission_scope"], EXPECTED_SCOPE)
        self.assertEqual(self.rb["schema"], mod.READBACK_SCHEMA)
        scope = self.rb["mission_scope"]
        self.assertEqual(scope["scope"], "POINT_IN_TIME_ADVICE_ONLY")
        self.assertEqual(scope["authority"], "NONE")
        self.assertFalse(scope["authority_granted"])
        self.assertFalse(scope["lease_issued"])
        self.assertFalse(scope["eligible_as_mission_result"])
        self.assertFalse(scope["execution_input"])

    def test_readback_is_a_pure_point_in_time_read(self):
        before = canonical(self.view)
        mod.readback(self.view)
        mod.field(self.view, "task_id")
        self.assertEqual(canonical(self.view), before)

    def test_readback_digest_binds_the_payload(self):
        self.assertEqual(self.rb, mod.readback(mod.synthetic_view()))
        payload = {k: v for k, v in self.rb.items()
                   if k != "readback_sha256"}
        self.assertEqual(self.rb["readback_sha256"],
                         digest(canonical(payload).encode("utf-8")))
        other = mod.readback(mod.synthetic_view(generation=1))
        self.assertNotEqual(self.rb["readback_sha256"],
                            other["readback_sha256"])

    def test_candidate_executes_standalone(self):
        proc = subprocess.run(
            [sys.executable, str(_HERE / "owner_1227h_advisory_preclaim_m02_readback_scope.py")],
            capture_output=True, text=True, timeout=30, cwd=str(_ROOT))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["schema"], mod.READBACK_SCHEMA)
        self.assertEqual(set(data["included"]), set(M02_FIELDS))
        self.assertEqual(set(data["omitted"]), EXPECTED_OMITTED)
        self.assertEqual(data["mission_scope"], EXPECTED_SCOPE)

    # ------------------------------------------------------------------
    # Negative: omitted is refused, never an empty confirmation
    # ------------------------------------------------------------------

    def test_omitted_field_request_refused_not_empty(self):
        for name in sorted(EXPECTED_OMITTED):
            with self.subTest(name=name), self.assertRaisesRegex(
                    Refusal, "FIELD_OMITTED_NOT_EMPTY"):
                mod.field(self.view, name)

    def test_field_outside_the_record_refused(self):
        for name in ("authority_token", "shell", "",
                     "controller_instance ", "grant", "project_status"):
            with self.subTest(name=name), self.assertRaisesRegex(
                    Refusal, "FIELD_OUT_OF_VIEW"):
                mod.field(self.view, name)
        for name in (42, None, ["task_id"], {"task_id": 1}):
            with self.subTest(name=name), self.assertRaisesRegex(
                    Refusal, "FIELD_NAME_SHAPE"):
                mod.field(self.view, name)

    # ------------------------------------------------------------------
    # Negative: tampered, upgraded or rewritten records
    # ------------------------------------------------------------------

    def test_tampered_projection_refused_by_readback_and_accessor(self):
        tampered = dict(self.view, phase="FAKE_PHASE")
        with self.assertRaisesRegex(Refusal, "PROJECTION_DIGEST"):
            mod.readback(tampered)
        with self.assertRaisesRegex(Refusal, "PROJECTION_DIGEST"):
            mod.field(tampered, "task_id")

    def test_authority_or_lease_upgrade_refused(self):
        for override in ({"authority": "EXECUTIVE"},
                         {"lease_issued": True},
                         {"authority_granted": True},
                         {"eligible_as_mission_result": True}):
            bad = mod.seal(dict(self.view, **override))
            with self.subTest(override=override), self.assertRaisesRegex(
                    Refusal, "PROJECTION_DIGEST"):
                mod.readback(bad)

    def test_scope_marker_rewrite_refused_even_with_valid_digest(self):
        # for_m02 does not inspect the scope marker: only this component does.
        rewritten = mod.seal(dict(self.view, scope="PERMANENT_AUTHORITY"))
        self.assertEqual(for_m02(rewritten)["task_id"], self.view["task_id"])
        with self.assertRaisesRegex(Refusal, "M03_READBACK_SCOPE_MISMATCH"):
            mod.readback(rewritten)
        with self.assertRaisesRegex(Refusal, "M03_READBACK_SCOPE_MISMATCH"):
            mod.field(rewritten, "task_id")

    def test_source_kind_rewrite_refused_even_with_valid_digest(self):
        rewritten = mod.seal(dict(self.view, source_kind="REAL_PRODUCTION"))
        self.assertEqual(for_m02(rewritten)["task_id"], self.view["task_id"])
        with self.assertRaisesRegex(Refusal, "SOURCE_KIND_MISMATCH"):
            mod.readback(rewritten)

    def test_extended_or_incomplete_record_refused(self):
        extended = mod.seal(dict(self.view, injected_command="rm -rf"))
        with self.assertRaisesRegex(Refusal, "VIEW_SHAPE"):
            mod.readback(extended)
        incomplete = dict(self.view)
        del incomplete["controller_instance"]
        with self.assertRaisesRegex(Refusal, "VIEW_SHAPE"):
            mod.readback(mod.seal(incomplete))

    def test_non_dict_view_refused(self):
        for bad in ("record", None, 5, M02_FIELDS, [self.view]):
            with self.subTest(bad=bad), self.assertRaisesRegex(
                    Refusal, "VIEW_SHAPE"):
                mod.readback(bad)

    def test_contract_drift_cannot_smuggle_or_drop_a_field(self):
        real = for_m02

        def with_extra(view):
            out = dict(real(view))
            out["diagnostic_leak"] = "leaked"
            return out

        def with_drop(view):
            out = dict(real(view))
            out.pop("phase")
            return out

        for drift in (with_extra, with_drop):
            with self.subTest(drift=drift.__name__), patch.object(
                    mod, "for_m02", drift), self.assertRaisesRegex(
                    Refusal, "INCLUDED_NOT_EXACT_M02_FIELDS"):
                mod.readback(mod.synthetic_view())


if __name__ == "__main__":
    unittest.main()
