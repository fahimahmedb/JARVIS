#!/usr/bin/env python3
"""DEV-only regression tests for list-valued systemd dependency guards.

This is an isolated evidence fixture, not a product runtime component. It never
contacts a systemd manager and never starts, stops, enables, or disables units.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

TARGET = "quant-local-model.service"
ACTIVATING_DIRECTIVES = frozenset({"Requires", "Wants", "BindsTo", "Upholds", "OnFailure", "OnSuccess"})


def logical_lines(text: str):
    """Join systemd backslash-continued physical lines conservatively."""
    pending = ""
    for physical in text.splitlines():
        if pending:
            current = pending + physical.lstrip()
        else:
            stripped = physical.lstrip()
            if not stripped or stripped.startswith(("#", ";")):
                continue
            current = physical

        trimmed = current.rstrip()
        if trimmed.endswith("\\"):
            pending = trimmed[:-1].rstrip() + " "
            continue

        yield current
        pending = ""

    if pending:
        # Fail closed on a dangling continuation rather than silently dropping it.
        yield pending


def has_forbidden_pull_in(unit_text: str) -> bool:
    """Return true if an activating directive lists the Quant unit."""
    for line in logical_lines(unit_text):
        match = re.match(r"^\s*([A-Za-z][A-Za-z0-9]*)\s*=(.*)$", line)
        if not match or match.group(1) not in ACTIVATING_DIRECTIVES:
            continue
        for token in match.group(2).split():
            # Treat the optional ignore-missing marker conservatively as the same unit.
            if token.removeprefix("-") == TARGET:
                return True
    return False


class DependencyPolicyTests(unittest.TestCase):
    def test_baseline_single_value_is_rejected(self):
        self.assertTrue(has_forbidden_pull_in("Requires=quant-local-model.service\n"))

    def test_target_as_later_space_separated_member_is_rejected(self):
        self.assertTrue(has_forbidden_pull_in(
            "Requires=telemetry.service quant-local-model.service\n"
        ))

    def test_optional_ignore_missing_prefix_is_rejected_conservatively(self):
        self.assertTrue(has_forbidden_pull_in("Wants=-quant-local-model.service\n"))

    def test_target_as_later_tab_separated_member_is_rejected(self):
        self.assertTrue(has_forbidden_pull_in(
            "Requires=telemetry.service\tquant-local-model.service\n"
        ))

    def test_backslash_continuation_is_rejected(self):
        self.assertTrue(has_forbidden_pull_in(
            "Requires=telemetry.service \\\n    quant-local-model.service\n"
        ))

    def test_target_on_first_continued_value_line_is_rejected(self):
        self.assertTrue(has_forbidden_pull_in(
            "Requires= \\\n    quant-local-model.service telemetry.service\n"
        ))

    def test_all_activating_directives_are_checked(self):
        for directive in sorted(ACTIVATING_DIRECTIVES):
            with self.subTest(directive=directive):
                self.assertTrue(has_forbidden_pull_in(
                    f"{directive}=telemetry.service quant-local-model.service\n"
                ))

    def test_failure_and_success_event_triggers_are_checked(self):
        for directive in ("OnFailure", "OnSuccess"):
            with self.subTest(directive=directive):
                self.assertTrue(has_forbidden_pull_in(
                    f"{directive}=telemetry.service quant-local-model.service\n"
                ))

    def test_repeated_directives_are_all_checked(self):
        self.assertTrue(has_forbidden_pull_in(
            "Requires=telemetry.service\nRequires=quant-local-model.service\n"
        ))

    def test_empty_reset_does_not_hide_a_prior_forbidden_value(self):
        # Conservative by design: any activating occurrence is rejected.
        self.assertTrue(has_forbidden_pull_in(
            "Requires=quant-local-model.service\nRequires=\n"
        ))

    def test_whole_line_comments_are_ignored(self):
        self.assertFalse(has_forbidden_pull_in(
            "# Requires=quant-local-model.service\n"
            "; Wants=quant-local-model.service\n"
            "After=network.target\n"
        ))

    def test_pr101_candidate_dependency_shape_is_allowed(self):
        self.assertFalse(has_forbidden_pull_in(
            "After=quant-local-model.service\n"
            "Requisite=quant-local-model.service\n"
        ))

    def test_unrelated_dependency_is_allowed(self):
        self.assertFalse(has_forbidden_pull_in(
            "Requires=telemetry.service network-online.target\n"
        ))

    def test_only_exact_unit_token_is_rejected(self):
        self.assertFalse(has_forbidden_pull_in(
            "Requires=not-quant-local-model.service quant-local-model.service-extra\n"
        ))

    @unittest.skipUnless(shutil.which("systemd-analyze"), "systemd-analyze unavailable")
    def test_systemd_257_accepts_a_continued_list_value(self):
        # Parser-only validation under an alternate root. No manager or host unit action.
        with tempfile.TemporaryDirectory(prefix="m01-systemd-policy-") as temp:
            root = Path(temp)
            units = root / "etc/systemd/system"
            binaries = root / "usr/bin"
            units.mkdir(parents=True)
            binaries.mkdir(parents=True)
            fake_true = binaries / "true"
            fake_true.write_text("synthetic executable placeholder\n", encoding="utf-8")
            fake_true.chmod(0o755)

            (units / "sysinit.target").write_text(
                "[Unit]\nDescription=Synthetic sysinit target\n", encoding="utf-8"
            )
            (units / "jarvis-oracle.service").write_text(
                "[Unit]\nDescription=Synthetic list dependency\n"
                "Requires=telemetry.service \\\n         quant-local-model.service\n"
                "[Service]\nType=oneshot\nExecStart=/usr/bin/true\n",
                encoding="utf-8",
            )
            for name in ("telemetry", "quant-local-model"):
                (units / f"{name}.service").write_text(
                    "[Service]\nType=oneshot\nExecStart=/usr/bin/true\n",
                    encoding="utf-8",
                )

            result = subprocess.run(
                [shutil.which("systemd-analyze"), f"--root={root}", "verify",
                 "--man=no", "jarvis-oracle.service"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


    @unittest.skipUnless(shutil.which("systemd-analyze"), "systemd-analyze unavailable")
    def test_systemd_257_accepts_all_six_list_valued_activation_directives(self):
        # Parser-only validation under an alternate root; no unit manager is contacted.
        with tempfile.TemporaryDirectory(prefix="m01-systemd-policy-all-") as temp:
            root = Path(temp)
            units = root / "etc/systemd/system"
            binaries = root / "usr/bin"
            units.mkdir(parents=True)
            binaries.mkdir(parents=True)
            fake_true = binaries / "true"
            fake_true.write_text("synthetic executable placeholder\n", encoding="utf-8")
            fake_true.chmod(0o755)

            (units / "sysinit.target").write_text(
                "[Unit]\nDescription=Synthetic sysinit target\n", encoding="utf-8"
            )
            (units / "jarvis-oracle.service").write_text(
                "[Unit]\nDescription=Synthetic activation directive list fixtures\n"
                "Requires=telemetry.service quant-local-model.service\n"
                "Wants=telemetry.service quant-local-model.service\n"
                "BindsTo=telemetry.service quant-local-model.service\n"
                "Upholds=telemetry.service quant-local-model.service\n"
                "OnFailure=telemetry.service quant-local-model.service\n"
                "OnSuccess=telemetry.service quant-local-model.service\n"
                "[Service]\nType=oneshot\nExecStart=/usr/bin/true\n",
                encoding="utf-8",
            )
            for name in ("telemetry", "quant-local-model"):
                (units / f"{name}.service").write_text(
                    "[Service]\nType=oneshot\nExecStart=/usr/bin/true\n",
                    encoding="utf-8",
                )

            result = subprocess.run(
                [shutil.which("systemd-analyze"), f"--root={root}", "verify",
                 "--man=no", "jarvis-oracle.service"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)



if __name__ == "__main__":
    unittest.main(verbosity=2)
