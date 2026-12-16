import contextlib
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SOURCE = Path(__file__).with_name("qwen_tool_gate_source.py")
EXPECTED_SOURCE_BLOB = "91402a43d730c80a4c4a4aa6f157898a72b75329"


def git_blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_corrected_source(source_text):
    old = '''    def constant(_): raise Block("NONFINITE_JSON")
    return json.loads(s,object_pairs_hook=pairs,parse_constant=constant)'''
    new = '''    def constant(_): raise Block("NONFINITE_JSON")
    def finite_float(token):
        value=float(token)
        if not math.isfinite(value): raise Block("NONFINITE_JSON")
        return value
    return json.loads(s,object_pairs_hook=pairs,parse_constant=constant,parse_float=finite_float)'''
    if source_text.count(old) != 1:
        raise AssertionError("strict_json patch anchor not unique")
    return source_text.replace(old, new)


class RunBoundaryOverflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source_bytes = SOURCE.read_bytes()
        actual_blob = git_blob_sha(source_bytes)
        if actual_blob != EXPECTED_SOURCE_BLOB:
            raise AssertionError(f"source blob mismatch: {actual_blob}")
        cls.original = load_module(SOURCE, "qwen_tool_gate_original")
        cls.temp = tempfile.TemporaryDirectory()
        corrected_path = Path(cls.temp.name) / "qwen_tool_gate_corrected.py"
        corrected_path.write_text(make_corrected_source(source_bytes.decode("utf-8")))
        cls.corrected = load_module(corrected_path, "qwen_tool_gate_corrected")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def exercise(self, gate, raw_by_path, completion_side_effect=None):
        calls = []
        completions = []

        def fake_request(path, payload=None):
            calls.append(path)
            if path not in raw_by_path:
                raise AssertionError("unexpected request: " + path)
            return gate.strict_json(raw_by_path[path]), 0.001

        def fake_completion(_messages):
            completions.append(True)
            if completion_side_effect is not None:
                raise completion_side_effect
            raise AssertionError("completion should not be reached")

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "run.jsonl"
            stdout = io.StringIO()
            with patch.object(gate, "request", side_effect=fake_request), \
                 patch.object(gate, "completion", side_effect=fake_completion), \
                 patch.object(gate, "mem_available", return_value=8 * 1024 * 1024), \
                 contextlib.redirect_stdout(stdout):
                exit_code = gate.run(str(output))
            rows = [gate.strict_json(line) for line in output.read_text().splitlines()]
            return exit_code, calls, completions, rows

    def test_original_source_does_not_block_exponent_overflow(self):
        code, calls, completions, rows = self.exercise(
            self.original,
            {
                "/v1/models": '{"data":[{"id":"jarvis-qwen35-4b"}],"usage":{"ratio":1e9999}}',
                "/slots": '[{"n_ctx":65536}]'
            },
            completion_side_effect=self.original.Block("CONTROL_REACHED_COMPLETION")
        )
        self.assertEqual(code, 2)
        self.assertEqual(calls, ["/v1/models", "/slots"])
        self.assertEqual(completions, [True])
        self.assertEqual([row["type"] for row in rows], ["meta", "verdict"])
        self.assertEqual(rows[-1]["reason"], "CONTROL_REACHED_COMPLETION")

    def test_corrected_source_blocks_overflow_in_models_metadata(self):
        code, calls, completions, rows = self.exercise(
            self.corrected,
            {"/v1/models": '{"data":[{"id":"jarvis-qwen35-4b"}],"usage":{"ratio":1e9999}}'}
        )
        self.assertEqual(code, 2)
        self.assertEqual(calls, ["/v1/models"])
        self.assertEqual(completions, [])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["type"], "verdict")
        self.assertEqual(rows[0]["status"], "BLOCK_QWEN_TOOL_CANARY")
        self.assertEqual(rows[0]["reason"], "NONFINITE_JSON")

    def test_corrected_source_blocks_overflow_in_slot_metadata(self):
        code, calls, completions, rows = self.exercise(
            self.corrected,
            {
                "/v1/models": '{"data":[{"id":"jarvis-qwen35-4b"}]}',
                "/slots": '[{"n_ctx":65536,"ratio":-1e9999}]'
            }
        )
        self.assertEqual(code, 2)
        self.assertEqual(calls, ["/v1/models", "/slots"])
        self.assertEqual(completions, [])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["type"], "verdict")
        self.assertEqual(rows[0]["status"], "BLOCK_QWEN_TOOL_CANARY")
        self.assertEqual(rows[0]["reason"], "NONFINITE_JSON")


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False)
    raise SystemExit(0 if result.result.wasSuccessful() else 1)
