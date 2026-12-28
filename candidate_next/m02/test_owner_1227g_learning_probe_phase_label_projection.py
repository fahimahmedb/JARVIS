import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import owner_1227g_learning_probe_phase_label_projection as projection

ROOT = pathlib.Path(__file__).resolve().parents[2]

TRAIN_RAW = {
    "surface": ["tid-surface", "program-surface"],
    "stock": ["tid-stock", "program-stock"],
    "charge": ["tid-charge", "program-charge"],
}


def receipt_payload(phase, *, schema=None):
    return {
        "schema": schema or projection.RECEIPT_SCHEMA,
        "phase": phase,
        "receipts": [
            {"phase": phase, "family": family, "model_calls": 0}
            for family in projection.FAMILIES
        ],
    }


class PositiveProjectionTests(unittest.TestCase):
    def test_train_raw_stdout_complete_use_not_observed(self):
        state = projection.project_step_state(
            {"train": {"rc": 0, "stdout": json.dumps(TRAIN_RAW)}},
            selected_phase="train",
        )
        self.assertEqual(state["schema"], projection.SCHEMA)
        self.assertTrue(state["selected_known"])
        self.assertEqual(state["selected_observed_status"], projection.STATUS_COMPLETE)
        self.assertTrue(state["selected_complete"])
        self.assertEqual(state["observed_status"]["train"], projection.STATUS_COMPLETE)
        self.assertEqual(
            state["observed_status"]["use"], projection.STATUS_NOT_OBSERVED
        )
        self.assertEqual(state["complete_phases"], ["train"])
        self.assertEqual(state["not_observed_phases"], ["use"])
        self.assertEqual(state["errors"], [])
        self.assertFalse(state["probe_executed"])

    def test_use_raw_empty_object_complete(self):
        state = projection.project_step_state(
            {"use": {"rc": 0, "stdout": "{}"}}, selected_phase="use"
        )
        self.assertEqual(state["selected_observed_status"], projection.STATUS_COMPLETE)
        self.assertTrue(state["selected_complete"])
        self.assertEqual(state["complete_phases"], ["use"])
        self.assertEqual(state["not_observed_phases"], ["train"])

    def test_receipt_schema_both_phases_complete(self):
        fixtures = {
            "train": {"phase": "train", "rc": 0, "payload": receipt_payload("train")},
            "use": {"phase": "use", "rc": 0, "payload": receipt_payload("use")},
        }
        state = projection.project_step_state(fixtures, selected_phase="use")
        self.assertEqual(state["complete_phases"], ["train", "use"])
        self.assertEqual(state["not_observed_phases"], [])
        self.assertEqual(state["selected_observed_status"], projection.STATUS_COMPLETE)
        self.assertTrue(state["selected_complete"])
        self.assertEqual(state["errors"], [])

    def test_list_wrappers_and_use_payload_direct(self):
        fixtures = [
            {"phase": "train", "rc": 0, "payload": TRAIN_RAW},
            {"phase": "use", "rc": 0, "payload": {}},
        ]
        state = projection.project_step_state(fixtures, selected_phase="train")
        self.assertEqual(state["complete_phases"], ["train", "use"])
        self.assertEqual(state["errors"], [])

    def test_selected_phase_separate_from_observed_status(self):
        # A complete train observation does not make a selected unknown phase
        # complete, and selection never mutates the observed status map.
        state = projection.project_step_state(
            {"train": TRAIN_RAW}, selected_phase="probe-future"
        )
        self.assertEqual(state["selected_phase"], "probe-future")
        self.assertFalse(state["selected_known"])
        self.assertEqual(state["selected_observed_status"], projection.STATUS_UNKNOWN)
        self.assertFalse(state["selected_complete"])
        self.assertEqual(state["observed_status"]["train"], projection.STATUS_COMPLETE)
        self.assertEqual(state["complete_phases"], ["train"])
        self.assertIn("UNKNOWN_PHASE", state["errors"])
        self.assertEqual(state["unknown_phases"], ["probe-future"])

    def test_selected_known_never_observed_is_not_complete(self):
        state = projection.project_step_state(
            {"train": TRAIN_RAW}, selected_phase="use"
        )
        self.assertTrue(state["selected_known"])
        self.assertEqual(
            state["selected_observed_status"], projection.STATUS_NOT_OBSERVED
        )
        self.assertFalse(state["selected_complete"])
        self.assertFalse(state["phases"]["use"]["observed"])
        self.assertFalse(state["phases"]["use"]["complete"])

    def test_empty_fixtures_nothing_complete(self):
        state = projection.project_step_state({}, selected_phase="train")
        self.assertEqual(state["complete_phases"], [])
        self.assertEqual(state["not_observed_phases"], ["train", "use"])
        self.assertEqual(
            state["selected_observed_status"], projection.STATUS_NOT_OBSERVED
        )
        self.assertFalse(state["selected_complete"])
        self.assertEqual(state["errors"], [])

    def test_concordance_reads_versioned_probe_source_without_executing(self):
        source = (
            ROOT / "deploy" / "conversation" / "learning_probe.py"
        ).read_text(encoding="utf-8")
        concordance = projection.step_contract_concordance(source)
        self.assertTrue(concordance["step_signature"])
        self.assertTrue(concordance["train_phase"])
        self.assertTrue(concordance["use_phase"])
        self.assertTrue(concordance["use_revoke"])
        self.assertTrue(concordance["stdout_json"])
        self.assertTrue(concordance["families"])
        self.assertFalse(projection.step_contract_concordance(None)["step_signature"])

    def test_module_does_not_import_or_run_probe_stack(self):
        import ast

        module_source = pathlib.Path(projection.__file__).read_text(encoding="utf-8")
        imported = set()
        for node in ast.walk(ast.parse(module_source)):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        self.assertEqual(
            imported - {"__future__", "json", "collections"}, set()
        )
        self.assertNotIn("subprocess", imported)
        self.assertNotIn("socket", imported)
        with self.assertRaises(TypeError):
            projection.project_step_state(lambda: {}, selected_phase="train")
        with self.assertRaises(TypeError):
            projection.project_step_state({}, selected_phase=lambda: "train")


