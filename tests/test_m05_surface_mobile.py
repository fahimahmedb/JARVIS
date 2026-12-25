"""Structural M05 mobile surface checks; no browser, network, app build or device claim."""
import contextlib
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


m05 = load("m05_mobile_readback_response", ROOT / "dev/m05/mobile_readback_response.py")
DESIGN = ROOT / "docs/m05/20261224"
NODE_SUITE = ROOT / "tests/mobile_readback_ui.cjs"
APP = ROOT / "deploy/conversation/app.js"


HTML = b"<!doctype html><html><body>original</body></html>"
DIGEST = hashlib.sha256(HTML).hexdigest()


def scope(**overrides):
    values = dict(
        recipient="owner-01",
        request_id="req-01",
        attempt=1,
        stop_epoch=4,
        projection_sha256=DIGEST,
        stopped=False,
    )
    values.update(overrides)
    return m05.ReadScope(**values)


class ReadbackSurface(unittest.TestCase):
    def test_hidden_when_scope_is_missing_or_invalid(self):
        result = m05.read_response(
            "req-01",
            authorized_scope=lambda: None,
            load_candidate=lambda s: self.fail("must not load"),
        )
        self.assertEqual(result.status, 404)
        self.assertEqual(result.body, m05.NOT_FOUND)
        self.assertIsNone(result.scope)
        self.assertIn(("Content-Type", "text/plain; charset=utf-8"), result.headers)
        self.assertIn(("Cache-Control", "private, no-store, max-age=0"), result.headers)

    def test_stopped_scope_never_loads_candidate(self):
        result = m05.read_response(
            "req-01",
            authorized_scope=lambda: scope(stopped=True),
            load_candidate=lambda s: self.fail("must not load"),
        )
        self.assertEqual(result.status, 200)
        self.assertEqual(result.body, m05.NO_RESULT)
        self.assertEqual(result.scope, scope(stopped=True))

    def test_verified_candidate_returns_immutable_original_bytes(self):
        current = scope()
        result = m05.read_response(
            "req-01",
            authorized_scope=lambda: scope(),
            load_candidate=lambda s: m05.Candidate(s, HTML),
        )
        self.assertEqual(result.status, 200)
        self.assertEqual(result.body, HTML)
        self.assertEqual(result.scope, current)

    def test_scope_change_or_digest_mismatch_yields_withheld_screen(self):
        initial = scope()
        changed = m05.read_response(
            "req-01",
            authorized_scope=iter([initial, scope(attempt=2)]).__next__,
            load_candidate=lambda s: m05.Candidate(s, HTML),
        )
        self.assertEqual(changed.body, m05.NO_RESULT)
        mismatch = m05.read_response(
            "req-01",
            authorized_scope=lambda: initial,
            load_candidate=lambda s: m05.Candidate(s, HTML + b" "),
        )
        self.assertEqual(mismatch.body, m05.NO_RESULT)

    def test_finish_rechecks_locked_scope_and_publishes_once(self):
        prepared = m05.Response(200, m05.SAFE_HEADERS, HTML, scope())
        published = []
        latest = scope(stopped=True)

        @contextlib.contextmanager
        def locked():
            yield latest

        result = m05.finish_response(
            "req-01",
            prepared,
            locked_scope=locked,
            publish=lambda response: published.append(response) or "sent",
        )
        self.assertEqual(result, "sent")
        self.assertEqual(len(published), 1)
        self.assertEqual(published[0].body, m05.NO_RESULT)


class IntegratedSurfaceFiles(unittest.TestCase):
    def test_node_suite_targets_shipped_handlers(self):
        source = NODE_SUITE.read_text()
        self.assertTrue(APP.is_file())
        self.assertIn("'../deploy/conversation/app.js'", source)
        self.assertEqual(source.count("\ntest("), 5)

    def test_recovery_pointer_contains_only_correlation(self):
        source = APP.read_text()
        self.assertIn("JSON.stringify({cid:x.cid,tid:x.tid})", source)
        self.assertIn("if(existing){unconfirmed=existing;cid=existing.cid;await read();return;}", source)
        self.assertIn("if(busy||pending||unconfirmed)return;", source)

    def test_design_delta_crosswalk_and_journal_are_joined(self):
        delta = json.loads((DESIGN / "immersive-delta.json").read_text())
        crosswalk = json.loads((DESIGN / "contracts-crosswalk.json").read_text())
        self.assertEqual(delta["baseline_unchanged"], {"sfd": 44, "views": 184, "transitions": 769, "requirements": 628})
        self.assertEqual(
            delta["status"], "PROPOSED_DESIGN_UNAPPROVED_NO_AUDIO_NO_POST_NO_BUILD"
        )
        self.assertEqual(crosswalk["status"], "DESIGN_ONLY_CANDIDATE_COMPOSITION_NO_APP_BUILD_NO_PROD")
        self.assertEqual(crosswalk["contract_count"], len(crosswalk["contracts"]))
        self.assertEqual((crosswalk["contract_count"], crosswalk["interface_count"]), (25, 13))
        journal = (DESIGN / "JOURNAL.md").read_text()
        self.assertIn("f133dc777404acd6ca827fddc4e7d1a28b7bf9ef", journal)
        self.assertIn("Delta immersion distinct", journal)
        self.assertIn("18/18", journal)
        self.assertIn("Aucun appel de modèle", journal)


if __name__ == "__main__":
    unittest.main(verbosity=2)
