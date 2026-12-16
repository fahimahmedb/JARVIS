import re
import unittest
from pathlib import Path

from tools.check_governance import ACTIVE_ROLE_IDS, ACTIVE_ROLE_LABELS, ACTIVE_ROTATION, validate_active_roles

ROOT = Path(__file__).resolve().parents[1]


class ActiveRoleRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roles_text = (ROOT / "roles" / "README.md").read_text()

    def with_rotation(self, rotation):
        return re.sub(
            r"(Rotation exacte\s*:\s*)[^.]+(\.)",
            lambda match: match.group(1) + ", ".join(rotation) + match.group(2),
            self.roles_text,
            count=1,
        )

    def test_current_registry_and_rotation_pass(self):
        self.assertEqual(ACTIVE_ROLE_IDS, (
            "M01", "M02", "M03", "M04", "M05", "M06",
            "R07", "R08", "R09",
        ))
        self.assertEqual(len(ACTIVE_ROLE_LABELS), 9)
        self.assertEqual(len(ACTIVE_ROTATION), 10)
        self.assertEqual(validate_active_roles(self.roles_text), [])

    def test_missing_active_jalon_is_rejected(self):
        lines = self.roles_text.splitlines()
        index = next(i for i, line in enumerate(lines) if line.startswith("| M04 |"))
        del lines[index]
        self.assertIn(
            "active role index incomplete, duplicated, mislabeled, unordered or without responsibility",
            validate_active_roles("\n".join(lines)),
        )

    def test_duplicate_active_role_is_rejected(self):
        lines = self.roles_text.splitlines()
        index = next(i for i, line in enumerate(lines) if line.startswith("| M04 |"))
        lines.insert(index + 1, lines[index])
        self.assertIn(
            "active role index incomplete, duplicated, mislabeled, unordered or without responsibility",
            validate_active_roles("\n".join(lines)),
        )

    def test_empty_active_role_responsibility_is_rejected(self):
        broken = self.roles_text.replace(
            "| M04 | Premier projet utile |",
            "| M04 |   |",
            1,
        )
        self.assertIn(
            "active role index incomplete, duplicated, mislabeled, unordered or without responsibility",
            validate_active_roles(broken),
        )

    def test_reinforcement_table_labels_match_rotation(self):
        for current, wrong in (
            ("R07 — Intégrateur fonctionnel", "R07 — Autre fonction"),
            ("R08 — Expérimentateur intellectuel", "R08 — Autre fonction"),
            ("R09 — Ingénieur performance système", "R09 — Autre fonction"),
        ):
            with self.subTest(role=current):
                broken = self.roles_text.replace(current, wrong, 1)
                self.assertIn(
                    "active role index incomplete, duplicated, mislabeled, unordered or without responsibility",
                    validate_active_roles(broken),
                )

    def test_legacy_role_names_do_not_substitute(self):
        legacy = (
            "| owner | Old |\n| coordinateur | Old |\n"
            "| builder | Old |\n| reviewer | Old |\n"
            "Rotation exacte : coordinateur."
        )
        errors = validate_active_roles(legacy)
        self.assertIn("active role index incomplete, duplicated, mislabeled, unordered or without responsibility", errors)
        self.assertIn("transverse rotation entry missing", errors)
        self.assertIn("active role rotation incomplete, duplicated or out of order", errors)

    def test_missing_transverse_rotation_is_rejected(self):
        rotation = tuple(item for item in ACTIVE_ROTATION if item != "Ingénieur transverse")
        errors = validate_active_roles(self.with_rotation(rotation))
        self.assertIn("transverse rotation entry missing", errors)
        self.assertIn("active role rotation incomplete, duplicated or out of order", errors)

    def test_rotation_missing_active_jalon_is_rejected(self):
        rotation = tuple(item for item in ACTIVE_ROTATION if item != "M04")
        self.assertIn(
            "active role rotation incomplete, duplicated or out of order",
            validate_active_roles(self.with_rotation(rotation)),
        )

    def test_duplicate_rotation_member_is_rejected(self):
        rotation = list(ACTIVE_ROTATION)
        rotation.insert(4, "M04")
        self.assertIn(
            "active role rotation incomplete, duplicated or out of order",
            validate_active_roles(self.with_rotation(rotation)),
        )

    def test_rotation_order_is_enforced(self):
        rotation = list(ACTIVE_ROTATION)
        rotation[2], rotation[3] = rotation[3], rotation[2]
        self.assertIn(
            "active role rotation incomplete, duplicated or out of order",
            validate_active_roles(self.with_rotation(rotation)),
        )

    def test_missing_rotation_heading_is_rejected(self):
        without_heading = re.sub(r"Rotation exacte\s*:", "Rotation :", self.roles_text, count=1)
        errors = validate_active_roles(without_heading)
        self.assertIn("exact role rotation missing", errors)
        self.assertIn("transverse rotation entry missing", errors)

    def test_duplicate_rotation_heading_is_rejected(self):
        duplicate = self.roles_text + "\nRotation exacte : " + ", ".join(ACTIVE_ROTATION) + "."
        self.assertIn("exact role rotation duplicated", validate_active_roles(duplicate))


if __name__ == "__main__":
    unittest.main()
