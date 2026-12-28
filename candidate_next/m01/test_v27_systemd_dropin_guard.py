"""Tests for the V27-M01 systemd unit/drop-in guard (M01).

Dimensions map 1:1 to the SFD V27-M01 acceptance lists:

* D1 nominal  -- parse unit files and drop-in overlays: line continuations,
                multi-value lists, repeated directives, drop-in merge model.
* D2 nominal  -- flag unintended dependencies across Requires, Wants, BindsTo,
                Upholds, OnFailure, OnSuccess and [Install] Also.
* D3 negative -- BLOCK backslash-continued multi-value pull-in lines, drop-in
                overrides injecting forbidden (Quant) units/Exec pull-ins and
                unsafe non-root-writable parent directories.
* D4 negative -- REJECT malformed sections and symlinked drop-in files.
* D5 contract -- never executes systemctl (AST + payload guarantee), stable
                report payload, integration strings and CLI exit codes.
* B  boundary -- escaped backslashes, token matching boundaries, duplicate
                sections, warn-only references, verdict ladder.

DEV_CANDIDATE_ONLY: local fixture tests only, no product/native qualification.
"""
from __future__ import annotations

import ast
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parents[1]
for _p in (str(_HERE), str(_REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import v27_systemd_dropin_guard as guard  # noqa: E402


def _codes(report):
    return {f.code for f in report.findings}


def _rejection_codes(report):
    return {r.code for r in report.rejections}


def _write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o755)
    path.write_text(text, encoding="utf-8")
    return path


def _own_uid() -> int:
    return os.getuid()


CLEAN_UNIT = (
    "[Unit]\n"
    "Description=JARVIS oracle wake\n"
    "Wants=network-online.target\n"
    "After=network-online.target\n"
    "\n"
    "[Service]\n"
    "Type=oneshot\n"
    "ExecStart=/opt/jarvis/run\n"
    "\n"
    "[Install]\n"
    "WantedBy=multi-user.target\n"
)


class ParseNominalTests(unittest.TestCase):
    """Nominal acceptance 1: parse units and drop-in overlays."""

    def test_D1_parse_continuation_multivalue_and_repeated_directives(self):
        text = (
            "[Unit]\n"
            "Requires=alpha.service \\\n"
            "  beta.service\n"
            "Requires=gamma.service\n"
            "Wants=one.service two.service three.service\n"
        )
        doc = guard.parse_unit_text(text, "unit.service")
        requires = doc.values("Unit", "Requires")
        self.assertEqual(len(requires), 2)
        self.assertEqual(
            guard.split_values(requires[0]),
            ["alpha.service", "beta.service"],
        )
        self.assertEqual(
            guard.split_values(requires[1]), ["gamma.service"],
        )
        self.assertEqual(
            guard.split_values(doc.values("Unit", "Wants")[0]),
            ["one.service", "two.service", "three.service"],
        )
        spans = [a.spans for a in doc.assignments("Unit", "Requires")]
        self.assertEqual(spans, [2, 1])

    def test_D1_dropin_overlay_merge_accumulate_last_wins_and_reset(self):
        base = "[Unit]\nWants=a.service b.service\n[Service]\nNice=0\nEnvironment=A=1\n"
        drop_50 = "[Unit]\nWants=c.service\n[Service]\nNice=5\nEnvironment=B=2\n"
        drop_90 = "[Service]\nNice=10\n[Service]\nNice=10\n"
        merged = guard.MergedUnit("x.service", [
            ("x.service", guard.parse_unit_text(base, "x.service")),
            ("50-a.conf", guard.parse_unit_text(drop_50, "50-a.conf")),
            ("90-b.conf", guard.parse_unit_text(drop_90, "90-b.conf")),
        ])
        # list directives accumulate across layers and assignments
        self.assertEqual(
            merged.effective("Unit", "Wants"), ["a.service", "b.service", "c.service"],
        )
        self.assertEqual(merged.effective("Service", "Environment"), ["A=1", "B=2"])
        # scalar directives are last-wins
        self.assertEqual(merged.effective("Service", "Nice"), ["10"])
        # an empty assignment resets the accumulated list
        clearing = guard.MergedUnit("x.service", [
            ("x.service", guard.parse_unit_text(base, "x.service")),
            (
                "50-clear.conf",
                guard.parse_unit_text(
                    "[Unit]\nWants=\n[Service]\nEnvironment=\n", "50-clear.conf",
                ),
            ),
        ])
        self.assertEqual(clearing.effective("Unit", "Wants"), [])
        self.assertEqual(clearing.effective("Service", "Environment"), [])

    def test_D1_tree_dropins_loaded_in_sorted_filename_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            _write(root, "jarvis-oracle.service", "[Service]\nNice=0\n[Unit]\nWants=network-online.target\n")
            _write(root, "jarvis-oracle.service.d/90-high.conf", "[Service]\nNice=10\n")
            _write(root, "jarvis-oracle.service.d/50-mid.conf", "[Service]\nNice=5\n[Unit]\nWants=foo.service\n")
            report = guard.analyze_tree(root, owner_uid=_own_uid())
            self.assertEqual(report.verdict, guard.VERDICT_PASS)
            self.assertEqual(len(report.units), 1)
            unit = report.units[0]
            self.assertEqual(unit["effective"]["Service"]["Nice"], ["10"])
            self.assertEqual(
                unit["effective"]["Unit"]["Wants"], ["network-online.target", "foo.service"],
            )
            self.assertEqual(
                unit["layers"],
                [
                    str(root / "jarvis-oracle.service"),
                    str(root / "jarvis-oracle.service.d/50-mid.conf"),
                    str(root / "jarvis-oracle.service.d/90-high.conf"),
                ],
            )

    def test_D1_split_values_quoting_empty_and_escapes(self):
        self.assertEqual(guard.split_values("a.service b.service"), ["a.service", "b.service"])
        self.assertEqual(
            guard.split_values('"foo bar.service" baz.service'), ["foo bar.service", "baz.service"],
        )
        self.assertEqual(guard.split_values("'x y' z"), ["x y", "z"])
        self.assertEqual(guard.split_values(""), [])
        self.assertEqual(guard.split_values("   spaced    values  "), ["spaced", "values"])
        self.assertEqual(guard.split_values("escaped\\ value"), ["escaped value"])
        # a quoted forbidden unit is still a forbidden unit
        report = guard.analyze_unit_content(
            [("u.service", '[Unit]\nWants="quant-local-model.service"\n')],
            name="u.service",
        )
        self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
        self.assertIn(guard.CODE_FORBIDDEN_DEPENDENCY, _codes(report))

    def test_D1_comments_blanks_crlf_and_bom_ignored(self):
        text = "\ufeff; header comment\n[Unit]\r\n\r\n# note\r\nWants=a.service\r\n"
        doc = guard.parse_unit_text(text, "u.service")
        self.assertEqual(doc.values("Unit", "Wants"), ["a.service"])
        self.assertEqual(doc.assignments("Unit", "Wants")[0].spans, 1)

    def test_D1_clean_unit_content_reports_PASS(self):
        report = guard.analyze_unit_content(
            [("jarvis-oracle.service", CLEAN_UNIT)], name="jarvis-oracle.service",
        )
        self.assertEqual(report.verdict, guard.VERDICT_PASS)
        self.assertEqual(report.findings, [])
        self.assertEqual(report.rejections, [])
        self.assertFalse(report.blocked)


class DependencyFlagTests(unittest.TestCase):
    """Nominal acceptance 2: flag unintended dependencies (SFD directive list)."""

    def _single(self, section, directive, value="quant-local-model.service"):
        text = f"[{section}]\n{directive}={value}\n"
        return guard.analyze_unit_content([("u.service", text)], name="u.service")

    def test_D2_forbidden_unit_blocked_in_every_sfd_dependency_directive(self):
        for directive in ("Requires", "Wants", "BindsTo", "Upholds", "OnFailure", "OnSuccess"):
            with self.subTest(directive=directive):
                report = self._single("Unit", directive)
                self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
                self.assertIn(guard.CODE_FORBIDDEN_DEPENDENCY, _codes(report))
                finding = next(f for f in report.findings if f.code == guard.CODE_FORBIDDEN_DEPENDENCY)
                self.assertEqual(finding.directive, directive)
                self.assertEqual(finding.severity, guard.SEVERITY_BLOCK)
                self.assertEqual(finding.line, 2)

    def test_D2_install_also_pullin_uses_its_own_block_code(self):
        report = self._single("Install", "Also")
        self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
        self.assertIn(guard.CODE_FORBIDDEN_ALSO, _codes(report))

    def test_D2_reverse_enablement_and_reference_directives_blocked(self):
        for directive in ("WantedBy", "RequiredBy", "After", "Before", "PartOf", "Requisite"):
            with self.subTest(directive=directive):
                report = self._single("Install" if directive in ("WantedBy", "RequiredBy") else "Unit", directive)
                self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
                self.assertIn(guard.CODE_FORBIDDEN_DEPENDENCY, _codes(report))

    def test_D2_unintended_dependency_flagged_against_allowlist(self):
        text = "[Unit]\nWants=foo.service\n[Install]\nWantedBy=multi-user.target\n"
        strict = guard.analyze_unit_content(
            [("u.service", text)], name="u.service", allowed_units={"network-online.target"},
        )
        self.assertEqual(strict.verdict, guard.VERDICT_WARN)
        unexpected = [f for f in strict.findings if f.code == guard.CODE_UNEXPECTED_DEPENDENCY]
        self.assertEqual({f.value for f in unexpected}, {"foo.service", "multi-user.target"})
        for finding in unexpected:
            self.assertEqual(finding.severity, guard.SEVERITY_WARN)

        exact = guard.analyze_unit_content(
            [("u.service", text)],
            name="u.service",
            allowed_units={"foo.service", "multi-user.target"},
        )
        self.assertEqual(exact.verdict, guard.VERDICT_PASS)

    def test_D2_no_allowlist_means_no_unexpected_dependency_flag(self):
        text = "[Unit]\nWants=anything.service\n"
        report = guard.analyze_unit_content([("u.service", text)], name="u.service")
        self.assertEqual(report.verdict, guard.VERDICT_PASS)
        self.assertNotIn(guard.CODE_UNEXPECTED_DEPENDENCY, _codes(report))

    def test_D2_forbidden_unit_in_exec_line_blocks(self):
        report = self._single("Service", "ExecStart", "/usr/bin/systemctl start quant-local-model.service")
        self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
        self.assertIn(guard.CODE_FORBIDDEN_EXEC, _codes(report))


class BlockNegativeTests(unittest.TestCase):
    """Negative acceptance 1: block continued pull-ins, drop-in injections and
    unsafe non-root-writable parent directories."""

    def test_D3_block_backslash_continued_multivalue_pullin_line(self):
        text = "[Unit]\nWants=alpha.service \\\n  beta.service\n"
        report = guard.analyze_unit_content([("u.service", text)], name="u.service")
        self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
        self.assertIn(guard.CODE_CONTINUED_PULLIN, _codes(report))
        finding = next(f for f in report.findings if f.code == guard.CODE_CONTINUED_PULLIN)
        self.assertEqual(finding.severity, guard.SEVERITY_BLOCK)
        self.assertEqual(finding.line, 2)

    def test_D3_block_quant_hidden_in_continued_multivalue_pullin(self):
        text = (
            "[Unit]\n"
            "Requires=alpha.service \\\n"
            "  beta.service quant-local-model.service\n"
        )
        report = guard.analyze_unit_content([("u.service", text)], name="u.service")
        self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
        codes = _codes(report)
        self.assertIn(guard.CODE_FORBIDDEN_DEPENDENCY, codes)
        self.assertIn(guard.CODE_CONTINUED_PULLIN, codes)

    def test_D3_block_quant_after_comment_mid_continuation(self):
        # tools/check_governance.py I4 blind spot: a comment line inside a
        # backslash continuation must not break the logical line.
        text = "[Unit]\nRequires=alpha.service \\\n# comment\n  quant-local-model.service\n"
        report = guard.analyze_unit_content([("u.service", text)], name="u.service")
        self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
        self.assertIn(guard.CODE_FORBIDDEN_DEPENDENCY, _codes(report))

    def test_D3_comment_text_inside_continuation_is_not_scanned(self):
        text = "[Unit]\nWants= \\\n# quant-local-model.service\nalpha.service\n"
        report = guard.analyze_unit_content([("u.service", text)], name="u.service")
        self.assertEqual(report.verdict, guard.VERDICT_PASS)

    def test_D3_block_dropin_override_injecting_forbidden_unit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            base = _write(root, "jarvis-oracle.service", CLEAN_UNIT)
            dropin = _write(
                root, "jarvis-oracle.service.d/50-override.conf",
                "[Unit]\nWants=quant-local-model.service\n",
            )
            report = guard.analyze_tree(root, owner_uid=_own_uid())
            self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
            finding = next(f for f in report.findings if f.code == guard.CODE_FORBIDDEN_DEPENDENCY)
            self.assertEqual(finding.path, str(dropin))
            self.assertNotEqual(finding.path, str(base))

    def test_D3_block_dropin_overriding_execstart_with_systemctl_pullin(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            _write(root, "jarvis-oracle.service", CLEAN_UNIT)
            _write(root, "jarvis-oracle.service.d/60-exec.conf",
                   "[Service]\nExecStart=\nExecStart=/usr/bin/systemctl start quant-local-model.service\n")
            report = guard.analyze_tree(root, owner_uid=_own_uid())
            self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
            self.assertIn(guard.CODE_FORBIDDEN_EXEC, _codes(report))

    def test_D3_dropin_clear_cannot_hide_base_forbidden_unit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            base = _write(
                root, "jarvis-oracle.service",
                "[Unit]\nWants=quant-local-model.service\n",
            )
            _write(root, "jarvis-oracle.service.d/50-clear.conf", "[Unit]\nWants=\n")
            report = guard.analyze_tree(root, owner_uid=_own_uid())
            self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
            finding = next(f for f in report.findings if f.code == guard.CODE_FORBIDDEN_DEPENDENCY)
            self.assertEqual(finding.path, str(base))
            # the overlay really does clear the effective list...
            self.assertEqual(report.units[0]["effective"]["Unit"]["Wants"], [])
            # ...but the guard scans every layer, so the block stands.

    def test_D3_block_unsafe_parent_world_writable_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            unsafe = root / "unsafe"
            unsafe.mkdir()
            _write(unsafe, "x.service", CLEAN_UNIT)
            os.chmod(unsafe, 0o777)  # after _write, which pins parent modes
            report = guard.analyze_tree(root, owner_uid=_own_uid())
            self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
            findings = [f for f in report.findings if f.code == guard.CODE_UNSAFE_PARENT_DIR]
            self.assertTrue(any(f.path == str(unsafe) for f in findings))
            for finding in findings:
                self.assertEqual(finding.severity, guard.SEVERITY_BLOCK)

    def test_D3_block_unsafe_parent_group_writable_but_not_world_writable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            groupdir = root / "groupw"
            groupdir.mkdir()
            unit = _write(groupdir, "x.service", CLEAN_UNIT)
            os.chmod(groupdir, 0o775)  # group-writable, not world-writable
            findings = guard.check_parent_dirs(
                unit, expected_owner_uid=_own_uid(), stop_at=root,
            )
            self.assertIn(guard.CODE_UNSAFE_PARENT_DIR, {f.code for f in findings})
            os.chmod(groupdir, 0o755)
            findings = guard.check_parent_dirs(
                unit, expected_owner_uid=_own_uid(), stop_at=root,
            )
            self.assertNotIn(guard.CODE_UNSAFE_PARENT_DIR, {f.code for f in findings})

    def test_D3_block_unsafe_parent_wrong_owner_uid(self):
        # Production semantics: expected_owner_uid=0 means "non-root-owned
        # parent directory is unsafe".
        self.assertEqual(
            guard.check_parent_dirs.__kwdefaults__, {"expected_owner_uid": 0, "stop_at": None},
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            unit = _write(root, "sub/x.service", CLEAN_UNIT)
            wrong_owner = 0 if _own_uid() != 0 else 1
            findings = guard.check_parent_dirs(unit, expected_owner_uid=wrong_owner, stop_at=root)
            owners = {f.code for f in findings}
            self.assertIn(guard.CODE_UNSAFE_PARENT_OWNER, owners)
            for finding in findings:
                if finding.code == guard.CODE_UNSAFE_PARENT_OWNER:
                    self.assertIn("expected uid", finding.detail)
            findings = guard.check_parent_dirs(unit, expected_owner_uid=_own_uid(), stop_at=root)
            self.assertNotIn(guard.CODE_UNSAFE_PARENT_OWNER, {f.code for f in findings})

    def test_D3_block_forbidden_quant_unit_name_present_in_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            _write(root, "quant-local-model.service", CLEAN_UNIT)
            report = guard.analyze_tree(root, owner_uid=_own_uid())
            self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
            self.assertIn(guard.CODE_FORBIDDEN_UNIT, _codes(report))

    def test_D3_block_case_insensitive_tokens_and_path_forms(self):
        cases = [
            "Quant-Local-Model.SERVICE",
            "/etc/systemd/system/quant-local-model.service",
            "quant_local_model",
        ]
        for token in cases:
            with self.subTest(token=token):
                self.assertTrue(guard.is_forbidden_unit_token(token))
                report = guard.analyze_unit_content(
                    [("u.service", f"[Unit]\nWants={token}\n")], name="u.service",
                )
                self.assertEqual(report.verdict, guard.VERDICT_BLOCK)


class RejectNegativeTests(unittest.TestCase):
    """Negative acceptance 2: reject malformed sections and symlinked drop-ins."""

    def test_D4_reject_malformed_section_headers(self):
        for bad in ("[Unit", "[]", "[Unit] extra", "[Un it]", "[Unit]=x"):
            with self.subTest(header=bad):
                with self.assertRaises(guard.GuardError) as ctx:
                    guard.parse_unit_text(bad + "\n", "u.service")
                self.assertEqual(ctx.exception.reason, guard.REASON_MALFORMED_SECTION)
                report = guard.analyze_unit_content([("u.service", bad + "\n")], name="u.service")
                self.assertEqual(report.verdict, guard.VERDICT_REJECT)
                self.assertIn(guard.REASON_MALFORMED_SECTION, _rejection_codes(report))

    def test_D4_reject_malformed_lines(self):
        bad_texts = (
            "Wants a.service\n",
            "=value\n",
            "bad key=value\n",
            "Unit]\n",
            "Requires=outside-section.service\n[Unit]\nWants=a.service\n",
        )
        for text in bad_texts:
            with self.subTest(text=text):
                with self.assertRaises(guard.GuardError) as ctx:
                    guard.parse_unit_text(text, "u.service")
                self.assertEqual(ctx.exception.reason, guard.REASON_MALFORMED_LINE)

    def test_D4_reject_dangling_continuation_at_eof(self):
        for text in ("[Unit]\nWants=alpha.service \\\n", "[Unit]\nWants=alpha.service \\\n# c\n"):
            with self.subTest(text=text):
                with self.assertRaises(guard.GuardError) as ctx:
                    guard.parse_unit_text(text, "u.service")
                self.assertEqual(ctx.exception.reason, guard.REASON_DANGLING_CONTINUATION)

    def test_D4_reject_symlinked_dropin_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            base = _write(root, "jarvis-oracle.service", CLEAN_UNIT)
            target = _write(root, "payload.conf", "[Unit]\nWants=network-online.target\n")
            dropin = root / "jarvis-oracle.service.d"
            dropin.mkdir()
            os.chmod(dropin, 0o755)
            link = dropin / "99-override.conf"
            link.symlink_to(target)
            report = guard.analyze_unit_file(
                base, [link], owner_uid=_own_uid(), boundary=root,
            )
            self.assertEqual(report.verdict, guard.VERDICT_REJECT)
            self.assertIn(guard.REASON_SYMLINK_DROPIN, _rejection_codes(report))
            # tree path rejects it as well, before following it
            report = guard.analyze_tree(root, owner_uid=_own_uid())
            self.assertEqual(report.verdict, guard.VERDICT_REJECT)
            self.assertIn(guard.REASON_SYMLINK_DROPIN, _rejection_codes(report))

    def test_D4_reject_symlinked_dropin_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            _write(root, "jarvis-oracle.service", CLEAN_UNIT)
            payload = root / "payload"
            payload.mkdir()
            os.chmod(payload, 0o755)
            _write(payload, "ov.conf", "[Unit]\nWants=network-online.target\n")
            link = root / "jarvis-oracle.service.d"
            link.symlink_to(payload)
            report = guard.analyze_tree(root, owner_uid=_own_uid())
            self.assertEqual(report.verdict, guard.VERDICT_REJECT)
            self.assertIn(guard.REASON_SYMLINK_DROPIN_DIR, _rejection_codes(report))

    def test_D4_reject_subdirectory_inside_dropin_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            _write(root, "jarvis-oracle.service", CLEAN_UNIT)
            subdir = root / "jarvis-oracle.service.d/nested"
            subdir.mkdir(parents=True)
            os.chmod(root / "jarvis-oracle.service.d", 0o755)
            os.chmod(subdir, 0o755)
            report = guard.analyze_tree(root, owner_uid=_own_uid())
            self.assertEqual(report.verdict, guard.VERDICT_REJECT)
            self.assertIn(guard.REASON_UNEXPECTED_DROPIN_SUBDIR, _rejection_codes(report))


class NoExecutionIntegrationTests(unittest.TestCase):
    """Contract: reject/flag without executing systemctl; stable integration
    surface for ETAT.md / deploy/conversation/release_checks.py."""

    def test_D5_module_never_imports_or_calls_process_execution(self):
        source = Path(guard.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(guard.__file__))
        banned_modules = {"subprocess", "commands", "pty"}
        banned_attrs = {
            "system", "popen", "execv", "execve", "execvp", "execl", "execlp",
            "spawnv", "spawnl", "spawnlp", "posix_spawn", "fork", "forkpty",
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn(alias.name.split(".")[0], banned_modules)
            elif isinstance(node, ast.ImportFrom):
                self.assertNotIn((node.module or "").split(".")[0], banned_modules)
            elif isinstance(node, ast.Attribute):
                self.assertNotIn(node.attr, banned_attrs)
            elif isinstance(node, ast.Name):
                self.assertNotIn(node.id, {"eval", "exec", "compile", "__import__"})
        self.assertFalse(guard.SYSTEMCTL_EXECUTED)

    def test_D5_exec_pullin_detected_without_running_systemctl(self):
        report = guard.analyze_unit_content(
            [("u.service", "[Service]\nExecStart=/usr/bin/systemctl start quant-local-model.service\n")],
            name="u.service",
        )
        self.assertEqual(report.verdict, guard.VERDICT_BLOCK)
        self.assertIn(guard.CODE_FORBIDDEN_EXEC, _codes(report))
        self.assertFalse(report.to_payload()["systemctl_executed"])

    def test_D5_report_payload_schema_stable_and_deterministic(self):
        layers = [
            ("base.service", "[Unit]\nOnFailure=quant-local-model.service\n"),
            ("50-a.conf", "[Unit]\nDescription=retired quant-local-model.service notes\n"),
        ]
        first = guard.analyze_unit_content(layers, name="base.service").to_payload()
        second = guard.analyze_unit_content(layers, name="base.service").to_payload()
        self.assertEqual(first, second)
        self.assertEqual(first["schema"], guard.SCHEMA)
        self.assertEqual(first["source_refs"], list(guard.SOURCE_REFS))
        self.assertFalse(first["systemctl_executed"])
        self.assertEqual(first["verdict"], guard.VERDICT_BLOCK)
        self.assertEqual(first["counts"]["units"], 1)
        self.assertEqual(first["counts"]["blocks"], 1)
        self.assertEqual(first["counts"]["warnings"], 1)
        self.assertEqual(first["counts"]["rejections"], 0)
        json.dumps(first)  # payload must be JSON-serializable
        keys = {"code", "severity", "path", "detail", "line", "section", "directive", "value"}
        for finding in first["findings"]:
            self.assertEqual(set(finding), keys)

    def test_D5_verify_tree_strings_match_governance_wording(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            _write(root, "jarvis-oracle.service", "[Unit]\nOnFailure=quant-local-model.service\n")
            errors = guard.verify_tree(root, owner_uid=_own_uid())
            self.assertTrue(errors)
            self.assertTrue(
                any(
                    e.startswith("systemd Quant dependency forbidden: OnFailure=quant-local-model.service (")
                    for e in errors
                ),
                errors,
            )

    def test_D5_cli_exit_codes_and_json_output(self):
        def run(args):
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = guard.main(args)
            return code, buffer.getvalue()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            clean = _write(root, "clean/jarvis-oracle.service", CLEAN_UNIT)
            os.chmod(clean.parent, 0o755)
            warns = _write(root, "warn/w.service", "[Unit]\nDescription=uses quant-local-model notes\n")
            os.chmod(warns.parent, 0o755)
            blocks = _write(root, "block/w.service", "[Unit]\nWants=quant-local-model.service\n")
            os.chmod(blocks.parent, 0o755)
            rejects = _write(root, "reject/w.service", "[Unit\nWants=a.service\n")
            os.chmod(rejects.parent, 0o755)
            uid = ["--owner-uid", str(_own_uid()), "--no-parent-check"]

            self.assertEqual(run(["--json", *uid, str(clean.parent)])[0], 0)
            self.assertEqual(run([*uid, str(warns.parent)])[0], 1)
            self.assertEqual(run([*uid, str(blocks.parent)])[0], 2)
            self.assertEqual(run([*uid, str(rejects.parent)])[0], 3)
            code, out = run(["--json", *uid, str(blocks.parent)])
            self.assertEqual(code, 2)
            payload = json.loads(out)
            self.assertEqual(payload["verdict"], guard.VERDICT_BLOCK)
            self.assertFalse(payload["systemctl_executed"])
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(guard.main([]), 4)


class BoundaryTests(unittest.TestCase):
    """Boundary and adversarial parsing edges."""

    def test_B_double_backslash_is_literal_not_continuation(self):
        text = "[Service]\nExecStart=/bin/echo x\\\\\n[Unit]\nWants=a.service\n"
        doc = guard.parse_unit_text(text, "u.service")
        self.assertEqual(doc.values("Unit", "Wants"), ["a.service"])
        self.assertEqual(doc.assignments("Unit", "Wants")[0].spans, 1)
        self.assertEqual(doc.assignments("Service", "ExecStart")[0].spans, 1)

    def test_B_triple_backslash_continues_with_literal_backslash(self):
        text = "[Unit]\nWants=alpha.service " + "\\\\\\" + "\nbeta.service\n"
        doc = guard.parse_unit_text(text, "u.service")
        assignment = doc.assignments("Unit", "Wants")[0]
        self.assertEqual(assignment.spans, 2)
        self.assertIn("beta.service", guard.split_values(assignment.value))

    def test_B_forbidden_token_matching_boundaries(self):
        self.assertTrue(guard.is_forbidden_unit_token("quant"))
        self.assertTrue(guard.is_forbidden_unit_token("quant-local-model.service"))
        self.assertTrue(guard.is_forbidden_unit_token("Quant_Local_Model"))
        self.assertTrue(guard.is_forbidden_unit_token("/opt/quant-tools/run"))
        self.assertFalse(guard.is_forbidden_unit_token("quantum.service"))
        self.assertFalse(guard.is_forbidden_unit_token("xquant-a.service"))
        self.assertFalse(guard.is_forbidden_unit_token("request.service"))
        self.assertFalse(guard.is_forbidden_unit_token(""))

    def test_B_duplicate_section_headers_merge_assignments(self):
        text = "[Unit]\nWants=a.service\n[Service]\nNice=1\n[Unit]\nWants=b.service\n"
        doc = guard.parse_unit_text(text, "u.service")
        merged = guard.MergedUnit("u.service", [("u.service", doc)])
        self.assertEqual(merged.effective("Unit", "Wants"), ["a.service", "b.service"])

    def test_B_text_only_quant_reference_warns_without_blocking(self):
        report = guard.analyze_unit_content(
            [("u.service", "[Unit]\nDescription=checks quant-local-model.service retirement\n")],
            name="u.service",
        )
        self.assertEqual(report.verdict, guard.VERDICT_WARN)
        self.assertIn(guard.CODE_FORBIDDEN_REFERENCE, _codes(report))
        self.assertFalse(report.blocked)

    def test_B_continued_single_value_pullin_is_not_a_continued_pullin(self):
        text = "[Unit]\nWants= \\\nalpha.service\n"
        report = guard.analyze_unit_content([("u.service", text)], name="u.service")
        self.assertEqual(report.verdict, guard.VERDICT_PASS)
        self.assertNotIn(guard.CODE_CONTINUED_PULLIN, _codes(report))

    def test_B_continued_pullin_blocking_can_be_disabled_explicitly(self):
        text = "[Unit]\nWants=alpha.service \\\n  beta.service\n"
        report = guard.analyze_unit_content(
            [("u.service", text)], name="u.service", block_continued_pullin=False,
        )
        self.assertEqual(report.verdict, guard.VERDICT_PASS)

    def test_B_symlinked_parent_directory_is_unsafe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chmod(root, 0o700)
            real = root / "real"
            real.mkdir()
            os.chmod(real, 0o755)
            unit = _write(real, "x.service", CLEAN_UNIT)
            link = root / "link"
            link.symlink_to(real, target_is_directory=True)
            findings = guard.check_parent_dirs(
                link / "x.service", expected_owner_uid=_own_uid(), stop_at=root,
            )
            self.assertIn(guard.CODE_UNSAFE_PARENT_SYMLINK, {f.code for f in findings})
            clean = guard.check_parent_dirs(unit, expected_owner_uid=_own_uid(), stop_at=root)
            self.assertEqual([f for f in clean if f.severity == guard.SEVERITY_BLOCK], [])

    def test_B_verdict_ladder_and_blocked_property(self):
        self.assertEqual(guard.Report().verdict, guard.VERDICT_PASS)
        warn = guard.Report(findings=[guard.Finding(
            code=guard.CODE_UNEXPECTED_DEPENDENCY, severity=guard.SEVERITY_WARN,
            path="u", detail="d",
        )])
        self.assertEqual(warn.verdict, guard.VERDICT_WARN)
        self.assertFalse(warn.blocked)
        block = guard.Report(findings=[guard.Finding(
            code=guard.CODE_CONTINUED_PULLIN, severity=guard.SEVERITY_BLOCK,
            path="u", detail="d",
        )])
        self.assertEqual(block.verdict, guard.VERDICT_BLOCK)
        self.assertTrue(block.blocked)
        reject = guard.Report(rejections=[guard.Rejection(
            code=guard.REASON_SYMLINK_DROPIN, path="u", detail="d",
        )])
        self.assertEqual(reject.verdict, guard.VERDICT_REJECT)
        self.assertTrue(reject.blocked)
        # a rejection outranks a block finding
        both = guard.Report(
            findings=block.findings, rejections=reject.rejections,
        )
        self.assertEqual(both.verdict, guard.VERDICT_REJECT)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
