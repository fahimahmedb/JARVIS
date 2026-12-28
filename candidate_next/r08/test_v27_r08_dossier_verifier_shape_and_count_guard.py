import sys, pathlib, unittest, tempfile, json, io
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_r08_dossier_verifier_shape_and_count_guard import (
    verify_dossier, run, main, MAX_MISSIONS, MIN_MISSIONS, TITLE_MIN, TITLE_MAX,
)


def _m(**kw):
    base = dict(target_functions=["F08"], source_refs=["src/a.py"],
                integration_targets=["t/b.py"], title="Valid title text", deps=["lib"])
    base.update(kw)
    return base


class TestNominal(unittest.TestCase):
    def test_single_valid(self):
        self.assertEqual(verify_dossier({"missions": [_m()]}), [])

    def test_two_valid(self):
        self.assertEqual(verify_dossier({"missions": [_m(), _m()]}), [])

    def test_deps_optional(self):
        m = _m(); del m["deps"]
        self.assertEqual(verify_dossier({"missions": [m]}), [])

    def test_deps_empty_list(self):
        self.assertEqual(verify_dossier({"missions": [_m(deps=[])]}), [])


class TestBoundary(unittest.TestCase):
    def test_title_min_len(self):
        self.assertEqual(verify_dossier({"missions": [_m(title="A" * TITLE_MIN)]}), [])

    def test_title_max_len(self):
        self.assertEqual(verify_dossier({"missions": [_m(title="x" * TITLE_MAX)]}), [])

    def test_title_below_min(self):
        errs = verify_dossier({"missions": [_m(title="A" * (TITLE_MIN - 1))]})
        self.assertTrue(any("title" in e for e in errs))

    def test_title_above_max(self):
        errs = verify_dossier({"missions": [_m(title="x" * (TITLE_MAX + 1))]})
        self.assertTrue(any("title" in e for e in errs))

    def test_one_mission_boundary(self):
        self.assertEqual(verify_dossier({"missions": [_m()]}), [])

    def test_two_missions_boundary(self):
        self.assertEqual(verify_dossier({"missions": [_m(), _m()]}), [])


class TestNegative(unittest.TestCase):
    def test_three_missions_count_diagnostic(self):
        errs = verify_dossier({"missions": [_m()] * 3})
        self.assertTrue(any("3 entries" in e and "maximum" in e for e in errs))

    def test_four_missions_rejected(self):
        errs = verify_dossier({"missions": [_m()] * 4})
        self.assertTrue(any("4 entries" in e for e in errs))

    def test_empty_target_functions(self):
        errs = verify_dossier({"missions": [_m(target_functions=[])]})
        self.assertTrue(any("target_functions" in e for e in errs))

    def test_empty_source_refs(self):
        errs = verify_dossier({"missions": [_m(source_refs=[])]})
        self.assertTrue(any("source_refs" in e for e in errs))

    def test_empty_integration_targets(self):
        errs = verify_dossier({"missions": [_m(integration_targets=[])]})
        self.assertTrue(any("integration_targets" in e for e in errs))

    def test_deps_not_list(self):
        errs = verify_dossier({"missions": [_m(deps="oops")]})
        self.assertTrue(any("deps must be a list" in e for e in errs))

    def test_no_missions_key(self):
        errs = verify_dossier({})
        self.assertTrue(any("missing" in e for e in errs))

    def test_empty_missions_list(self):
        errs = verify_dossier({"missions": []})
        self.assertTrue(any("at least" in e for e in errs))

    def test_non_dict_dossier(self):
        errs = verify_dossier([1, 2])
        self.assertTrue(any("dict" in e for e in errs))

    def test_non_dict_mission(self):
        errs = verify_dossier({"missions": ["x"]})
        self.assertTrue(any("must be a dict" in e for e in errs))

    def test_missions_not_list(self):
        errs = verify_dossier({"missions": "bad"})
        self.assertTrue(any("not a list" in e for e in errs))

    def test_missing_target_functions_key(self):
        m = _m(); del m["target_functions"]
        errs = verify_dossier({"missions": [m]})
        self.assertTrue(any("target_functions" in e for e in errs))


class TestRunAndMain(unittest.TestCase):
    def _tmp(self, data):
        f = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
        json.dump(data, f); f.close(); return f.name

    def test_run_valid(self):
        p = self._tmp({"missions": [_m()]}); r = run(p); pathlib.Path(p).unlink()
        self.assertTrue(r["valid"])

    def test_run_three_missions(self):
        p = self._tmp({"missions": [_m()] * 3}); r = run(p); pathlib.Path(p).unlink()
        self.assertFalse(r["valid"])

    def test_run_missing_file(self):
        r = run("/no_such_file.json")
        self.assertFalse(r["valid"])

    def test_run_bad_json(self):
        f = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
        f.write("{{{"); f.close(); p = f.name
        r = run(p); pathlib.Path(p).unlink()
        self.assertFalse(r["valid"])

    def test_main_valid_rc0(self):
        p = self._tmp({"missions": [_m()]})
        old = sys.stderr; sys.stderr = io.StringIO()
        rc = main(["mod", p]); sys.stderr = old; pathlib.Path(p).unlink()
        self.assertEqual(rc, 0)

    def test_main_invalid_rc1(self):
        p = self._tmp({"missions": [_m()] * 3})
        old = sys.stderr; sys.stderr = io.StringIO()
        rc = main(["mod", p]); sys.stderr = old; pathlib.Path(p).unlink()
        self.assertEqual(rc, 1)

    def test_main_no_args_rc2(self):
        old = sys.stderr; sys.stderr = io.StringIO()
        rc = main(["mod"]); sys.stderr = old
        self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
