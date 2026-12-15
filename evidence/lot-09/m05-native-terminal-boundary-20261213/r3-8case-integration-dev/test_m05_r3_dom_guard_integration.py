import ast, hashlib, pathlib, re, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
R3 = ROOT / "m05-native-consultation-build-tmpfs-r3.py"
CANDIDATE = ROOT / "native-build-consumer-boundary-dev" / "dom_report_candidate.py"
HISTORICAL = ROOT / "native-build-consumer-boundary-dev" / "historical_dom_guard.py"
SUITE = ROOT / "consultation-common-page-cuts-dev" / "m05-consultation-view.test.tsx"
HELPER = ROOT / "consultation-known-lf-anchor-dev" / "m05-consultation-summary.ts"
PATH = "/synthetic/src/apps/desktop/src/app/shell/m05-consultation-view.test.tsx"

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def assignment(tree, name):
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return node
    raise AssertionError("MISSING_ASSIGNMENT_" + name)

def function(tree, name):
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError("MISSING_FUNCTION_" + name)

def embedded_runner(source):
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "write_text" and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and "DOM_TITLES" in node.args[0].value):
            return node.args[0].value
    raise AssertionError("EMBEDDED_RUNNER_NOT_FOUND")

def load_namespace(source, include_pins=False):
    tree = ast.parse(source)
    nodes = []
    if include_pins:
        nodes.append(assignment(tree, "pins"))
    nodes.extend([assignment(tree, "DOM_TITLES"), function(tree, "dom_report_ok")])
    ns = {}
    module = ast.Module(body=nodes, type_ignores=[])
    exec(compile(module, "<r3-dom-guard>", "exec"), ns)
    return ns, tree

def make_report(titles):
    n = len(titles)
    return {
        "success": True, "numTotalTests": n, "numPassedTests": n,
        "numFailedTests": 0, "numPendingTests": 0, "numTodoTests": 0,
        "testResults": [{
            "name": PATH, "status": "passed",
            "assertionResults": [{"title": t, "status": "passed"} for t in titles],
        }],
    }

