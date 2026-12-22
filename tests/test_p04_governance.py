"""P0.4 local governance checks and negative counterexamples."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from tools.check_governance import REQUIRED_FILES, ROLES, SKILLS, check_governance

REPO_ROOT = Path(__file__).resolve().parents[1]


def _copy_governance_tree(dst: Path) -> None:
    """Copy only the minimal governance files checked by check_governance()."""
    rel_paths = [
        *REQUIRED_FILES,
        ".gitignore",
        "deploy/systemd/jarvis-oracle.service",
        "jarvis/oracle_wake.py",
        "evidence/lot-01/initial-24.log",
        "evidence/lot-01/challenge-red.log",
        "evidence/lot-01/corrected-26.log",
        *[f"roles/{r}.md" for r in ROLES],
        *[f"skills/{s}/SKILL.md" for s in SKILLS],
    ]
    for p in (REPO_ROOT / "decisions").glob("ADR-*.md"):
        rel_paths.append(str(p.relative_to(REPO_ROOT)))
    for p in (REPO_ROOT / "roles").glob("*.md"):
        rel_paths.append(str(p.relative_to(REPO_ROOT)))
    for rel in sorted(set(rel_paths)):
        src = REPO_ROOT / rel
        if src.is_file():
            target = dst / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
    # Create empty placeholder directories/files referenced by relative links in AGENTS/MANDAT/ROADMAP/roles
    for doc_rel in ("AGENTS.md", "MANDAT.md", "ROADMAP.md", "README.md", "docs/GOUVERNANCE_SOURCES.md", "roles/README.md", "skills/README.md", "decisions/README.md"):
        md = dst / doc_rel
        if not md.is_file():
            continue
        import re
        for link in re.findall(r"\]\(([^)]+)\)", md.read_text(encoding="utf-8")):
            if "://" in link or link.startswith("#"):
                continue
            src_target = (REPO_ROOT / doc_rel).parent / link.split("#", 1)[0]
            dst_target = md.parent / link.split("#", 1)[0]
            if src_target.exists() and not dst_target.exists():
                dst_target.parent.mkdir(parents=True, exist_ok=True)
                if src_target.is_dir():
                    dst_target.mkdir(parents=True, exist_ok=True)
                else:
                    dst_target.write_bytes(b"placeholder\n")


class P04GovernanceTests(unittest.TestCase):
    def test_p04_check_governance_passes_on_workcopy(self):
        errors, counts = check_governance(REPO_ROOT)
        self.assertEqual(errors, [])
        self.assertEqual(counts["roles"], 9)
        self.assertEqual(counts["skills"], 11)
        self.assertEqual(counts["lot_ids"], 13)
        self.assertGreaterEqual(counts["adrs"], 5)
        self.assertEqual(counts["evidence_sha256"], 3)

        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(REPO_ROOT / "tools" / "check_governance.py")],
            cwd=str(REPO_ROOT),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS governance: 9 roles, 11 skills, 13 lot IDs, 5 ADRs, 3 evidence SHA256", proc.stdout)

    def test_p04_governance_rejects_broken_link_missing_skill_tampered_evidence_and_adr_gap(self):
        # (a) Unindexed skill (incident-response removed from skills/README.md)
        with tempfile.TemporaryDirectory(prefix="p04-gov-skill-") as tmp:
            root = Path(tmp)
            _copy_governance_tree(root)
            readme = root / "skills" / "README.md"
            readme.write_text(
                "\n".join(l for l in readme.read_text(encoding="utf-8").splitlines() if "incident-response" not in l),
                encoding="utf-8",
            )
            errs, _ = check_governance(root)
            self.assertTrue(any("incident-response" in e and "not indexed" in e for e in errs), errs)

        # (a2) Invalid skill frontmatter
        with tempfile.TemporaryDirectory(prefix="p04-gov-front-") as tmp:
            root = Path(tmp)
            _copy_governance_tree(root)
            (root / "skills" / "incident-response" / "SKILL.md").write_text("# broken\n", encoding="utf-8")
            errs, _ = check_governance(root)
            self.assertTrue(any("invalid skill metadata: incident-response" in e for e in errs), errs)

        # (b) Broken relative link in AGENTS.md / ROADMAP.md
        with tempfile.TemporaryDirectory(prefix="p04-gov-link-") as tmp:
            root = Path(tmp)
            _copy_governance_tree(root)
            with (root / "AGENTS.md").open("a", encoding="utf-8") as fh:
                fh.write("\n[broken](docs/does-not-exist-p04.md)\n")
            with (root / "ROADMAP.md").open("a", encoding="utf-8") as fh:
                fh.write("\n[broken-rm](docs/missing-roadmap-link.md)\n")
            errs, _ = check_governance(root)
            self.assertTrue(any("AGENTS.md -> docs/does-not-exist-p04.md" in e for e in errs), errs)
            self.assertTrue(any("ROADMAP.md -> docs/missing-roadmap-link.md" in e for e in errs), errs)

        # (c) Tampered historical evidence SHA-256
        with tempfile.TemporaryDirectory(prefix="p04-gov-sha-") as tmp:
            root = Path(tmp)
            _copy_governance_tree(root)
            ev = root / "evidence" / "lot-01" / "initial-24.log"
            ev.write_bytes(ev.read_bytes() + b"!")
            errs, _ = check_governance(root)
            self.assertTrue(any("historical receipt mismatch: initial-24.log" in e for e in errs), errs)

        # (d) Non-monotonic ADR gap (ADR-0007 without ADR-0006)
        with tempfile.TemporaryDirectory(prefix="p04-gov-adr-") as tmp:
            root = Path(tmp)
            _copy_governance_tree(root)
            (root / "decisions" / "ADR-0007.md").write_text("# ADR gap\n", encoding="utf-8")
            errs, _ = check_governance(root)
            self.assertTrue(any("ADR numbering not consecutive" in e for e in errs), errs)

    def test_p04_governance_rejects_quant_pullin_and_retired_model_regression(self):
        # (a) Multi-value Requires with backslash continuation
        with tempfile.TemporaryDirectory(prefix="p04-gov-q1-") as tmp:
            root = Path(tmp)
            _copy_governance_tree(root)
            unit = root / "deploy" / "systemd" / "jarvis-oracle.service"
            txt = unit.read_text(encoding="utf-8").replace(
                "[Service]",
                "Requires=telemetry.service \\\n  quant-local-model.service\n\n[Service]",
            )
            unit.write_text(txt, encoding="utf-8")
            errs, _ = check_governance(root)
            self.assertTrue(any("systemd Quant dependency forbidden: Requires=" in e for e in errs), errs)

        # (b) Lifecycle trigger OnFailure=quant-local-model.service
        with tempfile.TemporaryDirectory(prefix="p04-gov-q2-") as tmp:
            root = Path(tmp)
            _copy_governance_tree(root)
            unit = root / "deploy" / "systemd" / "jarvis-oracle.service"
            txt = unit.read_text(encoding="utf-8").replace(
                "[Service]",
                "OnFailure=quant-local-model.service\n\n[Service]",
            )
            unit.write_text(txt, encoding="utf-8")
            errs, _ = check_governance(root)
            self.assertTrue(any("systemd Quant dependency forbidden: OnFailure=" in e for e in errs), errs)

        # (c) Reintroduced retired model default in jarvis/oracle_wake.py
        with tempfile.TemporaryDirectory(prefix="p04-gov-model-") as tmp:
            root = Path(tmp)
            _copy_governance_tree(root)
            wake = root / "jarvis" / "oracle_wake.py"
            wake.write_text(
                wake.read_text(encoding="utf-8") + '\nDEFAULT_MODEL = "gpt-oss-10.2b-q4-k-m"\n',
                encoding="utf-8",
            )
            errs, _ = check_governance(root)
            self.assertTrue(any("retired model reference in assignment" in e for e in errs), errs)

    def test_p04_gitignore_ignores_private_keys_and_env_while_allowing_pub_and_example(self):
        gitignore_bytes = (REPO_ROOT / ".gitignore").read_bytes()
        with tempfile.TemporaryDirectory(prefix="p04-gitignore-") as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            (repo / ".gitignore").write_bytes(gitignore_bytes)

            should_ignore = [
                "id_rsa",
                "id_ed25519",
                "id_ecdsa",
                "id_dsa",
                "id_ed25519_sk",
                "id_ecdsa_sk",
                "sub/id_ed25519",
                "priv.key",
                ".env",
                ".env.local",
                "cert.pem",
                "cred.p12",
                "cred.pfx",
            ]
            must_allow = [
                "id_rsa.pub",
                "id_ed25519.pub",
                "id_ecdsa.pub",
                "id_dsa.pub",
                "id_ed25519_sk.pub",
                "id_ecdsa_sk.pub",
                ".env.example",
            ]
            for path in should_ignore:
                proc = subprocess.run(
                    ["git", "-C", str(repo), "check-ignore", "-q", path],
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"expected ignored: {path}")
            for path in must_allow:
                proc = subprocess.run(
                    ["git", "-C", str(repo), "check-ignore", "-q", path],
                    check=False,
                )
                self.assertEqual(proc.returncode, 1, f"expected allowed (not ignored): {path}")

    def test_p04_governance_rejects_secret_file_in_tree_and_etat_delta_present(self):
        for secret_name in (".env", "id_ed25519"):
            with tempfile.TemporaryDirectory(prefix="p04-gov-sec-") as tmp:
                root = Path(tmp)
                _copy_governance_tree(root)
                (root / secret_name).write_text("dummy\n", encoding="utf-8")
                errs, _ = check_governance(root)
                self.assertTrue(
                    any(f"forbidden secret filename in tree: {secret_name}" in e for e in errs),
                    errs,
                )

        # Read only the tail of ETAT.md (never the entire ~661 KB file)
        tail = "\n".join((REPO_ROOT / "ETAT.md").read_text(encoding="utf-8").splitlines()[-60:])
        for marker in (
            "Delta intégration locale P0.1–P0.4",
            "59367f6c",
            "0239995c",
            "1f229abd",
            "23529b69",
            "OUTCOME_UNKNOWN_NO_RESUBMIT",
            "revue indépendante absente",
        ):
            self.assertIn(marker, tail, f"missing marker in ETAT.md tail: {marker}")

    def test_p04r_adversarial_review_bypasses_rejected(self):
        # I3: AST retired model bypasses (env default, add_argument, concat, f-string)
        for snippet in (
            '\n_x = os.environ.get("JARVIS_MODEL", "gpt-oss-10.2b-q4-k-m")\n',
            '\ndef _f(p):\n    p.add_argument("--model", default="gpt-oss-10.2b-q4-k-m")\n',
            '\nDEFAULT = "gpt-" + "oss-10.2b-q4-k-m"\n',
            '\nDEFAULT_F = f"gpt-{\'oss\'}-10.2b-q4-k-m"\n',
        ):
            with self.subTest(ast_snippet=snippet.strip()):
                with tempfile.TemporaryDirectory(prefix="p04r-ast-") as tmp:
                    root = Path(tmp)
                    _copy_governance_tree(root)
                    wake = root / "jarvis" / "oracle_wake.py"
                    wake.write_text(wake.read_text(encoding="utf-8") + snippet, encoding="utf-8")
                    errs, _ = check_governance(root)
                    self.assertTrue(any("retired model reference" in e for e in errs), errs)

        # I4: systemd directives, quant-* units, mid-continuation comment, drop-in .conf
        for label, extra in (
            ("also", "Also=quant-local-model.service\n"),
            ("partof", "PartOf=quant-local-model.service\n"),
            ("execstart", "ExecStart=/usr/bin/systemctl start quant-local-model.service\n"),
            ("worker-timer", "Requires=quant-research-worker-v2.timer\n"),
            ("comment-cont", "Requires=foo.service \\\n# comment\n  quant-local-model.service\n"),
        ):
            with self.subTest(systemd_case=label):
                with tempfile.TemporaryDirectory(prefix="p04r-sd-") as tmp:
                    root = Path(tmp)
                    _copy_governance_tree(root)
                    unit = root / "deploy" / "systemd" / "jarvis-oracle.service"
                    unit.write_text(
                        unit.read_text(encoding="utf-8").replace("[Service]", extra + "\n[Service]"),
                        encoding="utf-8",
                    )
                    errs, _ = check_governance(root)
                    self.assertTrue(any("systemd Quant dependency forbidden" in e for e in errs), errs)

        with tempfile.TemporaryDirectory(prefix="p04r-dropin-") as tmp:
            root = Path(tmp)
            _copy_governance_tree(root)
            dropin = root / "deploy" / "systemd" / "jarvis-oracle.service.d" / "override.conf"
            dropin.parent.mkdir(parents=True, exist_ok=True)
            dropin.write_text("[Unit]\nWants=quant-local-model.service\n", encoding="utf-8")
            errs, _ = check_governance(root)
            self.assertTrue(any("override.conf" in e and "systemd Quant dependency forbidden" in e for e in errs), errs)

        # M1: case-insensitive secrets, .envrc, backup copies, broken symlink
        for bad_name in (".ENV", "ID_RSA", ".envrc", "id_rsa.bak", "server.pem.bak"):
            with self.subTest(secret=bad_name):
                with tempfile.TemporaryDirectory(prefix="p04r-sec-") as tmp:
                    root = Path(tmp)
                    _copy_governance_tree(root)
                    (root / bad_name).write_text("dummy\n", encoding="utf-8")
                    errs, _ = check_governance(root)
                    self.assertTrue(any(f"forbidden secret filename in tree: {bad_name}" in e for e in errs), errs)

        with tempfile.TemporaryDirectory(prefix="p04r-sym-") as tmp:
            root = Path(tmp)
            _copy_governance_tree(root)
            (root / ".env").symlink_to("/nonexistent-p04r-target")
            errs, _ = check_governance(root)
            self.assertTrue(any("forbidden secret filename in tree: .env" in e for e in errs), errs)

        # M6: preamble before SKILL.md frontmatter must fail
        with tempfile.TemporaryDirectory(prefix="p04r-fm-") as tmp:
            root = Path(tmp)
            _copy_governance_tree(root)
            sk = root / "skills" / "incident-response" / "SKILL.md"
            sk.write_text("preamble\n" + sk.read_text(encoding="utf-8"), encoding="utf-8")
            errs, _ = check_governance(root)
            self.assertTrue(any("invalid skill metadata: incident-response" in e for e in errs), errs)


if __name__ == "__main__":
    unittest.main()
