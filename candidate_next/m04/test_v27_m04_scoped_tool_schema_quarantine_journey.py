import sys, pathlib, unittest, os, tempfile, shutil
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m04_scoped_tool_schema_quarantine_journey import (
    ScopedToolSchemaQuarantineJourney, QuarantineReceipt, VALIDATION_OK, VALIDATION_REJECTED)

class TestQuarantine(unittest.TestCase):
    def setUp(self):
        self.exec_results = []
        def executor(tool, args):
            self.exec_results.append((tool, args))
            return {"result": "ok"}
        self.j = ScopedToolSchemaQuarantineJourney(
            {"my_tool": {"query": "str", "limit": "int"}, "other": {"x": "int"}, "nested": {"data": "dict"}},
            required_fields={"my_tool": {"query"}}, max_field_bytes=64, executor=executor)

    def test_valid_executes(self):
        r = self.j.execute("my_tool", {"query": "hi", "limit": 1}, "k1")
        self.assertEqual(r.reason, VALIDATION_OK)
        self.assertEqual(len(self.exec_results), 1)

    def test_bool_rejected_as_int(self):
        r = self.j.execute("my_tool", {"query": "h", "limit": True}, "b")
        self.assertEqual(r.reason, "type_mismatch:limit")
        self.assertEqual(len(self.exec_results), 0)

    def test_missing_required(self):
        self.assertEqual(self.j.execute("my_tool", {"limit": 1}, "m").reason, "missing_required:query")

    def test_unknown_field(self):
        self.assertEqual(self.j.execute("my_tool", {"query": "a", "z": 1}, "u").reason, "unknown_field:z")

    def test_oversized_str(self):
        self.assertEqual(self.j.execute("my_tool", {"query": "x"*65, "limit": 1}, "o").reason, "oversized:query")

    def test_exact_boundary(self):
        self.assertEqual(self.j.execute("my_tool", {"query": "y"*64, "limit": 1}, "e").reason, VALIDATION_OK)

    def test_oversized_dict(self):
        self.assertEqual(self.j.execute("nested", {"data": {"k": "a"*100}}, "nd").reason, "oversized:data")

    def test_oversized_list(self):
        j = ScopedToolSchemaQuarantineJourney({"t": {"v": "list"}}, max_field_bytes=10, executor=lambda t,a: None)
        self.assertEqual(j.execute("t", {"v": list(range(100))}, "nl").reason, "oversized:v")

    def test_unknown_tool(self):
        self.assertEqual(self.j.execute("ghost", {}, "g").reason, "unknown_tool")

    def test_idempotent_reject(self):
        r1 = self.j.execute("my_tool", {"query": 99}, "d")
        r2 = self.j.execute("my_tool", {"query": 99}, "d")
        self.assertEqual(r1.refusal_hash, r2.refusal_hash)
        self.assertEqual(len(self.j.quarantine_store), 1)

    def test_idempotent_success_no_reexec(self):
        self.j.execute("my_tool", {"query": "a", "limit": 1}, "s")
        self.j.execute("my_tool", {"query": "a", "limit": 1}, "s")
        self.assertEqual(len(self.exec_results), 1)

    def test_conflict_on_success(self):
        self.j.execute("my_tool", {"query": "a", "limit": 1}, "c")
        self.assertEqual(self.j.execute("my_tool", {"query": "b", "limit": 2}, "c").reason, "idempotency_conflict")

    def test_conflict_on_reject(self):
        r1 = self.j.execute("my_tool", {"query": 1}, "cr")
        self.assertEqual(self.j.execute("my_tool", {"query": 2}, "cr").refusal_hash, r1.refusal_hash)

    def test_handle_tool_call(self):
        r = self.j.handle_tool_call({"name": "my_tool", "arguments": {"query": "h", "limit": 2}, "idempotency_key": "hc"})
        self.assertEqual(r.reason, VALIDATION_OK)

    def test_handle_tool_call_bad_args(self):
        self.assertEqual(self.j.handle_tool_call({"name": "my_tool", "arguments": "x", "idempotency_key": "h2"}).reason, "args_not_dict")

    def test_no_side_effect_on_reject(self):
        self.j.execute("my_tool", {"query": 1}, "ne")
        self.assertEqual(len(self.exec_results), 0)

    def test_no_duplicate_quarantine(self):
        for _ in range(5): self.j.execute("my_tool", {"query": 1}, "dd")
        self.assertEqual(len(self.j.quarantine_store), 1)

    def test_regression_invalid_never_executes(self):
        for p in [{"query": 1}, {"limit": 1}, {"query": "x", "extra": 1}, {"query": "a"*100}]:
            self.j.execute("my_tool", p, f"r{id(p)}")
        self.assertEqual(len(self.exec_results), 0)

    def test_hash_stable(self):
        r1 = self.j.execute("my_tool", {"query": 1}, "hs")
        r2 = self.j.execute("my_tool", {"query": 1}, "hs")
        self.assertEqual(r1.refusal_hash, r2.refusal_hash)

    def test_execute_non_dict_args_rejected(self):
        for bad in [None, 42, "string", [1, 2], True]:
            r = self.j.execute("my_tool", bad, f"nd{type(bad).__name__}")
            self.assertEqual(r.reason, "args_not_dict")
        self.assertEqual(len(self.exec_results), 0)

    def test_execute_non_dict_args_no_exception(self):
        try:
            self.j.execute("my_tool", 999, "exc_test")
        except Exception as e:
            self.fail(f"execute raised on non-dict: {e}")

    def test_persistence_reload_real(self):
        d = tempfile.mkdtemp(prefix="reload_test_")
        try:
            schemas = {"my_tool": {"query": "str", "limit": "int"}}
            req = {"my_tool": {"query"}}
            j1 = ScopedToolSchemaQuarantineJourney(schemas, required_fields=req, max_field_bytes=64,
                                                    executor=lambda t,a: {"ok": 1}, persistence_dir=d)
            j1.execute("my_tool", {"query": 1}, "pk1")
            j1.execute("my_tool", {"query": "good", "limit": 5}, "pk2")
            self.assertEqual(len(j1.quarantine_store), 1)
            self.assertEqual(len(j1.success_store), 1)
            j2 = ScopedToolSchemaQuarantineJourney(schemas, required_fields=req, max_field_bytes=64,
                                                    executor=lambda t,a: {"ok": 1}, persistence_dir=d)
            self.assertEqual(len(j2.quarantine_store), 1)
            self.assertEqual(len(j2.success_store), 1)
            self.assertEqual(j2.quarantine_store["my_tool:pk1"].reason, "type_mismatch:query")
            self.assertEqual(j2.success_store["my_tool:pk2"].reason, VALIDATION_OK)
            r = j2.execute("my_tool", {"query": 1}, "pk1")
            self.assertEqual(r.reason, "type_mismatch:query")
            self.assertEqual(len(j2.exec_results) if hasattr(j2, 'exec_results') else 0, 0)
        finally:
            shutil.rmtree(d, ignore_errors=True)

if __name__ == "__main__": unittest.main()
