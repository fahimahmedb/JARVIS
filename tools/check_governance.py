"""Contrôle structurel local, sans réseau ni dépendance. Pas un contrôle d'accès."""
from __future__ import annotations

import ast
import hashlib
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = [
    "AGENTS.md", "MANDAT.md", "ETAT.md", "ROADMAP.md", "README.md",
    "roles/README.md", "skills/README.md", "decisions/README.md",
    "docs/05_TRACABILITE_LOT01.md", "docs/GOUVERNANCE_SOURCES.md",
    "evidence/lot-01/RECEIPT.md",
]
ROLES = (
    "owner coordinateur ba architecte builder qa researcher assistant reviewer".split()
)
SKILLS = (
    "autonomous-execution project-recovery business-analysis deep-research "
    "evidence-validation development testing zero-cost security delivery "
    "incident-response".split()
)
HISTORICAL_EVIDENCE_SHA256 = {
    "initial-24.log": "ee47cb97f62350c99e02e0f37ef1ea14c1c3e208be54c11e89d71688c3ab26fd",
    "challenge-red.log": "a257ec01e27a28158245bcac590f3bd986f6bee40991dcf00b3be4fb1ccf01dd",
    "corrected-26.log": "50563e6f47a08f6bbe22ca8b9175dd06c49c5794b58a48ed048e0dc7e33d5b71",
}
REQUIRED_GITIGNORE_LINES = (
    ".env",
    ".env.*",
    "!.env.example",
    "*.key",
    "*.pem",
    "*.p12",
    "*.pfx",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
    "id_ed25519_sk",
    "id_ecdsa_sk",
)
SSH_KEY_BASENAMES = frozenset({
    "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", "id_ed25519_sk", "id_ecdsa_sk",
})
FORBIDDEN_SECRET_FILENAMES = frozenset({".env", ".envrc", *SSH_KEY_BASENAMES})
FORBIDDEN_SECRET_SUFFIXES = frozenset({".key", ".pem", ".p12", ".pfx"})
SYSTEMD_SUFFIXES = frozenset({".service", ".timer", ".socket", ".target", ".conf"})
QUANT_FORBIDDEN_DIRECTIVES = frozenset({
    "Requires", "Wants", "BindsTo", "Upholds", "After", "Requisite",
    "OnFailure", "OnSuccess", "Also", "PartOf", "JoinsNamespaceOf",
    "ConsistsOf", "PropagatesReloadTo", "ReloadPropagatedFrom",
    "ExecStart", "ExecStartPre", "ExecStartPost",
    "ExecStop", "ExecStopPost", "ExecReload",
})
MODEL_REFUSAL_CONSTANTS = frozenset({
    "RETIRED_MODELS", "RETIRED_MODEL_FAMILIES", "FORBIDDEN_MODELS",
})
LINK_RE = re.compile(r"\]\(([^)]+)\)")
ADR_RE = re.compile(r"^ADR-(\d{4})\.md$")


def _unfold_systemd_lines(text: str) -> list[str]:
    """Join backslash-continued systemd lines while ignoring comment lines even mid-continuation."""
    logical: list[str] = []
    buf = ""
    for raw in text.splitlines():
        stripped = raw.lstrip()
        if not stripped or stripped.startswith(("#", ";")):
            continue
        if raw.endswith("\\") and not raw.endswith("\\\\"):
            buf += raw[:-1] + " "
        else:
            buf += raw
            logical.append(buf.strip())
            buf = ""
    if buf.strip():
        logical.append(buf.strip())
    return logical


