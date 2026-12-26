"""Tests for the V27 R07 cross-module smoke harness.

Dimensions covered (all local, deterministic, zero skips):

* real repo       -- nominal matrix over the five referenced candidate modules.
* determinism     -- two runs render byte-identical canonical JSON.
* no mutation     -- the repo candidate tree and the scratch copy are unchanged
                     and gain no bytecode residue.
* absent modules  -- required absence is INCOMPATIBLE; optional absence is
                     ABSENT_OPTIONAL, never a fully-PASS or qualified matrix.
* broken modules  -- unhandled exceptions, drifted signatures, non-callables,
                     missing callables and bad return schemas are reported
                     explicitly, never masked.
* cli             -- rc 0 on PASS, rc 1 with a clean JSON matrix on INCOMPATIBLE.

DEV candidate tests only: not product qualification.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parents[1]
for _p in (str(_HERE), str(_REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import v27_cross_module_smoke_harness as harness  # noqa: E402

SPECS = {spec.key: spec for spec in harness.MODULE_SPECS}
REAL_ROOT = harness.DEFAULT_REPO_ROOT

REQUIRED_KEYS = {
    harness.KEY_M01_INVENTORY,
    harness.KEY_M02_FRESHNESS,
    harness.KEY_M02_INTENT,
}
OPTIONAL_KEYS = {harness.KEY_M03_RECALL, harness.KEY_M04_BRIEF}

EDGE_INVENTORY_FRESHNESS = "m01.release_inventory->m02.source_freshness"
EDGE_INVENTORY_BRIEF = "m01.release_inventory->m04.grounded_multitool_brief"
EDGE_RECALL_FRESHNESS = "m03.memory_recall_scope->m02.source_freshness"

# Deliberately broken m03 stand-ins: the harness must report each defect.
_FAKE_HEAD = """
def normalize_terms(text):
    return ()


def parse_query(query):
    return {}


def query_identity(query):
    return "query|fake"

"""

FAKE_M03_RAISES = _FAKE_HEAD + """

def recall(memories, query):
    raise RuntimeError("boom")
"""

FAKE_M03_BAD_SCHEMA = _FAKE_HEAD + """

def recall(memories, query):
    return {"items": []}
"""

FAKE_M03_BAD_SIGNATURE = _FAKE_HEAD + """

def recall(memories):
    return {}
"""

FAKE_M03_NOT_CALLABLE = _FAKE_HEAD + """

recall = "not-callable"
"""

FAKE_M03_MISSING_CALLABLE = """

def normalize_terms(text):
    return ()


def parse_query(query):
    return {}


def recall(memories, query):
    return {}
