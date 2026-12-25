"""Tests for the M01 isolated pure fixture consumer adapter
(candidate_next/m01/consumer_8f73b84c99a6.py). DEV_CANDIDATE_ONLY.

Required by the consumed admission contract: nominal consume of the already
verified local fixture receipt for B29-M01-ROLLBACK-CANDIDATE with preserved
original evidence digests, project/right scope, explicit unknowns and
idempotent readback; refusals for missing, revoked, stale and duplicated
sources; and structural proof that the adapter neither replays the previous
task nor performs external actions nor touches the shared runtime, and never
claims product/native qualification.
"""

from __future__ import annotations

import ast
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import consumer_8f73b84c99a6 as consumer  # noqa: E402


RECEIPT_FIXTURE = json.loads(consumer.RECEIPT_FIXTURE_JSON)
TAMPERED_TEXT = consumer.RECEIPT_FIXTURE_JSON.replace(
    consumer.CANONICAL_PROOF["receipt_sha256"], "0" * 64
)


class ConsumerAdapterTests(unittest.TestCase):
    def consume_canonical(self) -> dict:
        return consumer.consume(consumer.ReceiptSource.canonical())

    def assert_refused(self, reason: str, source, task_id=consumer.CANONICAL_TASK_ID):
        with self.assertRaises(consumer.Refusal) as ctx:
            consumer.consume(source, task_id=task_id)
        self.assertEqual(ctx.exception.reason, reason)
        return ctx.exception

    # -- nominal ------------------------------------------------------------

    def test_nominal_consume_preserves_exact_artifacts(self):
        checks = consumer.verify_embedded_fixtures()
        self.assertTrue(checks["receipt_fixture"]["verified"], checks)
        self.assertTrue(checks["negative_fixture"]["verified"], checks)
        view = self.consume_canonical()
        self.assertEqual(view["status"], "CONSUMED_LOCAL")
        self.assertEqual(view["task_id"], "B29-M01-ROLLBACK-CANDIDATE")
        self.assertEqual(view["adapter"], "candidate_next/m01/consumer_8f73b84c99a6.py")
        # original evidence digests preserved verbatim, never recomputed
        self.assertEqual(view["evidence"], {
            "fixture_source": "controller/evidence/t174267018555078-m01-ba-8064e407a9b0/receipt.json",
            "fixture_sha256": "e9700eb528a87512a25c8f8a56fec25b63100ec874150474769675051f05d422",
            "archive_library_id": "libfile_26debbba78b0819182c93ac32febee75",
            "archive_sha256": "fd9c56c070cd7ecb5493fb1d0da25d36a9bd75b279009a98fc22cefcea3f0b46",
            "log_sha256": "78cf8bc9166e0a907418a15f48d43afff27740e2a0f65b65e0a0786a2c53bdbc",
            "receipt": "B29-RECEIPT.json",
            "receipt_sha256": "6a03b8c3e33736bb6c28bd85d9ce4a6f9df79fa0ef44b18564cb1433323d5134",
            "test_count": 10,
        })
        # project/right scope preserved
        self.assertEqual(view["scope"], {
            "base_sha": "f133dc777404acd6ca827fddc4e7d1a28b7bf9ef",
            "grant_usd": 0,
            "role": "M01",
            "scope_note": "local input readiness, not product qualification",
            "scope_state": "DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED",
            "source_map_rows": ["F23", "F24", "F26"],
            "source_refs": ["PRODUCT:F23", "PRODUCT:F24", "PRODUCT:F26", "INT:INT03"],
            "state": "DONE_LOCAL",
        })
        # admission (negative evidence) consumed exactly, prohibitions preserved
        self.assertEqual(view["admission"]["scope"], "DEV_CANDIDATE_ONLY")
        self.assertEqual(view["admission"]["prohibited"], [
            "production",
            "native qualification without native test",
            "paid beyond watchdog",
            "legacy replay",
        ])
        self.assertEqual(view["admission"]["acceptance"], json.loads(consumer.NEGATIVE_FIXTURE_JSON)["acceptance"])
        self.assertEqual(view["admission"]["negative_fixture_sha256"], "a7f818e24909ee7dc2dbc60c9826898d03577323eb339265ea03ab52919c1d5e")
        # raw fixture preserved verbatim alongside the structured view
        self.assertEqual(view["raw"], RECEIPT_FIXTURE)

    def test_explicit_unknowns_preserved_not_upgraded(self):
        view = self.consume_canonical()
        self.assertEqual(view["explicit_unknown"], {
            "authoritative_live_binding": "UNKNOWN",
            "consumer_ack_upstream": "PENDING",
            "cross_platform_evidence": "UNKNOWN",
            "namespace_verified": "UNKNOWN",
            "owned_paths": "UNKNOWN",
            "product_qualified": "UNKNOWN",
        })
        dep = view["raw"]["deps"][consumer.CANONICAL_TASK_ID]
        self.assertIs(dep["authoritative_live_binding"], False)
        self.assertIs(dep["namespace_verified"], False)
        self.assertIs(dep["product_qualified"], False)
        self.assertIs(dep["do_not_replay_local"], True)
        self.assertEqual(dep["consumer_ack"], "PENDING")
        self.assertEqual(view["consumer_ack"], {
            "consumer": "M01",
            "idempotent_readback": True,
            "state": "CONSUMED_LOCAL",
            "upstream_state": "PENDING",
        })
        # never claims product/native qualification
        self.assertEqual(view["guards"]["native_or_product_qualification_claim"], "NONE")
        self.assertEqual(view["scope"]["scope_state"], "DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED")

    def test_idempotent_readback_without_source_mutation(self):
        source = consumer.ReceiptSource.canonical()
        before = source.snapshot()
        first = consumer.consume(source)
        second = consumer.consume(source)
        expected_readback = consumer.readback(first)
        self.assertEqual(consumer.readback(second), expected_readback)
        self.assertEqual(consumer.readback(consumer.consume(source)), expected_readback)
        self.assertEqual(consumer.readback(second), consumer.readback(second))
        self.assertEqual(source.snapshot(), before)
        self.assertEqual(len(source.payloads(consumer.CANONICAL_TASK_ID)), 1)
        # returned views are isolated copies: mutating one changes nothing
        first["status"] = "MUTATED"
        first["raw"]["deps"][consumer.CANONICAL_TASK_ID]["state"] = "MUTATED"
        self.assertEqual(consumer.readback(consumer.consume(source)), expected_readback)
        self.assertEqual(source.snapshot(), before)

    # -- refusals -----------------------------------------------------------

    def test_missing_source_refused(self):
        self.assert_refused(consumer.REASON_MISSING_SOURCE, consumer.ReceiptSource.empty())
        other_only = consumer.ReceiptSource({"SOME-OTHER-TASK": [consumer.RECEIPT_FIXTURE_JSON]})
        self.assert_refused(consumer.REASON_MISSING_SOURCE, other_only)

    def test_revoked_source_refused(self):
        source = consumer.ReceiptSource.canonical().with_revoked()
        exception = self.assert_refused(consumer.REASON_REVOKED_SOURCE, source)
        self.assertIn(consumer.CANONICAL_TASK_ID, str(exception))

    def test_revoked_payload_marker_refused(self):
        marked = '{"revoked":true,' + consumer.RECEIPT_FIXTURE_JSON[1:]
        source = consumer.ReceiptSource({consumer.CANONICAL_TASK_ID: [marked]})
        self.assert_refused(consumer.REASON_REVOKED_SOURCE, source)

    def test_stale_source_refused(self):
        source = consumer.ReceiptSource({consumer.CANONICAL_TASK_ID: [TAMPERED_TEXT]})
        exception = self.assert_refused(consumer.REASON_STALE_SOURCE, source)
        self.assertIn("digest drift", str(exception))

    def test_stale_reserialized_fixture_refused(self):
        reserialized = json.dumps(json.loads(consumer.RECEIPT_FIXTURE_JSON), indent=2)
        source = consumer.ReceiptSource({consumer.CANONICAL_TASK_ID: [reserialized]})
        self.assert_refused(consumer.REASON_STALE_SOURCE, source)

    def test_duplicate_receipt_refused(self):
        conflicting = consumer.ReceiptSource.canonical().with_extra_payload(TAMPERED_TEXT)
        exception = self.assert_refused(consumer.REASON_DUPLICATE_RECEIPT, conflicting)
        self.assertIn("exactly one receipt identity", str(exception))
        identical = consumer.ReceiptSource({
            consumer.CANONICAL_TASK_ID: [consumer.RECEIPT_FIXTURE_JSON, consumer.RECEIPT_FIXTURE_JSON],
        })
        self.assert_refused(consumer.REASON_DUPLICATE_RECEIPT, identical)

    def test_foreign_task_id_refused(self):
        source = consumer.ReceiptSource.canonical()
        exception = self.assert_refused(consumer.REASON_SCOPE_MISMATCH, source, task_id="B30-OTHER-TASK")
        self.assertIn(consumer.CANONICAL_TASK_ID, str(exception))

    # -- structural guarantees ----------------------------------------------

    def test_no_replay_no_new_evidence_no_shared_runtime_change(self):
        source = consumer.ReceiptSource.canonical()
        before = source.snapshot()
        view = self.consume_canonical()
        self.assertEqual(view["guards"], {
            "external_actions": "NONE_PERFORMED",
            "native_or_product_qualification_claim": "NONE",
            "replay_of_previous_task": "NOT_PERFORMED",
            "shared_runtime_changes": "NONE",
        })
        self.assertEqual(view["evidence"]["test_count"], 10)  # previous run not repeated
        self.assertEqual(source.snapshot(), before)
        self.assertEqual(len(source.payloads(consumer.CANONICAL_TASK_ID)), 1)
        # the adapter exposes no execution entry point at all
        for forbidden in ("run", "run_once", "execute", "replay", "rerun"):
            self.assertFalse(hasattr(consumer, forbidden), forbidden)

    def test_adapter_purity_no_external_action_no_shared_runtime(self):
        tree = ast.parse(Path(consumer.__file__).read_text(encoding="utf-8"))
        allowed = {"__future__", "hashlib", "json"}
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        self.assertLessEqual(imported, allowed, f"unexpected imports: {imported - allowed}")
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name):
                    self.assertNotIn(func.id, {"open", "exec", "eval", "compile", "__import__", "input", "print"}, func.id)
                if isinstance(func, ast.Attribute):
                    self.assertNotIn(func.attr, {"system", "popen", "check_output", "Popen", "run", "call", "spawn"}, func.attr)


if __name__ == "__main__":
    unittest.main()
