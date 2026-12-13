#!/usr/bin/env python3
"""M02: test pinned native configuration functions with stubbed dependencies.
No network, model, Oracle, Mac, service, or authorization. Run on a local copy
of agent/agent_init_ollama.py from Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64.
"""
import hashlib
import importlib.util
import json
import logging
import pathlib
import sys
import types
import unittest
from unittest.mock import Mock, patch

SOURCE_SHA = "169e31b5b6c0164c394e59e37dec5783ab466f4e2dce764c3befa10a155aa0d0"
SOURCE_BLOB = "b93af6a3f128c6acc0702c39a7dab21e4c62ee86"


def load_native(path):
    raw = pathlib.Path(path).read_bytes()
    if (hashlib.sha256(raw).hexdigest() != SOURCE_SHA or
            hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != SOURCE_BLOB):
        raise ValueError("SOURCE_DRIFT")
    package = types.ModuleType("agent")
    package.__path__ = []
    runtime = types.ModuleType("agent.agent_runtime_helpers")
    runtime._ra = lambda: types.SimpleNamespace(logger=logging.getLogger("m02-test"))
    metadata = types.ModuleType("agent.model_metadata")
    metadata.query_ollama_num_ctx = Mock(return_value=262144)
    transport = types.ModuleType("agent.process_transport")
    transport.is_local_server = Mock(return_value=True)
    with patch.dict(sys.modules, {"agent": package, runtime.__name__: runtime,
                                  metadata.__name__: metadata, transport.__name__: transport}):
        spec = importlib.util.spec_from_file_location("m02_exact_native", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


class NativeContext(unittest.TestCase):
    def setUp(self):
        self.mod = load_native(SOURCE)
        self.query = self.mod.query_ollama_num_ctx
        self.local = self.mod.is_local_server
        self.agent = types.SimpleNamespace(base_url="http://127.0.0.1:8081/v1", provider="custom",
                                           api_key="fixture", model="jarvis-qwen35-4b", quiet_mode=True,
                                           api_mode="chat_completions",
                                           context_compressor=types.SimpleNamespace(context_length=262144,
                                                                                   update_model=Mock()))

    def configure(self, config, context=65536):
        self.mod._configure_ollama_num_ctx(self.agent, config, context)
        return self.agent._ollama_num_ctx

    def no_detection(self):
        self.local.assert_not_called()
        self.query.assert_not_called()

    def test_explicit_matching_override_skips_detection(self):
        self.assertEqual(self.configure({"ollama_num_ctx": 65536}), 65536)
        self.no_detection()

    def test_exact_string_override_skips_detection(self):
        self.assertEqual(self.configure({"ollama_num_ctx": "65536"}), 65536)
        self.no_detection()

    def test_missing_override_invokes_detection_and_caps(self):
        self.assertEqual(self.configure({}), 65536)
        self.local.assert_called_once_with(self.agent.base_url, self.agent.provider)
        self.query.assert_called_once_with(self.agent.model, self.agent.base_url, api_key="fixture")

    def test_invalid_override_invokes_detection_and_does_not_cap(self):
        self.assertEqual(self.configure({"ollama_num_ctx": "bad"}), 262144)
        self.query.assert_called_once()

    def test_zero_skips_detection_but_not_usable(self):
        self.assertEqual(self.configure({"ollama_num_ctx": 0}), 0)
        self.no_detection()

    def test_negative_skips_detection_but_not_usable(self):
        self.assertEqual(self.configure({"ollama_num_ctx": -1}), -1)
        self.no_detection()

    def test_boolean_coerced_to_one(self):
        self.assertEqual(self.configure({"ollama_num_ctx": True}), 1)
        self.no_detection()

    def test_explicit_above_context_not_capped(self):
        self.assertEqual(self.configure({"ollama_num_ctx": 131072}), 131072)
        self.no_detection()

    def test_nonlocal_without_override_skips_query(self):
        self.local.return_value = False
        self.assertIsNone(self.configure({}))
        self.query.assert_not_called()

    def test_detection_failure_caught(self):
        self.query.side_effect = RuntimeError("stub refusal")
        self.assertIsNone(self.configure({}))
        self.query.assert_called_once()

    def test_compressor_clamped_to_exact_positive_override(self):
        self.configure({"ollama_num_ctx": 65536})
        self.mod._clamp_compressor_to_ollama_num_ctx(self.agent)
        self.agent.context_compressor.update_model.assert_called_once_with(
            model=self.agent.model, context_length=65536, base_url=self.agent.base_url,
            api_key=self.agent.api_key, provider=self.agent.provider, api_mode=self.agent.api_mode)
        self.no_detection()

    def test_compressor_never_expanded(self):
        self.agent.context_compressor.context_length = 32768
        self.configure({"ollama_num_ctx": 65536})
        self.mod._clamp_compressor_to_ollama_num_ctx(self.agent)
        self.agent.context_compressor.update_model.assert_not_called()
        self.no_detection()

    def test_compressor_not_clamped_for_zero(self):
        self.configure({"ollama_num_ctx": 0})
        self.mod._clamp_compressor_to_ollama_num_ctx(self.agent)
        self.agent.context_compressor.update_model.assert_not_called()

    def test_source_drift_refused(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "agent_init_ollama.py"
            path.write_bytes(pathlib.Path(SOURCE).read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "SOURCE_DRIFT"):
                load_native(path)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: test_native_ctx.py PATH_TO_PINNED_SOURCE")
    SOURCE = sys.argv[1]
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(NativeContext))
    print(json.dumps({"scope": "native_functions_stub_dependencies_only", "source_blob": SOURCE_BLOB,
                      "source_sha256": SOURCE_SHA, "tests_run": result.testsRun,
                      "failures": len(result.failures), "errors": len(result.errors),
                      "runtime_qualified": False, "execution_authorized": False}, sort_keys=True))
    raise SystemExit(0 if result.wasSuccessful() else 1)
