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
FORBIDDEN_SECRET_FILENAMES = frozenset({
    ".env", "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", "id_ed25519_sk", "id_ecdsa_sk",
})
FORBIDDEN_SECRET_SUFFIXES = frozenset({".key", ".pem", ".p12", ".pfx"})
QUANT_FORBIDDEN_DIRECTIVES = frozenset({
    "Requires", "Wants", "BindsTo", "Upholds", "After", "Requisite", "OnFailure", "OnSuccess",
})
QUANT_TARGET_UNIT = "quant-local-model.service"
MODEL_REFUSAL_CONSTANTS = frozenset({"RETIRED_MODELS", "FORBIDDEN_MODELS"})
LINK_RE = re.compile(r"\]\(([^)]+)\)")
ADR_RE = re.compile(r"^ADR-(\d{4})\.md$")


def _unfold_systemd_lines(text: str) -> list[str]:
    """Join backslash-continued systemd lines while ignoring comment lines."""
    logical: list[str] = []
    buf = ""
    for raw in text.splitlines():
        stripped = raw.lstrip()
        if not buf and (not stripped or stripped.startswith(("#", ";"))):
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


def _contains_retired_model(node: ast.AST) -> bool:
    for child in ast.walk(node):
        if isinstance(child, ast.Constant) and isinstance(child.value, str):
            if "gpt-oss" in child.value.lower():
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
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
            if targets and all(name in MODEL_REFUSAL_CONSTANTS for name in targets):
                continue
            if _contains_retired_model(node.value):
                errs.append(f"retired model reference in assignment: {targets or '<expr>'}")
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id in MODEL_REFUSAL_CONSTANTS:
                continue
            if node.value is not None and _contains_retired_model(node.value):
                errs.append(f"retired model reference in annotated assignment: {ast.unparse(node.target)}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defaults = list(node.args.defaults) + [d for d in node.args.kw_defaults if d is not None]
            for default in defaults:
                if _contains_retired_model(default):
                    errs.append(f"retired model default in function: {node.name}")
    return errs


def check_governance(root: Path = ROOT) -> tuple[list[str], dict[str, int]]:
    """Run structural governance checks against ``root``. Returns ``(errors, counts)``."""
    errors: list[str] = []

    for p in REQUIRED_FILES + [f"roles/{r}.md" for r in ROLES] + [f"skills/{s}/SKILL.md" for s in SKILLS]:
        target = root / p
        if not target.is_file() or not target.stat().st_size:
            errors.append(f"missing: {p}")

    # Validate canonical skill metadata and bijection with skills/README.md
    for s in SKILLS:
        p = root / "skills" / s / "SKILL.md"
        if p.is_file():
            front = p.read_text(encoding="utf-8").split("---", 2)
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

    # Secret filename scan (excluding .git, __pycache__, var)
    for p in root.rglob("*"):
        if any(part in {".git", "__pycache__", "var"} for part in p.parts):
            continue
        if p.is_file():
            name = p.name
            if (
                name in FORBIDDEN_SECRET_FILENAMES
                or (name.startswith(".env.") and name != ".env.example")
                or p.suffix.lower() in FORBIDDEN_SECRET_SUFFIXES
            ):
                errors.append(f"forbidden secret filename in tree: {p.relative_to(root)}")

    # Systemd anti-Quant dependency guard (handles continuations, multi-value lists, OnFailure/OnSuccess)
    unit = root / "deploy" / "systemd" / "jarvis-oracle.service"
    if not unit.is_file():
        errors.append("missing: deploy/systemd/jarvis-oracle.service")
    else:
        for line in _unfold_systemd_lines(unit.read_text(encoding="utf-8")):
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            if key in QUANT_FORBIDDEN_DIRECTIVES:
                tokens = value.split()
                if any(tok == QUANT_TARGET_UNIT or tok.endswith("/" + QUANT_TARGET_UNIT) for tok in tokens):
                    errors.append(f"systemd Quant dependency forbidden: {key}={value.strip()}")

    # Retired model default guard in jarvis/oracle_wake.py
    errors.extend(_check_oracle_wake_model_guard(root / "jarvis" / "oracle_wake.py"))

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
