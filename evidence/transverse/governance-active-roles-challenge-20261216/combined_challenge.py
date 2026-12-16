import re

# Exact constants from PR #97 checker blob 3ab51e8ded9477eda01cdd2c3e3f5527dfcbf4d1.
ACTIVE_ROLE_IDS = tuple([f"M{i:02}" for i in range(1, 7)] + [f"R{i:02}" for i in range(7, 10)])
ACTIVE_ROLE_LABELS = (
    "M01", "M02", "M03", "M04", "M05", "M06",
    "R07 — Intégrateur fonctionnel",
    "R08 — Expérimentateur intellectuel",
    "R09 — Ingénieur performance système",
)
ACTIVE_ROTATION = (
    "M01", "M02", "M03", "M04", "M05", "M06",
    "Ingénieur transverse", "Intégrateur fonctionnel (R07)",
    "Expérimentateur intellectuel (R08)", "Ingénieur performance système (R09)",
)

# Exact helper from existing proposed patch blob 3ac6e42429104f9ea4128a1984b6c1606b5f31a0.
def strip_fenced_code(text):
    visible, fence_char, fence_size = [], None, 0
    for line in text.splitlines():
        opening = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence_char is None:
            if opening:
                fence_char, fence_size = opening.group(1)[0], len(opening.group(1))
                continue
            visible.append(line)
            continue
        closing = re.match(r"^ {0,3}(`{3,}|~{3,})[ \\t]*$", line)
        if closing and closing.group(1)[0] == fence_char and len(closing.group(1)) >= fence_size:
            fence_char, fence_size = None, 0
    return "\\n".join(visible)

# Exact PR #97 validate_active_roles logic, with the existing fence helper call.
def validate_current(text):
    text = strip_fenced_code(text)
    rows = re.findall(r"(?m)^\\|\\s*((M\\d{2}|R\\d{2})(?:\\s*—[^|]*)?)\\s*\\|\\s*([^|]+?)\\s*\\|", text)
    labels = tuple(label.strip() for label, _, _ in rows)
    declared = [role_id for _, role_id, _ in rows]
    errors = []
    if declared != list(ACTIVE_ROLE_IDS) or labels != ACTIVE_ROLE_LABELS or any(not r.strip() for _, _, r in rows):
        errors.append("active role index incomplete, duplicated, mislabeled, unordered or without responsibility")
    rotations = list(re.finditer(r"Rotation exacte\\s*:\\s*([^.]+)\\.", text))
    if not rotations:
        errors.extend(("exact role rotation missing", "transverse rotation entry missing"))
    elif len(rotations) > 1:
        errors.append("exact role rotation duplicated")
        if not any("Ingénieur transverse" in tuple(p.strip() for p in m.group(1).split(",")) for m in rotations):
            errors.append("transverse rotation entry missing")
    else:
        rotation = tuple(p.strip() for p in rotations[0].group(1).split(","))
        if "Ingénieur transverse" not in rotation:
            errors.append("transverse rotation entry missing")
        if rotation != ACTIVE_ROTATION:
            errors.append("active role rotation incomplete, duplicated or out of order")
    return errors

# Minimal fail-closed extension exercised in scratch, not applied to PR #97.
def validate_extended(text):
    text = strip_fenced_code(text)
    text = re.sub(r"(?s)<!--.*?(?:-->|$)", "", text)
    raw_html_block = re.search(r"(?im)^ {0,3}</?[A-Za-z][^>]*>", text) is not None
    errors = []
    if raw_html_block:
        errors.append("raw HTML blocks are unsupported in the authoritative role registry")
    errors.extend(validate_without_fence(text))
    return errors

def validate_without_fence(text):
    rows = re.findall(r"(?m)^\\|\\s*((M\\d{2}|R\\d{2})(?:\\s*—[^|]*)?)\\s*\\|\\s*([^|]+?)\\s*\\|", text)
    labels = tuple(label.strip() for label, _, _ in rows)
    declared = [role_id for _, role_id, _ in rows]
    errors = []
    if declared != list(ACTIVE_ROLE_IDS) or labels != ACTIVE_ROLE_LABELS or any(not r.strip() for _, _, r in rows):
        errors.append("active role index incomplete, duplicated, mislabeled, unordered or without responsibility")
    rotations = list(re.finditer(r"Rotation exacte\\s*:\\s*([^.]+)\\.", text))
    if not rotations:
        errors.extend(("exact role rotation missing", "transverse rotation entry missing"))
    elif len(rotations) > 1:
        errors.append("exact role rotation duplicated")
        if not any("Ingénieur transverse" in tuple(p.strip() for p in m.group(1).split(",")) for m in rotations):
            errors.append("transverse rotation entry missing")
    else:
        rotation = tuple(p.strip() for p in rotations[0].group(1).split(","))
        if "Ingénieur transverse" not in rotation:
            errors.append("transverse rotation entry missing")
        if rotation != ACTIVE_ROTATION:
            errors.append("active role rotation incomplete, duplicated or out of order")
    return errors

