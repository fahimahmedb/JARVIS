"""Contrôle structurel local, sans réseau ni dépendance. Pas un contrôle d'accès."""
from pathlib import Path
import hashlib
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
ACTIVE_ROLE_IDS = tuple(
    [f"M{i:02}" for i in range(1, 7)]
    + [f"R{i:02}" for i in range(7, 10)]
)
ACTIVE_ROLE_LABELS = (
    "M01", "M02", "M03", "M04", "M05", "M06",
    "R07 — Intégrateur fonctionnel",
    "R08 — Expérimentateur intellectuel",
    "R09 — Ingénieur performance système",
)
ACTIVE_ROTATION = (
    "M01", "M02", "M03", "M04", "M05", "M06",
    "Ingénieur transverse",
    "Intégrateur fonctionnel (R07)",
    "Expérimentateur intellectuel (R08)",
    "Ingénieur performance système (R09)",
)
SKILLS = (
    "autonomous-execution", "project-recovery", "business-analysis",
    "deep-research", "evidence-validation", "development", "testing",
    "zero-cost", "security", "delivery",
)


def validate_active_roles(text):
    """Validate active IDs, reinforcement labels, populated responsibilities and exact rotation."""
    rows = re.findall(
        r"(?m)^\|\s*((M\d{2}|R\d{2})(?:\s*—[^|]*)?)\s*\|\s*([^|]+?)\s*\|",
        text,
    )
    labels = tuple(label.strip() for label, _, _ in rows)
    declared = [role_id for _, role_id, _ in rows]
    errors = []
    if (
        declared != list(ACTIVE_ROLE_IDS)
        or labels != ACTIVE_ROLE_LABELS
        or any(not responsibility.strip() for _, _, responsibility in rows)
    ):
        errors.append("active role index incomplete, duplicated, mislabeled, unordered or without responsibility")

    rotation_matches = list(re.finditer(r"Rotation exacte\s*:\s*([^.]+)\.", text))
    if not rotation_matches:
        errors.append("exact role rotation missing")
        errors.append("transverse rotation entry missing")
    elif len(rotation_matches) > 1:
        errors.append("exact role rotation duplicated")
        if not any(
            "Ingénieur transverse" in tuple(part.strip() for part in match.group(1).split(","))
            for match in rotation_matches
        ):
            errors.append("transverse rotation entry missing")
    else:
        rotation = tuple(part.strip() for part in rotation_matches[0].group(1).split(","))
        if "Ingénieur transverse" not in rotation:
            errors.append("transverse rotation entry missing")
        if rotation != ACTIVE_ROTATION:
            errors.append("active role rotation incomplete, duplicated or out of order")
    return errors


def main():
    errors = []
    required = [
        "AGENTS.md", "MANDAT.md", "ETAT.md", "ROADMAP.md", "README.md",
        "roles/README.md", "skills/README.md", "decisions/README.md",
        "docs/05_TRACABILITE_LOT01.md", "docs/GOUVERNANCE_SOURCES.md",
        "evidence/lot-01/RECEIPT.md",
    ]
    for p in required + [f"skills/{s}/SKILL.md" for s in SKILLS]:
        if not (ROOT / p).is_file() or not (ROOT / p).stat().st_size:
            errors.append(f"missing: {p}")
    role_index = ROOT / "roles" / "README.md"
    if role_index.is_file():
        errors.extend(validate_active_roles(role_index.read_text()))
    for s in SKILLS:
        p = ROOT / "skills" / s / "SKILL.md"
        if p.is_file():
            front = p.read_text().split("---", 2)
            if len(front) != 3 or f"\nname: {s}\n" not in front[1] or not re.search(r'^description: ".+"$', front[1], re.M):
                errors.append(f"invalid skill metadata: {s}")
    roadmap = ROOT / "ROADMAP.md"
    if roadmap.is_file():
        ids = re.findall(r"^\| (L\d\d) \|", roadmap.read_text(), re.M)
        if ids != [f"L{i:02}" for i in range(13)]:
            errors.append("roadmap IDs incomplete or duplicate")
    for name, expected in {
        "initial-24.log": "ee47cb97f62350c99e02e0f37ef1ea14c1c3e208be54c11e89d71688c3ab26fd",
        "challenge-red.log": "a257ec01e27a28158245bcac590f3bd986f6bee40991dcf00b3be4fb1ccf01dd",
        "corrected-26.log": "50563e6f47a08f6bbe22ca8b9175dd06c49c5794b58a48ed048e0dc7e33d5b71",
    }.items():
        p = ROOT / "evidence" / "lot-01" / name
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != expected:
            errors.append(f"historical receipt mismatch: {name}")
    for md in [ROOT / "README.md", *list((ROOT / "roles").glob("*.md")), ROOT / "skills" / "README.md"]:
        if md.is_file():
            for link in re.findall(r"\]\(([^)]+)\)", md.read_text()):
                if "://" not in link and not link.startswith("#") and not (md.parent / link.split("#", 1)[0]).exists():
                    errors.append(f"broken link: {md.name} -> {link}")
    if errors:
        print("\n".join(errors))
        return 1
    print(f"PASS governance: 6 jalons, 3 renforts, labels de rôle exacts, rotation 10 rôles, {len(SKILLS)} skills, 13 lot IDs, 3 evidence SHA256, relative links")
    return 0


if __name__ == "__main__":
    sys.exit(main())
