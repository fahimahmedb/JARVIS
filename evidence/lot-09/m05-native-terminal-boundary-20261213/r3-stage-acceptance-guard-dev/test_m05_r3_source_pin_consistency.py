"""M05 R3 stage-output / builder-input pin consistency tests."""
import ast
import hashlib
from pathlib import Path
import re
import unittest

BASE = Path(__file__).resolve().parents[1]
STAGE_WRITER = BASE / "m05-stage-native-tmpfs.py"
BUILDER = BASE / "m05-native-consultation-build-tmpfs-r3.py"
PATCH_FILE = BASE / "m05-native-consultation-source-overlay.patch"


def assignments(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in {"FIXTURES", "FIXTURE_PINS", "RUNNER"}:
                    out[target.id] = ast.literal_eval(node.value)
    return out


def assignment(source, name):
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError("missing assignment " + name)


def git_blob(data):
    raw = data.encode("utf-8")
    return hashlib.sha1(("blob " + str(len(raw)) + "\0").encode() + raw).hexdigest()


def builder_runner():
    tree = ast.parse(BUILDER.read_text(encoding="utf-8"), filename=str(BUILDER))
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "write_text" and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str) and "pins={" in node.args[0].value):
            return node.args[0].value
    raise AssertionError("embedded builder runner not found")


class M05R3SourcePinConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.writer = assignments(STAGE_WRITER)
        cls.fixtures = cls.writer["FIXTURES"]
        cls.fixture_pins = cls.writer["FIXTURE_PINS"]
        cls.helper = cls.fixtures["m05_prepare_source_only.py"]
        cls.helper_pins = assignment(cls.helper, "PINS")
        cls.patch = cls.fixtures["m05-native-consultation-source-overlay.patch"]
        cls.runner = builder_runner()
        cls.builder_pins = assignment(cls.runner, "pins")

    def test_embedded_helper_and_patch_match_their_fixture_hashes(self):
        self.assertEqual(git_blob(self.helper), self.fixture_pins["m05_prepare_source_only.py"])
        self.assertEqual(git_blob(self.patch), self.fixture_pins["m05-native-consultation-source-overlay.patch"])
        self.assertEqual(PATCH_FILE.read_text(encoding="utf-8"), self.patch)
        self.assertEqual(git_blob(PATCH_FILE.read_text(encoding="utf-8")),
                         self.fixture_pins["m05-native-consultation-source-overlay.patch"])

    def test_stage_overlay_output_pins_equal_builder_input_pins(self):
        output_pins = {path: pair[1] for path, pair in self.helper_pins.items()}
        self.assertEqual(output_pins, self.builder_pins)

    def test_root_terminal_output_pins_equal_builder_input_pins(self):
        tree = ast.parse(STAGE_WRITER.read_text(encoding="utf-8"), filename=str(STAGE_WRITER))
        candidates = [
            node.iter.func.value for node in ast.walk(tree)
            if isinstance(node, ast.For) and isinstance(node.target, ast.Tuple)
            and [part.id for part in node.target.elts if isinstance(part, ast.Name)] == ["rel", "expected"]
            and isinstance(node.iter, ast.Call) and isinstance(node.iter.func, ast.Attribute)
            and node.iter.func.attr == "items" and isinstance(node.iter.func.value, ast.Dict)
            and any(isinstance(part, ast.Constant) and part.value == "BLOCK_TERMINAL_SOURCE_PIN "
                    for part in ast.walk(node))
        ]
        self.assertEqual(len(candidates), 1)
        self.assertEqual(ast.literal_eval(candidates[0]), self.builder_pins)

    def test_overlay_patch_adds_every_new_pinned_source_file(self):
        new_paths = {path for path, pair in self.helper_pins.items() if pair[0] is None}
        patch_paths = {right for _, right in re.findall(
            r"^diff --git a/(.+?) b/(.+?)$", self.patch, re.MULTILINE
        )}
        self.assertTrue(new_paths <= patch_paths)
        self.assertIn("apps/desktop/src/app/shell/m05-consultation-summary.ts", new_paths)

    def test_inventory_and_tmpfs_reserve_match_the_expanded_overlay(self):
        self.assertIn("actual!=(6748,81572796)", self.helper)
        self.assertIn("room(81572796+16*1024*1024)", self.writer["RUNNER"])


if __name__ == "__main__":
    unittest.main()