# Exact current roles/README.md text at blob 49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0.
REGISTRY = '''# Organisation JARVIS — un rôle = un chat = un jalon
Décision OWNER du 13 décembre 2026. Organisation active : OWNER → six responsables autonomes, sans hiérarchie intermédiaire. Extension OWNER du 14 décembre : trois renforts expérimentaux de production, sans nouveau jalon. Aucun poste de coordinateur, assistant, BA, architecte, builder, QA, researcher ou reviewer n'est attribué à un chat. Ce sont au besoin des méthodes de travail, pas des rôles organisationnels.

| Chat / rôle unique | Responsabilité intégrale |
|---|---|
| M01 | Infrastructure Oracle et transport |
| M02 | Runtime, modèle, intelligence et fonctionnement réel Hermes–Qwen |
| M03 | Autonomie sans chat, ressources dédiées |
| M04 | Premier projet utile |
| M05 | Pilotage iPhone |
| M06 | Multi-projets, expertise, progression |

Chaque responsable construit, teste, corrige, livre et actualise directement son périmètre dans ETAT.md. Aucun relais, attribution ou validation de routine requis. Dépendances matérielles seulement ; poursuivre ce qui peut avancer. Voir [ROADMAP.md](../ROADMAP.md), [MANDAT.md](../MANDAT.md) et [AGENTS.md](../AGENTS.md).

Les anciens fichiers de rôles sont des références historiques retirées de l'organisation active ; ne pas les charger comme instructions de mission. Leur historique Git reste intact. Cette décision porte sur le développement de JARVIS, pas sur la capacité du produit à organiser des tâches. Une preuve indépendante reste indépendante : ne pas inventer une validation. Son absence n'interdit pas le développement réversible. Les droits techniques, limites de coût et protection de Quant-Trade restent applicables.

## Renforts de production — décision OWNER 14 décembre

| Identité exacte | Périmètre exclusif | Mandat |
|---|---|---|
| R07 — Intégrateur fonctionnel | Composition de parcours entre modules existants | [Rôle, compétences et risques](r07-integration-fonctionnelle.md) |
| R08 — Expérimentateur intellectuel | Recherche appliquée et préconstruction intellectuelle Astra, expériences comparatives M02–M06 | [Rôle, compétences et risques](r08-experimentation-intellectuelle.md) |
| R09 — Ingénieur performance système | Performance de missions complètes à qualité préservée | [Rôle, compétences et risques](r09-performance-systeme.md) |

Le transverse reste chargé des raccords/correctifs ciblés ; R07 assemble des parcours complets, R08 poursuit la recherche appliquée et la préconstruction Astra et mesure l'effet intellectuel, R09 mesure le coût complet. Chaque titulaire demeure propriétaire de son code et de ses critères. Les renforts ne valident pas leur propre intégration et ne prennent pas les lots actifs. Skills existants réutilisés ; aucun nouveau registre. Rotation exacte : M01, M02, M03, M04, M05, M06, Ingénieur transverse, Intégrateur fonctionnel (R07), Expérimentateur intellectuel (R08), Ingénieur performance système (R09). Les anciens profils historiques ne sont pas réactivés. Voir [AGENTS.md](../AGENTS.md).
'''
rows = "\\n".join(line for line in REGISTRY.splitlines() if line.startswith("| M") or line.startswith("| R"))
rotation = "Rotation exacte : " + ", ".join(ACTIVE_ROTATION) + "."
fakes = {
    "fenced": "```markdown\\n" + rows + "\\n" + rotation + "\\n```",
    "html_comment": "<!--\\n" + rows + "\\n" + rotation + "\\n-->",
    "pre": "<pre>\\n" + rows + "\\n" + rotation + "\\n</pre>",
    "div": "<div>\\n" + rows + "\\n" + rotation + "\\n</div>",
}
assert validate_current(REGISTRY) == []
for name, fake in fakes.items():
    errors = validate_current(fake)
    assert bool(errors) == (name == "fenced"), (name, errors)
assert validate_extended(REGISTRY) == []
for name, fake in fakes.items():
    assert validate_extended(fake), (name, validate_extended(fake))
print("Python 3.13.5 scratch; exact PR #97 validator/patch fragments and current roles/README.md content.")
print("Current patch: visible registry PASS; fenced fake REJECTED; HTML comment, <pre>, <div> FALSE PASS.")
print("Extended scratch fix: visible registry PASS; all four non-authoritative forms REJECTED.")
print("10 assertions PASS; no full module or repository test suite executed.")
