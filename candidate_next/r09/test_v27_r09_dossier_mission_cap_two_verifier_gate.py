import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import v27_r09_dossier_mission_cap_two_verifier_gate as gate


def mission(n):
    return {"mission_id": f"M{n}", "role": "R09", "objective": f"work {n}"}


def dossier(*missions):
    return {"dossier_id": "D1", "missions": list(missions)}


class SchemaTests(unittest.TestCase):
    def test_zero_missions_is_schema_valid(self):
        self.assertEqual(gate.validate_schema(dossier()), [])

    def test_one_and_two_missions_valid(self):
        self.assertEqual(gate.validate_schema(dossier(mission(1))), [])
        self.assertEqual(gate.validate_schema(dossier(mission(1), mission(2))), [])

    def test_missing_required_key_reported(self):
        bad = {"mission_id": "M1", "role": "R09"}
        errors = gate.validate_schema(dossier(bad))
        self.assertEqual(errors, ["missions[0].objective is required"])

    def test_empty_required_value_reported(self):
        bad = {"mission_id": "", "role": "R09", "objective": "x"}
        self.assertEqual(
            gate.validate_schema(dossier(bad)),
            ["missions[0].mission_id is required"],
        )

    def test_non_object_dossier_and_non_list_missions(self):
        self.assertEqual(gate.validate_schema([]), ["dossier must be a JSON object"])
        self.assertEqual(
            gate.validate_schema({"missions": {}}),
            ["dossier.missions must be a list"],
        )

    def test_non_object_mission_reported(self):
        self.assertEqual(
            gate.validate_schema(dossier("bad")),
            ["missions[0] must be an object"],
        )


class CapTests(unittest.TestCase):
    def test_two_missions_accepted(self):
        ok, errors = gate.verify_dossier(dossier(mission(1), mission(2)))
        self.assertTrue(ok)
        self.assertEqual(errors, [])

    def test_three_missions_rejected_with_named_cap(self):
        ok, errors = gate.verify_dossier(
            dossier(mission(1), mission(2), mission(3))
        )
        self.assertFalse(ok)
        self.assertEqual(len(errors), 1)
        self.assertIn("two-mission controller cap", errors[0])
        self.assertIn("at most 2 missions (got 3)", errors[0])

    def test_schema_failure_precedes_cap_evaluation(self):
        bad = {"mission_id": "M3", "role": "R09"}
        ok, errors = gate.verify_dossier(
            dossier(mission(1), mission(2), bad)
        )
        self.assertFalse(ok)
        self.assertTrue(any("objective is required" in e for e in errors))
        self.assertFalse(any("controller cap" in e for e in errors))


class CliTests(unittest.TestCase):
    def _run(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = gate.main(args)
        return rc, out.getvalue(), err.getvalue()

    def test_cli_accepts_two_missions(self):
        with tempfile.TemporaryDirectory() as td:
            path = pathlib.Path(td) / "d.json"
            path.write_text(json.dumps(dossier(mission(1), mission(2))), encoding="utf-8")
            rc, out, err = self._run([str(path)])
        self.assertEqual(rc, 0)
        self.assertIn(gate.SCHEMA_OK, out)
        self.assertEqual(err, "")

    def test_cli_rejects_three_missions_without_ok(self):
        with tempfile.TemporaryDirectory() as td:
            path = pathlib.Path(td) / "d.json"
            path.write_text(
                json.dumps(dossier(mission(1), mission(2), mission(3))),
                encoding="utf-8",
            )
            rc, out, err = self._run([str(path)])
        self.assertNotEqual(rc, 0)
        self.assertNotIn(gate.SCHEMA_OK, out + err)
        self.assertIn("two-mission controller cap", err)

    def test_cli_missing_key_fails_without_cap_message(self):
        with tempfile.TemporaryDirectory() as td:
            path = pathlib.Path(td) / "d.json"
            path.write_text(
                json.dumps(dossier(mission(1), mission(2), {"mission_id": "M3"})),
                encoding="utf-8",
            )
            rc, out, err = self._run([str(path)])
        self.assertNotEqual(rc, 0)
        self.assertNotIn(gate.SCHEMA_OK, out)
        self.assertNotIn("controller cap", err)
        self.assertIn("role is required", err)

    def test_cli_bad_json_and_usage_fail(self):
        with tempfile.TemporaryDirectory() as td:
            path = pathlib.Path(td) / "bad.json"
            path.write_text("{", encoding="utf-8")
            rc, out, err = self._run([str(path)])
        self.assertNotEqual(rc, 0)
        self.assertNotIn(gate.SCHEMA_OK, out)
        self.assertIn("unable to load dossier", err)
        rc, out, err = self._run([])
        self.assertEqual(rc, 2)
        self.assertNotIn(gate.SCHEMA_OK, out)
        self.assertIn("usage:", err)


if __name__ == "__main__":
    unittest.main()