class R3DomGuardIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.outer_source = R3.read_text()
        cls.outer_tree = ast.parse(cls.outer_source)
        cls.runner_source = embedded_runner(cls.outer_source)
        cls.runner_ns, cls.runner_tree = load_namespace(cls.runner_source, include_pins=True)
        cls.candidate_source = CANDIDATE.read_text()
        cls.candidate_ns, cls.candidate_tree = load_namespace(cls.candidate_source)
        cls.historical_tree = ast.parse(HISTORICAL.read_text())
        cls.old_titles = ast.literal_eval(assignment(cls.historical_tree, "DOM_TITLES").value)
        cls.suite_source = SUITE.read_text()
        cls.suite_titles = re.findall(r"(?:it|test)\(\s*(['\"])(.*?)\1", cls.suite_source, re.S)

    def test_outer_and_embedded_runner_compile_without_execution(self):
        compile(self.outer_source, str(R3), "exec")
        compile(self.runner_source, "<embedded-runner>", "exec")

    def test_embedded_guard_ast_matches_candidate(self):
        self.assertEqual(ast.dump(function(self.runner_tree, "dom_report_ok"), include_attributes=False),
                         ast.dump(function(self.candidate_tree, "dom_report_ok"), include_attributes=False))
        self.assertEqual(ast.literal_eval(assignment(self.runner_tree, "DOM_TITLES").value),
                         ast.literal_eval(assignment(self.candidate_tree, "DOM_TITLES").value))

    def test_current_suite_has_exact_eight_titles(self):
        self.assertEqual(len(self.suite_titles), 8)
        self.assertEqual(set(t[1] for t in self.suite_titles), self.runner_ns["DOM_TITLES"])

    def test_exact_eight_report_accepted(self):
        self.assertTrue(self.runner_ns["dom_report_ok"](make_report(sorted(self.runner_ns["DOM_TITLES"])), PATH))

    def test_historical_three_report_rejected(self):
        self.assertEqual(len(self.old_titles), 3)
        self.assertFalse(self.runner_ns["dom_report_ok"](make_report(sorted(self.old_titles)), PATH))

    def test_partial_seven_rejected(self):
        self.assertFalse(self.runner_ns["dom_report_ok"](make_report(sorted(self.runner_ns["DOM_TITLES"])[:-1]), PATH))

    def test_extra_ninth_rejected(self):
        self.assertFalse(self.runner_ns["dom_report_ok"](make_report(sorted(self.runner_ns["DOM_TITLES"])+["unexpected"]), PATH))

    def test_duplicate_title_rejected(self):
        titles = sorted(self.runner_ns["DOM_TITLES"])
        titles[-1] = titles[0]
        self.assertFalse(self.runner_ns["dom_report_ok"](make_report(titles), PATH))

    def test_wrong_file_and_multiple_files_rejected(self):
        report = make_report(sorted(self.runner_ns["DOM_TITLES"]))
        report["testResults"][0]["name"] = PATH + ".other"
        self.assertFalse(self.runner_ns["dom_report_ok"](report, PATH))
        report = make_report(sorted(self.runner_ns["DOM_TITLES"]))
        report["testResults"].append(dict(report["testResults"][0]))
        self.assertFalse(self.runner_ns["dom_report_ok"](report, PATH))

    def test_boolean_and_wrong_type_counts_rejected(self):
        for key, value in (("numTotalTests", True), ("numPassedTests", "8"),
                           ("numFailedTests", False), ("numPendingTests", 0.0),
                           ("numTodoTests", None)):
            report = make_report(sorted(self.runner_ns["DOM_TITLES"]))
            report[key] = value
            self.assertFalse(self.runner_ns["dom_report_ok"](report, PATH))

    def test_failed_case_status_rejected(self):
        report = make_report(sorted(self.runner_ns["DOM_TITLES"]))
        report["testResults"][0]["assertionResults"][0]["status"] = "failed"
        self.assertFalse(self.runner_ns["dom_report_ok"](report, PATH))

    def test_current_source_pins(self):
        pins = self.runner_ns["pins"]
        expected = {
            "apps/desktop/src/app/shell/m05-consultation-core.ts": "b98e569f635597d8f5cf5a63660de4f85ee58592",
            "apps/desktop/src/app/shell/m05-consultation-summary.ts": "d450d8acffd4b3cc306b24f2d2bc6a281aeb682f",
            "apps/desktop/src/app/shell/m05-consultation-view.tsx": "62d7c3ea322e9371e814955e2ddcd2dfa2e29070",
            "apps/desktop/src/app/shell/m05-consultation-view.test.tsx": "37cd1147e32cc6a4ff8b5544460fb1bf3a2b7bf2",
            "apps/desktop/src/app/shell/m05-consultation-projection.fixture.json": "979100eaf07db4b9183ea510e83e01c0e26cbf1e",
        }
        self.assertEqual(len(pins), 10)
        for path, digest in expected.items():
            self.assertEqual(pins.get(path), digest, path)

    def test_overlay_source_blobs_match_pins(self):
        self.assertEqual(git_blob(HELPER.read_bytes()), "d450d8acffd4b3cc306b24f2d2bc6a281aeb682f")
        self.assertEqual(git_blob(SUITE.read_bytes()), "37cd1147e32cc6a4ff8b5544460fb1bf3a2b7bf2")

    def test_test_phase_marker_bytes_unchanged(self):
        marker = ast.literal_eval(assignment(self.outer_tree, "PHASE_MARKER").value)
        self.assertEqual(marker["test"], ("TEST_PASS", b"PASS_M05_NATIVE_CONSULTATION_DOM_TEST\n"))
        self.assertIn('write_text("PASS_M05_NATIVE_CONSULTATION_DOM_TEST\\n")', self.runner_source)

    def test_success_line_reports_eight_only(self):
        self.assertIn("PASS_M05_NATIVE_CONSULTATION_DOM_TEST 8/8", self.runner_source)
        self.assertNotIn("PASS_M05_NATIVE_CONSULTATION_DOM_TEST 3/3", self.runner_source)

if __name__ == "__main__":
    unittest.main(verbosity=2)