def _eval_const_str(node: ast.AST) -> str | None:
    """Reconstruct static string literals across +, f-strings, and constants."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _eval_const_str(node.left)
        right = _eval_const_str(node.right)
        if left is not None and right is not None:
            return left + right
        return None
    if isinstance(node, ast.JoinedStr):
        parts: list[str] = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                parts.append(value.value)
            elif isinstance(value, ast.FormattedValue):
                inner = _eval_const_str(value.value)
                parts.append(inner if inner is not None else "")
        return "".join(parts)
    return None


def _is_refusal_assign(node: ast.AST) -> bool:
    if isinstance(node, ast.Assign):
        targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
        return bool(targets) and all(name in MODEL_REFUSAL_CONSTANTS for name in targets)
    if isinstance(node, ast.AnnAssign):
        return isinstance(node.target, ast.Name) and node.target.id in MODEL_REFUSAL_CONSTANTS
    return False


def _is_forbidden_secret_filename(name: str) -> bool:
    """Return True for forbidden secret filenames, backup copies, and key extensions (case-insensitive)."""
    lower = name.lower()
    if lower in FORBIDDEN_SECRET_FILENAMES:
        return True
    if lower.startswith(".env.") and lower != ".env.example":
        return True
    if any(lower.endswith(ext) for ext in FORBIDDEN_SECRET_SUFFIXES):
        return True
    if lower.endswith((".pem.bak", ".key.bak")):
        return True
    for base in SSH_KEY_BASENAMES:
        if (lower.startswith(base + ".") or lower.startswith(base + "_")) and not lower.endswith(".pub"):
            return True
    return False


def _check_oracle_wake_model_guard(oracle_wake_path: Path) -> list[str]:
    if not oracle_wake_path.is_file():
        return ["missing: jarvis/oracle_wake.py"]
    try:
        tree = ast.parse(oracle_wake_path.read_text(encoding="utf-8"), filename=str(oracle_wake_path))
    except SyntaxError as exc:
        return [f"syntax error in jarvis/oracle_wake.py: {exc}"]
    errs: list[str] = []
    allowed_ids: set[int] = set()
    refusal_defined: set[str] = set()

    # Only top-level assignments to MODEL_REFUSAL_CONSTANTS may contain "gpt-oss".
    for stmt in tree.body:
        if _is_refusal_assign(stmt):
            for child in ast.walk(stmt):
                allowed_ids.add(id(child))
            if isinstance(stmt, ast.Assign):
                refusal_defined.update(t.id for t in stmt.targets if isinstance(t, ast.Name))
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                refusal_defined.add(stmt.target.id)

    for node in ast.walk(tree):
        if id(node) in allowed_ids:
            continue
        if isinstance(node, (ast.Constant, ast.BinOp, ast.JoinedStr)):
            text = _eval_const_str(node)
            if text is not None and "gpt-oss" in text.lower():
                line = getattr(node, "lineno", "?")
                errs.append(f"retired model reference in assignment/expression at line {line}: {text!r}")

    # Verify at least one refusal constant is actually referenced inside a function body.
    used_in_fn = False
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in ast.walk(node):
                if (
                    isinstance(child, ast.Name)
                    and isinstance(child.ctx, ast.Load)
                    and child.id in refusal_defined
                ):
                    used_in_fn = True
                    break
        if used_in_fn:
            break
    if refusal_defined and not used_in_fn:
        errs.append("retired model refusal constants are defined but never used in any function")
    return errs


def check_governance(root: Path = ROOT) -> tuple[list[str], dict[str, int]]:
    """Run structural governance checks against ``root``. Returns ``(errors, counts)``."""
    errors: list[str] = []

    for p in REQUIRED_FILES + [f"roles/{r}.md" for r in ROLES] + [f"skills/{s}/SKILL.md" for s in SKILLS]:
        target = root / p
        if not target.is_file() or not target.stat().st_size:
            errors.append(f"missing: {p}")

    # Validate canonical skill metadata (frontmatter MUST start at byte 0) and bijection with skills/README.md
    for s in SKILLS:
        p = root / "skills" / s / "SKILL.md"
        if p.is_file():
            raw_text = p.read_text(encoding="utf-8")
            if not raw_text.startswith("---\n"):
                errors.append(f"invalid skill metadata: {s}")
                continue
            front = raw_text.split("---", 2)
            if (
                len(front) != 3
                or f"\nname: {s}\n" not in front[1]
                or not re.search(r'^description: ".+"$', front[1], re.M)
            ):
                errors.append(f"invalid skill metadata: {s}")

    skills_dir = root / "skills"
    disk_skills = set()
    if skills_dir.is_dir():
        disk_skills = {
            p.parent.name for p in skills_dir.glob("*/SKILL.md") if p.is_file()
        }
    expected_skills = set(SKILLS)
    if disk_skills != expected_skills:
        extra = sorted(disk_skills - expected_skills)
        missing = sorted(expected_skills - disk_skills)
        if extra:
            errors.append(f"unlisted skill dirs on disk: {', '.join(extra)}")
        if missing:
            errors.append(f"missing skill dirs on disk: {', '.join(missing)}")

    skills_readme = root / "skills" / "README.md"
    if skills_readme.is_file():
        indexed_skills = set(re.findall(r"\]\(([^/()]+)/SKILL\.md\)", skills_readme.read_text(encoding="utf-8")))
        if indexed_skills != disk_skills:
            not_indexed = sorted(disk_skills - indexed_skills)
            dangling = sorted(indexed_skills - disk_skills)
            if not_indexed:
                errors.append(f"skills not indexed in skills/README.md: {', '.join(not_indexed)}")
            if dangling:
                errors.append(f"skills indexed without SKILL.md: {', '.join(dangling)}")

    # Roadmap lot IDs L00..L12
    roadmap = root / "ROADMAP.md"
    lot_ids: list[str] = []
    if roadmap.is_file():
        lot_ids = re.findall(r"^\| (L\d\d) \|", roadmap.read_text(encoding="utf-8"), re.M)
        if lot_ids != [f"L{i:02}" for i in range(13)]:
            errors.append("roadmap IDs incomplete or duplicate")

    # Monotonic ADR numbering (at least ADR-0001..ADR-0005, no gap/duplicate)
    decisions_dir = root / "decisions"
    adr_numbers: list[int] = []
    if decisions_dir.is_dir():
        for p in sorted(decisions_dir.glob("ADR-*.md")):
            m = ADR_RE.fullmatch(p.name)
            if not m:
                errors.append(f"invalid ADR filename: {p.name}")
                continue
            adr_numbers.append(int(m.group(1)))
    if len(adr_numbers) < 5 or adr_numbers != list(range(1, len(adr_numbers) + 1)):
        errors.append(f"ADR numbering not consecutive from 0001 (>=5 required): {adr_numbers}")

    # Historical evidence SHA-256
    for name, expected in HISTORICAL_EVIDENCE_SHA256.items():
        p = root / "evidence" / "lot-01" / name
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != expected:
            errors.append(f"historical receipt mismatch: {name}")

    # Relative markdown links across top-level governance documents and roles
    link_docs = [
        root / "README.md",
        root / "AGENTS.md",
        root / "MANDAT.md",
        root / "ROADMAP.md",
        root / "decisions" / "README.md",
        root / "docs" / "GOUVERNANCE_SOURCES.md",
        root / "skills" / "README.md",
    ]
    if (root / "roles").is_dir():
        link_docs.extend(sorted((root / "roles").glob("*.md")))
    for md in link_docs:
        if md.is_file():
            for link in LINK_RE.findall(md.read_text(encoding="utf-8")):
                if "://" not in link and not link.startswith("#"):
                    target = md.parent / link.split("#", 1)[0]
                    if not target.exists():
                        errors.append(f"broken link: {md.relative_to(root)} -> {link}")

    # Defensive .gitignore rules
    gitignore = root / ".gitignore"
    if not gitignore.is_file():
        errors.append("missing: .gitignore")
    else:
        lines = {line.strip() for line in gitignore.read_text(encoding="utf-8").splitlines()}
        missing_rules = [rule for rule in REQUIRED_GITIGNORE_LINES if rule not in lines]
        if missing_rules:
            errors.append(f"missing .gitignore secret rules: {', '.join(missing_rules)}")

    # Secret filename scan (case-insensitive, includes symlinks/broken symlinks and backup copies)
    for p in root.rglob("*"):
        if any(part in {".git", "__pycache__", "var"} for part in p.parts):
            continue
        if p.is_file() or p.is_symlink():
            if _is_forbidden_secret_filename(p.name):
                errors.append(f"forbidden secret filename in tree: {p.relative_to(root)}")

    # Systemd anti-Quant dependency guard across all units and drop-ins under deploy/systemd/
    systemd_dir = root / "deploy" / "systemd"
    service_main = systemd_dir / "jarvis-oracle.service"
    if not service_main.is_file():
        errors.append("missing: deploy/systemd/jarvis-oracle.service")
    if systemd_dir.is_dir():
        for unit in sorted(systemd_dir.rglob("*")):
            if not unit.is_file() or unit.suffix.lower() not in SYSTEMD_SUFFIXES:
                continue
            for line in _unfold_systemd_lines(unit.read_text(encoding="utf-8")):
                if "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                if key in QUANT_FORBIDDEN_DIRECTIVES:
                    tokens = value.split()
                    if any(
                        tok.lower().startswith("quant-") or "/quant-" in tok.lower()
                        for tok in tokens
                    ):
                        errors.append(
                            f"systemd Quant dependency forbidden: "
                            f"{key}={value.strip()} ({unit.relative_to(root)})"
                        )

    # Retired model default guard in jarvis/oracle_wake.py
    errors.extend(_check_oracle_wake_model_guard(root / "jarvis" / "oracle_wake.py"))

    # Convergence guards for deploy/conversation/ (when present)
    conv_dir = root / "deploy" / "conversation"
    if conv_dir.is_dir():
        core_src = root / "jarvis" / "core.py"
        core_dst = conv_dir / "p0_core.py"
        if core_src.is_file() and core_dst.is_file():
            if core_src.read_bytes() != core_dst.read_bytes():
                errors.append("p0_core drift: deploy/conversation/p0_core.py != jarvis/core.py")

        for py_file in sorted(conv_dir.glob("*.py")):
            try:
                tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            except SyntaxError as exc:
                errors.append(f"syntax error in {py_file.relative_to(root)}: {exc}")
                continue
            allowed_ids: set[int] = set()
            for stmt in tree.body:
                if _is_refusal_assign(stmt):
                    for child in ast.walk(stmt):
                        allowed_ids.add(id(child))
            for node in ast.walk(tree):
                if id(node) in allowed_ids:
                    continue
                if isinstance(node, (ast.Constant, ast.BinOp, ast.JoinedStr)):
                    text = _eval_const_str(node)
                    if text is not None and "gpt-oss" in text.lower():
                        line = getattr(node, "lineno", "?")
                        errors.append(
                            f"retired model reference in assignment/expression at line {line}: "
                            f"{text!r} ({py_file.relative_to(root)})"
                        )

        install_script = conv_dir / "install"
        if install_script.is_file():
            for line in _unfold_systemd_lines(install_script.read_text(encoding="utf-8")):
                if "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                if key in QUANT_FORBIDDEN_DIRECTIVES:
                    tokens = value.split()
                    if any(
                        tok.lower().startswith("quant-") or "/quant-" in tok.lower()
                        for tok in tokens
                    ):
                        errors.append(
                            f"systemd Quant dependency forbidden: "
                            f"{key}={value.strip()} (deploy/conversation/install)"
                        )

    counts = {
        "roles": len(ROLES),
        "skills": len(SKILLS),
        "lot_ids": len(lot_ids),
        "adrs": len(adr_numbers),
        "evidence_sha256": len(HISTORICAL_EVIDENCE_SHA256),
    }
    return errors, counts


def main() -> int:
    errors, counts = check_governance(ROOT)
    if errors:
        print("\n".join(errors))
        return 1
    print(
        f"PASS governance: {counts['roles']} roles, {counts['skills']} skills, "
        f"{counts['lot_ids']} lot IDs, {counts['adrs']} ADRs, "
        f"{counts['evidence_sha256']} evidence SHA256, relative links, "
        f"secret/quant/model guards"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
