import importlib.util, os, sys, tempfile, types, unittest
from pathlib import Path
from unittest.mock import patch

source = Path(__file__).with_name('webapp.py')
spec = importlib.util.spec_from_file_location('native_webapp', source)
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)

def forbidden(*args, **kwargs):
    raise AssertionError('unexpected build or freshness call')

class NativeRenderer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.dist = self.root / 'apps/desktop/dist-webapp'
        self.dist.mkdir(parents=True)
        # Stub only imports of the unavailable dependency closure. They fail if
        # a build/freshness path is reached. The target module is unmodified.
        cli = types.ModuleType('hermes_cli')
        sb = types.ModuleType('hermes_cli.source_build')
        sb.build_source_webapp = sb.source_build_env = sb.source_product_current = forbidden
        steward = types.ModuleType('hermes_cli.steward')
        steward.is_bundled_payload = lambda root: False
        self.mods = patch.dict(sys.modules, {'hermes_cli':cli,'hermes_cli.source_build':sb,'hermes_cli.steward':steward})
        self.mods.start(); self.addCleanup(self.mods.stop)
        self.env = patch.dict(os.environ, {}, clear=True)
        self.env.start(); self.addCleanup(self.env.stop)

    def index(self):
        (self.dist/'index.html').write_text('<script src="/assets/missing.js"></script>')

    def test_skip_missing_index_refused(self):
        with self.assertRaises(w.WebappBuildError): w.prepare_webapp_renderer(self.root, skip_build=True)

    def test_packaged_missing_index_refused(self):
        os.environ[w.DIST_ENV] = str(self.dist)
        with self.assertRaises(w.WebappBuildError): w.prepare_webapp_renderer(self.root)

    def test_packaged_force_refused(self):
        self.index(); os.environ[w.DIST_ENV] = str(self.dist)
        with self.assertRaises(w.WebappBuildError): w.prepare_webapp_renderer(self.root, force=True)

    def test_missing_index_not_marked(self):
        self.assertFalse(w.mark_webapp_stale(self.root))
        self.assertFalse(w.webapp_bundle_stale(self.dist))

    def test_local_marker_real(self):
        self.index(); self.assertTrue(w.mark_webapp_stale(self.root))
        self.assertTrue(w.webapp_bundle_stale(self.dist))
        w._clear_stale_mark(self.dist)
        self.assertFalse(w.webapp_bundle_stale(self.dist))

    def test_packaged_marker_not_mutated(self):
        self.index(); os.environ[w.DIST_ENV] = str(self.dist)
        self.assertFalse(w.mark_webapp_stale(self.root))
        self.assertFalse(w.webapp_bundle_stale(self.dist))

    def test_counterexample_skip_accepts_incomplete(self):
        self.index(); self.assertTrue(w.mark_webapp_stale(self.root))
        self.assertEqual(w.prepare_webapp_renderer(self.root, skip_build=True), self.dist)
        self.assertFalse((self.dist/'assets/missing.js').exists())
        self.assertTrue(w.webapp_bundle_stale(self.dist))
        self.assertFalse((self.root/w._LOCK_NAME).exists())

    def test_counterexample_packaged_accepts_incomplete(self):
        self.index(); os.environ[w.DIST_ENV] = str(self.dist)
        self.assertEqual(w.prepare_webapp_renderer(self.root), self.dist)
        self.assertFalse((self.dist/'assets/missing.js').exists())
        self.assertFalse((self.dist/'hermes-build.json').exists())
        self.assertFalse((self.root/w._LOCK_NAME).exists())

if __name__ == '__main__': unittest.main(verbosity=2)