class NegativeProjectionTests(unittest.TestCase):
    def test_declared_not_observed_is_not_complete(self):
        state = projection.project_step_state(
            {"train": {"observed": False, "payload": TRAIN_RAW}},
            selected_phase="train",
        )
        self.assertEqual(
            state["selected_observed_status"], projection.STATUS_NOT_OBSERVED
        )
        self.assertFalse(state["selected_complete"])
        self.assertEqual(state["complete_phases"], [])
        self.assertEqual(state["errors"], [])

    def test_unknown_fixture_phase_never_declared_complete(self):
        state = projection.project_step_state(
            {
                "train": TRAIN_RAW,
                "probe-ghost": {"rc": 0, "stdout": "{}"},
            },
            selected_phase="train",
        )
        self.assertIn("probe-ghost", state["unknown_phases"])
        self.assertIn("UNKNOWN_PHASE", state["errors"])
        self.assertEqual(state["complete_phases"], ["train"])
        self.assertNotIn("probe-ghost", state["phases"])
        self.assertNotIn("probe-ghost", state["observed_status"])

    def test_selected_none_or_non_string_not_complete(self):
        for selected in (None, 7, ("train",)):
            with self.subTest(selected=selected):
                state = projection.project_step_state(
                    {"train": TRAIN_RAW}, selected_phase=selected
                )
                self.assertFalse(state["selected_known"])
                self.assertEqual(
                    state["selected_observed_status"], projection.STATUS_UNKNOWN
                )
                self.assertFalse(state["selected_complete"])
                self.assertIn("UNKNOWN_PHASE", state["errors"])

    def test_nonzero_return_code_incomplete(self):
        state = projection.project_step_state(
            {"train": {"rc": 1, "stdout": json.dumps(TRAIN_RAW)}},
            selected_phase="train",
        )
        self.assertEqual(
            state["selected_observed_status"], projection.STATUS_INCOMPLETE
        )
        self.assertFalse(state["selected_complete"])
        self.assertIn("PHASE_RC_NONZERO", state["errors"])

    def test_malformed_json_stdout_incomplete(self):
        state = projection.project_step_state(
            {"use": {"rc": 0, "stdout": "{not-json"}}, selected_phase="use"
        )
        self.assertEqual(
            state["selected_observed_status"], projection.STATUS_INCOMPLETE
        )
        self.assertIn("MALFORMED_PAYLOAD", state["errors"])
        self.assertFalse(state["selected_complete"])

    def test_train_missing_and_extra_family_incomplete(self):
        missing = {k: v for k, v in TRAIN_RAW.items() if k != "charge"}
        state = projection.project_step_state(
            {"train": {"rc": 0, "payload": missing}}, selected_phase="train"
        )
        self.assertIn("FAMILY_OMITTED", state["errors"])
        self.assertFalse(state["selected_complete"])

        extra = dict(TRAIN_RAW, bogus=["tid", "program"])
        state = projection.project_step_state(
            {"train": {"rc": 0, "payload": extra}}, selected_phase="train"
        )
        self.assertIn("FAMILY_UNEXPECTED", state["errors"])
        self.assertFalse(state["selected_complete"])

    def test_malformed_train_result_shape_incomplete(self):
        bad = dict(TRAIN_RAW, surface=["only-one"])
        state = projection.project_step_state(
            {"train": {"rc": 0, "payload": bad}}, selected_phase="train"
        )
        self.assertIn("MALFORMED_TRAIN_RESULT", state["errors"])
        self.assertEqual(
            state["selected_observed_status"], projection.STATUS_INCOMPLETE
        )

    def test_phase_label_mismatch_between_key_and_body(self):
        state = projection.project_step_state(
            {"train": {"phase": "use", "rc": 0, "payload": {}}},
            selected_phase="train",
        )
        self.assertIn("PHASE_LABEL_MISMATCH", state["errors"])
        self.assertEqual(
            state["selected_observed_status"], projection.STATUS_INCOMPLETE
        )
        self.assertFalse(state["selected_complete"])

    def test_receipt_validation_negatives(self):
        mismatch = receipt_payload("train")
        mismatch["receipts"][0]["phase"] = "use"
        state = projection.project_step_state(
            {"train": {"rc": 0, "payload": mismatch}}, selected_phase="train"
        )
        self.assertIn("PHASE_LABEL_MISMATCH", state["errors"])
        self.assertFalse(state["selected_complete"])

        calls = receipt_payload("train")
        calls["receipts"][0]["model_calls"] = 2
        state = projection.project_step_state(
            {"train": {"rc": 0, "payload": calls}}, selected_phase="train"
        )
        self.assertIn("MODEL_CALLS_NONZERO", state["errors"])
        self.assertFalse(state["selected_complete"])

        schema = receipt_payload("train", schema="unknown/9")
        state = projection.project_step_state(
            {"train": {"rc": 0, "payload": schema}}, selected_phase="train"
        )
        self.assertIn("UNKNOWN_SCHEMA", state["errors"])
        self.assertFalse(state["selected_complete"])

        omitted = receipt_payload("train")
        omitted["receipts"] = omitted["receipts"][:1]
        state = projection.project_step_state(
            {"train": {"rc": 0, "payload": omitted}}, selected_phase="train"
        )
        self.assertIn("FAMILY_OMITTED", state["errors"])
        self.assertFalse(state["selected_complete"])

    def test_duplicate_phase_observation_incomplete(self):
        fixtures = [
            {"phase": "train", "rc": 0, "payload": TRAIN_RAW},
            {"phase": "train", "rc": 0, "payload": TRAIN_RAW},
        ]
        state = projection.project_step_state(fixtures, selected_phase="train")
        self.assertIn("DUPLICATE_PHASE_OBSERVATION", state["errors"])
        self.assertEqual(state["observed_status"]["train"], projection.STATUS_INCOMPLETE)
        self.assertFalse(state["selected_complete"])

    def test_malformed_fixture_set_not_complete(self):
        state = projection.project_step_state(42, selected_phase="train")
        self.assertEqual(state["complete_phases"], [])
        self.assertIn("MALFORMED_FIXTURE_SET", state["errors"])
        self.assertFalse(state["selected_complete"])


if __name__ == "__main__":
    unittest.main()
