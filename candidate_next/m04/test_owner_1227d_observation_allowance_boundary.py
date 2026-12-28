"""Positive and negative boundary tests for the local ObservationAllowance candidate."""
import pathlib
import socket
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from jarvis import m04_mission
from jarvis.core import Refusal, digest
from jarvis.document_bundle_fixture import encoded
from jarvis.document_observation_budget import ObservationAllowance

from owner_1227d_observation_allowance_boundary import (
    LocalObservationAllowance,
    project_observation_allowance,
    validate_compatibility_sha256,
    validate_planned,
    verify_local_allowance,
)


class ObservationAllowanceBoundaryTests(unittest.TestCase):
    def compatibility(self, planned, **extra):
        value = {
            "observations": planned,
            "authority_granted": False,
            "profile_sha256": "6e726098a3e71ac40bb0a0cc117217aba70b5b34b7675a9142e007915764c415",
            "envelope_sha256": "a" * 64,
        }
        value.update(extra)
        return value

    def test_bounds_one_and_128_are_accepted_and_match_versioned_contract(self):
        for planned in (1, 128):
            local = project_observation_allowance(planned, self.compatibility(planned))
            self.assertEqual(local.planned, planned)
            self.assertEqual(local.planned_observations, planned)
            self.assertEqual(len(local.compatibility_sha256), 64)
            actual = local.as_observation_allowance()
            self.assertIs(type(actual), ObservationAllowance)
            self.assertEqual(actual.planned, local.planned)
            self.assertEqual(actual.compatibility_sha256, local.compatibility_sha256)

    def test_compatibility_digest_is_exact_canonical_sha256_and_distinct_from_planned(self):
        for planned in (1, 7, 128):
            compatibility = self.compatibility(planned)
            local = project_observation_allowance(planned, compatibility)
            self.assertEqual(local.compatibility_sha256, digest(encoded(compatibility)))
            self.assertNotEqual(local.compatibility_sha256, str(planned))
            self.assertNotEqual(local.compatibility_sha256,
                                digest(encoded({"observations": planned})))
            self.assertNotEqual(local.compatibility_sha256, format(planned, "x"))

    def test_digest_binds_full_compatibility_content_not_only_quantity(self):
        first = project_observation_allowance(5, self.compatibility(5))
        reordered = {
            "envelope_sha256": "a" * 64,
            "profile_sha256": self.compatibility(5)["profile_sha256"],
            "authority_granted": False,
            "observations": 5,
        }
        same = project_observation_allowance(5, reordered)
        changed = project_observation_allowance(5, self.compatibility(5, envelope_sha256="b" * 64))
        self.assertEqual(first.compatibility_sha256, same.compatibility_sha256)
        self.assertNotEqual(first.compatibility_sha256, changed.compatibility_sha256)

    def test_refuses_bool_zero_129_and_out_of_schema_planned_values(self):
        for bad in (True, False, 0, -1, 129, 256):
            with self.assertRaisesRegex(Refusal, "BATCH_ALLOWANCE_SCHEMA"):
                validate_planned(bad)
            with self.assertRaisesRegex(Refusal, "BATCH_ALLOWANCE_SCHEMA"):
                LocalObservationAllowance(bad, "a" * 64)
            with self.assertRaises(Refusal):
                project_observation_allowance(bad, self.compatibility(bad))
        for bad in (1.0, "1", None, [], object()):
            with self.assertRaisesRegex(Refusal, "BATCH_ALLOWANCE_SCHEMA"):
                LocalObservationAllowance(bad, "a" * 64)

    def test_refuses_non_canonical_or_invalid_fingerprints(self):
        bad_fingerprints = (
            "A" * 64,                  # uppercase
            "a" * 63,                  # too short
            "a" * 65,                  # too long
            "a" * 64 + "\n",           # trailing newline
            " " + "a" * 64,            # leading whitespace
            "a" * 32 + "-" + "a" * 31,  # non-hex separator
            "g" * 64,                  # non-hex letter
            "0x" + "a" * 62,           # prefix instead of hex64
            "a" * 64 + " ",            # trailing whitespace
        )
        for bad in bad_fingerprints:
            with self.assertRaisesRegex(Refusal, "BATCH_ALLOWANCE_SCHEMA"):
                validate_compatibility_sha256(bad)
            with self.assertRaisesRegex(Refusal, "BATCH_ALLOWANCE_SCHEMA"):
                LocalObservationAllowance(1, bad)
        for bad in (None, 1, b"a" * 64, ["a" * 64]):
            with self.assertRaisesRegex(Refusal, "BATCH_ALLOWANCE_SCHEMA"):
                LocalObservationAllowance(1, bad)

    def test_versioned_contract_refuses_the_same_bad_boundary_values(self):
        for bad in (True, False, 0, 129):
            with self.assertRaises(Refusal):
                ObservationAllowance(bad, "a" * 64)
        for bad in ("A" * 64, "a" * 63, "g" * 64, "a" * 64 + "\n"):
            with self.assertRaises(Refusal):
                ObservationAllowance(1, bad)

    def test_projection_refuses_mismatched_or_malformed_compatibility(self):
        with self.assertRaisesRegex(Refusal, "BATCH_BUDGET_PLAN_CHANGED"):
            project_observation_allowance(5, self.compatibility(6))
        with self.assertRaisesRegex(Refusal, "BATCH_BUDGET_PLAN_CHANGED"):
            project_observation_allowance(1, {"observations": True})
        with self.assertRaisesRegex(Refusal, "BATCH_BUDGET_PLAN_CHANGED"):
            project_observation_allowance(5, {"other": 5})
        with self.assertRaisesRegex(Refusal, "BATCH_BUDGET_PLAN_CHANGED"):
            project_observation_allowance(5, "not-a-dict")
        with self.assertRaisesRegex(Refusal, "BATCH_BUDGET_PLAN_CHANGED"):
            project_observation_allowance(5, self.compatibility(5, unsupported=object()))

    def test_verify_detects_changed_compatibility_and_wrong_type(self):
        compatibility = self.compatibility(3)
        local = project_observation_allowance(3, compatibility)
        self.assertTrue(verify_local_allowance(local, compatibility))
        with self.assertRaisesRegex(Refusal, "D04_ALLOWANCE_CHANGED"):
            verify_local_allowance(local, self.compatibility(3, envelope_sha256="b" * 64))
        with self.assertRaisesRegex(Refusal, "BATCH_ALLOWANCE_SCHEMA"):
            verify_local_allowance(ObservationAllowance(3, local.compatibility_sha256), compatibility)

    def test_no_observation_call_network_or_authority_is_inferred(self):
        compatibility = self.compatibility(4)
        with patch.object(socket.socket, "connect", side_effect=AssertionError("network forbidden")), \
                patch.object(m04_mission, "consume_profiled", side_effect=AssertionError("reader forbidden")), \
                patch.object(m04_mission, "observation_plan", side_effect=AssertionError("planner forbidden")):
            local = project_observation_allowance(4, compatibility)
            self.assertTrue(verify_local_allowance(local, compatibility))
            self.assertFalse(local.authority_granted)
            self.assertFalse(local.call_authorized)
            self.assertIs(local.authority_granted, False)
            self.assertIs(local.call_authorized, False)
            actual = local.as_observation_allowance()
            self.assertEqual(actual.planned, 4)


if __name__ == "__main__":
    unittest.main()
