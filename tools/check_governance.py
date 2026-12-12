"""Contrôle structurel local, sans réseau ni dépendance. Pas un contrôle d'accès."""
from pathlib import Path
import hashlib
import re
import sys
ROOT = Path(__file__).resolve().parents[1]
errors = []
required = [
    "AGENTS.md", "MANDAT.md", "ETAT.md", "ROADMAP.md", "README.md",
    "roles/README.md", "skills/README.md", "decisions/README.md",
    "docs/05_TRACABILITE_LOT01.md", "docs/GOUVERNANCE_SOURCES.md",
    "evidence/lot-01/RECEIPT.md",
]
roles = "owner coordinateur ba architecte builder qa researcher assistant reviewer".split()
skills = "autonomous-execution project-recovery business-analysis deep-research evidence-validation development testing zero-cost security delivery".split()
for p in required + [f"roles/{r}.md" for r in roles] + [f"skills/{s}/SKILL.md" for s in skills]:
    if not (ROOT / p).is_file() or not (ROOT / p).stat().st_size:
        errors.append(f"missing: {p}")
for s in skills:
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
    sys.exit(1)
print(f"PASS governance: {len(roles)} roles, {len(skills)} skills, 13 lot IDs, 3 evidence SHA256, relative links")
