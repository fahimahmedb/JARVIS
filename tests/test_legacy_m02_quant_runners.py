import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = (
    ROOT / "deploy/hermes/oracle_qwen_gate.sh",
    ROOT / "deploy/hermes/oracle_qwen_repair.sh",
)
BLOCK = "BLOCK_LEGACY_M02_QUANT_COUPLED_RUNNER"


class LegacyM02RunnerRetirementTests(unittest.TestCase):
    def test_shell_syntax(self):
        bash = shutil.which("bash")
        self.assertIsNotNone(bash)
        for script in SCRIPTS:
            with self.subTest(script=script.name):
                result = subprocess.run([bash, "-n", str(script)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_each_runner_fails_closed_without_external_path(self):
        bash = shutil.which("bash")
        self.assertIsNotNone(bash)
        for script in SCRIPTS:
            with self.subTest(script=script.name):
                result = subprocess.run(
                    [bash, str(script), "ignored", "arguments"],
                    capture_output=True,
                    text=True,
                    env={"PATH": ""},
                    timeout=3,
                )
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stderr, "")
                self.assertIn(BLOCK, result.stdout)

    def test_retired_scripts_contain_no_host_or_quant_commands(self):
        forbidden = ("sudo", "systemctl", "/opt/quant", "curl", "ss ", "git ", "python3", "kill ")
        for script in SCRIPTS:
            with self.subTest(script=script.name):
                source = script.read_text(encoding="utf-8")
                for token in forbidden:
                    self.assertNotIn(token, source)

    def test_readme_explains_retirement_and_non_admission(self):
        readme = (ROOT / "deploy/hermes/README.md").read_text(encoding="utf-8")
        self.assertIn("Lanceurs Qwen historiques retirés", readme)
        self.assertIn(BLOCK, readme)
        self.assertIn("ne constitue pas", readme)
        self.assertIn("ne doivent pas être réactivées", readme)


if __name__ == "__main__":
    unittest.main()
