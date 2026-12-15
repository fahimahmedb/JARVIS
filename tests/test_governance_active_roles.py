import re
import unittest
from pathlib import Path

from tools.check_governance import ACTIVE_ROLE_IDS, validate_active_roles

ROOT = Path(__file__).resolve().parents[1]


class ActiveRoleRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roles_text = (ROOT / "roles" / "README.md").read_text()

    def test_current_registry_passes(self):
        self.assertEqual(ACTIVE_ROLE_IDS, (
            "M01", "M02", "M03", "M04", "M05", "M06",
            "R07", "R08", "R09",
        ))
        self.assertEqual(validate_active_roles(self.roles_text), [])

    def test_missing_active_jalon_is_rejected(self):
        lines = self.roles_text.splitlines()
        index = next(i for i, line in enumerate(lines) if line.startswith("| M04 |"))
        del lines[index]
        self.assertIn(
            "active role index incomplete, duplicated or out of order",
            validate_active_roles("\\n".join(lines)),
        )

    def test_duplicate_active_role_is_rejected(self):
        lines = self.roles_text.splitlines()
        index = next(i for i, line in enumerate(lines) if line.startswith("| M04 |"))
        lines.insert(index + 1, lines[index])
        self.assertIn(
            "active role index incomplete, duplicated or out of order",
            validate_active_roles("\\n".join(lines)),
        )

    def test_legacy_role_names_do_not_substitute(self):
        legacy = (
            "| owner | Old |\\n| coordinateur | Old |\\n"
            "| builder | Old |\\n| reviewer | Old |\\n"
            "Rotation exacte : coordinateur"
        )
        errors = validate_active_roles(legacy)
        self.assertIn("active role index incomplete, duplicated or out of order", errors)
        self.assertIn("transverse rotation entry missing", errors)

    def test_missing_transverse_rotation_is_rejected(self):
        broken = re.sub(
            r"(Rotation exacte\\s*:[^\\n]*)Ingénieur transverse,\\s*",
            r"\\1",
            self.roles_text,
        )
        self.assertIn("transverse rotation entry missing", validate_active_roles(broken))


if __name__ == "__main__":
    unittest.main()