"""


def _snapshot(root: Path) -> dict:
    """Map every regular file under ``root`` (excluding __pycache__) to a hash."""
    files = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            files[str(path.relative_to(root))] = hashlib.sha256(
                path.read_bytes()).hexdigest()
    return files


class ScratchRepoTestCase(unittest.TestCase):
    """Base: builds a scratch copy of the referenced modules for injection."""

    def make_repo(self, deletes=(), overrides=None):
        tmp = Path(tempfile.mkdtemp(prefix="v27-smoke-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        for spec in harness.MODULE_SPECS:
            if spec.key in deletes:
                continue
            source = REAL_ROOT / spec.relative_path
            self.assertTrue(source.is_file(), f"missing referenced file {source}")
            target = tmp / spec.relative_path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        for key, text in (overrides or {}).items():
            target = tmp / SPECS[key].relative_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        return tmp


def _entry(matrix, key):
    return next(entry for entry in matrix["modules"] if entry["key"] == key)


def _edge(matrix, name):
    return next(entry for entry in matrix["edges"] if entry["name"] == name)


def _issues_blob(entry):
    return "\n".join(entry["issues"])


def _run_matrix(argv=None, root=None):
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = harness.main(argv if argv is not None else
                          (["--root", str(root)] if root is not None else []))
    return rc, out.getvalue(), err.getvalue()


class RealRepoMatrixTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.matrix = harness.run_harness()
        cls.rendered = harness.render_json(cls.matrix)

    def test_overall_pass_with_every_entry_pass(self):
        self.assertEqual(self.matrix["overall"], harness.OVERALL_PASS)
        for entry in self.matrix["modules"] + self.matrix["edges"]:
            self.assertEqual(entry["status"], harness.STATUS_PASS, entry)
            self.assertEqual(entry["issues"], [])

    def test_matrix_identity_and_never_qualified(self):
        self.assertEqual(self.matrix["schema"], harness.MATRIX_SCHEMA)
        self.assertEqual(self.matrix["criterion_id"], harness.CRITERION_ID)
        self.assertEqual(self.matrix["refs"], list(harness.SOURCE_REFS))
        self.assertIsInstance(self.matrix["scope"], str)
        self.assertFalse(self.matrix["product_qualified"])
        self.assertFalse(self.matrix["qualification_claimed"])

    def test_module_entries_shape_and_order(self):
        entries = self.matrix["modules"]
        self.assertEqual(len(entries), len(harness.MODULE_SPECS))
        keys = [entry["key"] for entry in entries]
        self.assertEqual(keys, sorted(keys))
        for entry in entries:
            self.assertEqual(set(entry), {"key", "path", "required", "status",
                                          "issues", "metrics"})
            self.assertIn(entry["status"], harness.ENTRY_STATUSES)
            self.assertTrue(entry["path"].startswith("candidate_next/"))

    def test_required_and_optional_roles(self):
        required = {e["key"] for e in self.matrix["modules"] if e["required"]}
        optional = {e["key"] for e in self.matrix["modules"] if not e["required"]}
        self.assertEqual(required, REQUIRED_KEYS)
        self.assertEqual(optional, OPTIONAL_KEYS)

    def test_edge_entries_shape_and_order(self):
        edges = self.matrix["edges"]
        self.assertEqual([e["name"] for e in edges],
                         sorted([EDGE_INVENTORY_FRESHNESS, EDGE_INVENTORY_BRIEF,
                                 EDGE_RECALL_FRESHNESS]))
        for entry in edges:
            self.assertEqual(set(entry),
                             {"name", "from", "to", "status", "issues", "metrics"})

    def test_counts_match_entries(self):
        counts = self.matrix["counts"]
        for kind, entries in (("modules", self.matrix["modules"]),
                              ("edges", self.matrix["edges"])):
            self.assertEqual(counts[kind]["total"], len(entries))
            self.assertEqual(counts[kind]["pass"], len(entries))
            self.assertEqual(counts[kind]["absent_optional"], 0)
            self.assertEqual(counts[kind]["incompatible"], 0)

    def test_callables_all_present_and_probes_ran(self):
        for entry in self.matrix["modules"]:
            metrics = entry["metrics"]
            self.assertGreater(metrics["callables_required"], 0)
            self.assertEqual(metrics["callables_present"],
                             metrics["callables_required"], entry)
            self.assertTrue(metrics["probe_executed"], entry)

    def test_edges_actually_consumed_upstream_outputs(self):
        e1 = _edge(self.matrix, EDGE_INVENTORY_FRESHNESS)
        self.assertEqual(e1["metrics"]["consumed_external_refs"], 2)
        self.assertEqual(e1["metrics"]["accepted_evidence_refs"], 2)
        e2 = _edge(self.matrix, EDGE_RECALL_FRESHNESS)
        self.assertEqual(e2["metrics"]["consumed_recall_items"], 2)
        self.assertEqual(e2["metrics"]["accepted_evidence_refs"], 2)
        e3 = _edge(self.matrix, EDGE_INVENTORY_BRIEF)
        self.assertEqual(e3["metrics"]["consumed_inventory_files"], 3)
        self.assertEqual(e3["metrics"]["brief_claims"], 3)


class DeterminismTests(ScratchRepoTestCase):

    def test_two_runs_render_identically(self):
        first = harness.render_json(harness.run_harness())
        second = harness.render_json(harness.run_harness())
        self.assertEqual(first, second)

    def test_render_is_canonical_json(self):
        rendered = harness.render_json(harness.run_harness())
        reparsed = json.loads(rendered)
        self.assertEqual(rendered, json.dumps(reparsed, sort_keys=True,
                                              separators=(",", ":"),
                                              ensure_ascii=False))

    def test_scratch_repo_matrix_is_deterministic(self):
        root = self.make_repo()
        first = harness.render_json(harness.run_harness(str(root)))
        second = harness.render_json(harness.run_harness(str(root)))
        self.assertEqual(first, second)
        self.assertEqual(json.loads(first)["overall"], harness.OVERALL_PASS)


class NoMutationTests(ScratchRepoTestCase):

    def test_repo_candidate_tree_untouched_by_harness(self):
        tree = REAL_ROOT / "candidate_next"
        before = _snapshot(tree)
        matrix = harness.run_harness()
        after = _snapshot(tree)
        self.assertEqual(matrix["overall"], harness.OVERALL_PASS)
        self.assertEqual(before, after)

    def test_scratch_copy_untouched_and_no_bytecode_residue(self):
        root = self.make_repo()
        before = _snapshot(root)
        harness.run_harness(str(root))
        self.assertEqual(_snapshot(root), before)
        residue = [str(path) for path in root.rglob("__pycache__")]
        self.assertEqual(residue, [])

    def test_sys_modules_and_dont_write_bytecode_restored(self):
        keys_before = set(sys.modules)
        flag_before = sys.dont_write_bytecode
        harness.run_harness()
        self.assertEqual(set(sys.modules), keys_before)
        self.assertEqual(sys.dont_write_bytecode, flag_before)


class AbsentModuleTests(ScratchRepoTestCase):

    def test_absent_optional_module_is_absent_optional(self):
        root = self.make_repo(deletes={harness.KEY_M03_RECALL})
        matrix = harness.run_harness(str(root))
        entry = _entry(matrix, harness.KEY_M03_RECALL)
        self.assertEqual(entry["status"], harness.STATUS_ABSENT_OPTIONAL)
        self.assertFalse(entry["required"])
        self.assertIn("MODULE_MISSING", _issues_blob(entry))
        edge = _edge(matrix, EDGE_RECALL_FRESHNESS)
        self.assertEqual(edge["status"], harness.STATUS_ABSENT_OPTIONAL)
        self.assertIn("EDGE_ENDPOINT_ABSENT", _issues_blob(edge))
        self.assertEqual(matrix["overall"], harness.OVERALL_PARTIAL_ABSENT)

    def test_absent_optional_leaves_other_edges_running(self):
        root = self.make_repo(deletes={harness.KEY_M03_RECALL})
        matrix = harness.run_harness(str(root))
        self.assertEqual(_edge(matrix, EDGE_INVENTORY_FRESHNESS)["status"],
                         harness.STATUS_PASS)
        self.assertEqual(_edge(matrix, EDGE_INVENTORY_BRIEF)["status"],
                         harness.STATUS_PASS)

    def test_absent_m04_marks_only_its_edges(self):
        root = self.make_repo(deletes={harness.KEY_M04_BRIEF})
        matrix = harness.run_harness(str(root))
        self.assertEqual(_entry(matrix, harness.KEY_M04_BRIEF)["status"],
                         harness.STATUS_ABSENT_OPTIONAL)
        self.assertEqual(_edge(matrix, EDGE_INVENTORY_BRIEF)["status"],
                         harness.STATUS_ABSENT_OPTIONAL)
        self.assertEqual(_edge(matrix, EDGE_RECALL_FRESHNESS)["status"],
                         harness.STATUS_PASS)
        self.assertEqual(matrix["overall"], harness.OVERALL_PARTIAL_ABSENT)

    def test_all_optional_absent_never_claims_pass_or_qualification(self):
        root = self.make_repo(deletes=OPTIONAL_KEYS)
        matrix = harness.run_harness(str(root))
        self.assertEqual(matrix["counts"]["modules"]["absent_optional"], 2)
        self.assertNotEqual(matrix["overall"], harness.OVERALL_PASS)
        self.assertFalse(matrix["product_qualified"])
        self.assertFalse(matrix["qualification_claimed"])
        reparsed = json.loads(harness.render_json(matrix))
        self.assertEqual(reparsed["overall"], harness.OVERALL_PARTIAL_ABSENT)

    def test_absent_required_module_is_incompatible(self):
        root = self.make_repo(deletes={harness.KEY_M01_INVENTORY})
        matrix = harness.run_harness(str(root))
        entry = _entry(matrix, harness.KEY_M01_INVENTORY)
        self.assertEqual(entry["status"], harness.STATUS_INCOMPATIBLE)
        self.assertTrue(entry["required"])
        self.assertIn("MODULE_MISSING", _issues_blob(entry))
        for name in (EDGE_INVENTORY_FRESHNESS, EDGE_INVENTORY_BRIEF):
            edge = _edge(matrix, name)
            self.assertEqual(edge["status"], harness.STATUS_INCOMPATIBLE)
            self.assertIn("EDGE_ENDPOINT_INCOMPATIBLE", _issues_blob(edge))
        self.assertEqual(_edge(matrix, EDGE_RECALL_FRESHNESS)["status"],
                         harness.STATUS_PASS)
        self.assertEqual(matrix["overall"], harness.OVERALL_INCOMPATIBLE)


class BrokenModuleTests(ScratchRepoTestCase):

    def _broken(self, source):
        root = self.make_repo(overrides={harness.KEY_M03_RECALL: source})
        return harness.run_harness(str(root))

    def test_unhandled_exception_is_reported_not_masked(self):
        matrix = self._broken(FAKE_M03_RAISES)
        entry = _entry(matrix, harness.KEY_M03_RECALL)
        self.assertEqual(entry["status"], harness.STATUS_INCOMPATIBLE)
        blob = _issues_blob(entry)
        self.assertIn("PROBE_ERROR", blob)
        self.assertIn("RuntimeError", blob)
        self.assertIn("boom", blob)
        self.assertFalse(entry["metrics"]["probe_executed"])
        edge = _edge(matrix, EDGE_RECALL_FRESHNESS)
        self.assertEqual(edge["status"], harness.STATUS_INCOMPATIBLE)
        self.assertEqual(matrix["overall"], harness.OVERALL_INCOMPATIBLE)
        self.assertEqual(_entry(matrix, harness.KEY_M01_INVENTORY)["status"],
                         harness.STATUS_PASS)

    def test_missing_required_field_in_return_schema_detected(self):
        matrix = self._broken(FAKE_M03_BAD_SCHEMA)
        blob = _issues_blob(_entry(matrix, harness.KEY_M03_RECALL))
        self.assertIn("RETURN_SCHEMA", blob)
        for field in ("query_id", "view", "excluded", "returned", "unknown"):
            self.assertIn(field, blob)
        self.assertEqual(matrix["overall"], harness.OVERALL_INCOMPATIBLE)

    def test_signature_drift_detected(self):
        matrix = self._broken(FAKE_M03_BAD_SIGNATURE)
        entry = _entry(matrix, harness.KEY_M03_RECALL)
        blob = _issues_blob(entry)
        self.assertIn("SIGNATURE_MISMATCH", blob)
        self.assertIn("query", blob)
        self.assertFalse(entry["metrics"]["probe_executed"])
        self.assertEqual(matrix["overall"], harness.OVERALL_INCOMPATIBLE)

    def test_non_callable_public_name_detected(self):
        matrix = self._broken(FAKE_M03_NOT_CALLABLE)
        blob = _issues_blob(_entry(matrix, harness.KEY_M03_RECALL))
        self.assertIn("NOT_CALLABLE", blob)
        self.assertIn("recall", blob)
        self.assertEqual(matrix["overall"], harness.OVERALL_INCOMPATIBLE)

    def test_missing_public_callable_detected(self):
        matrix = self._broken(FAKE_M03_MISSING_CALLABLE)
        blob = _issues_blob(_entry(matrix, harness.KEY_M03_RECALL))
        self.assertIn("MISSING_CALLABLE", blob)
        self.assertIn("query_identity", blob)
        self.assertEqual(matrix["overall"], harness.OVERALL_INCOMPATIBLE)


class CliTests(ScratchRepoTestCase):

    def test_main_real_repo_rc_zero_with_json_matrix(self):
        rc, out, err = _run_matrix(root=REAL_ROOT)
        self.assertEqual(rc, 0)
        self.assertEqual(err, "")
        matrix = json.loads(out)
        self.assertEqual(matrix["overall"], harness.OVERALL_PASS)
        self.assertEqual(matrix["criterion_id"], harness.CRITERION_ID)

    def test_main_broken_repo_rc_one_clean_failure(self):
        root = self.make_repo(overrides={harness.KEY_M03_RECALL: FAKE_M03_RAISES})
        rc, out, err = _run_matrix(root=root)
        self.assertEqual(rc, 1)
        self.assertNotIn("Traceback", err)
        matrix = json.loads(out)
        self.assertEqual(matrix["overall"], harness.OVERALL_INCOMPATIBLE)
        self.assertIn("PROBE_ERROR",
                      _issues_blob(_entry(matrix, harness.KEY_M03_RECALL)))

    def test_main_optional_absent_rc_zero_with_partial_matrix(self):
        root = self.make_repo(deletes={harness.KEY_M04_BRIEF})
        rc, out, err = _run_matrix(root=root)
        self.assertEqual(rc, 0)
        matrix = json.loads(out)
        self.assertEqual(matrix["overall"], harness.OVERALL_PARTIAL_ABSENT)
        self.assertFalse(matrix["product_qualified"])


class LoaderTests(ScratchRepoTestCase):

    def test_load_module_reads_real_module_without_residue(self):
        path = REAL_ROOT / SPECS[harness.KEY_M02_INTENT].relative_path
        before = set(sys.modules)
        module = harness.load_module(path)
        self.assertTrue(callable(module.validate_structured_intent))
        self.assertEqual(set(sys.modules), before)

    def test_load_module_missing_file_raises(self):
        with self.assertRaises((ImportError, OSError, FileNotFoundError)):
            harness.load_module(REAL_ROOT / "candidate_next/nope/nope.py")


if __name__ == "__main__":
    unittest.main()
