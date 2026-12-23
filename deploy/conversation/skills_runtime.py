"""Interpreter for bounded, data-only milestone skills. Never evaluates generated code."""

import hashlib
import json
import re
from pathlib import Path

import revision

TARGETS = {
    "bilan": ("acquis", "reste", "action", "source"),
    "suite": ("action", "reste", "source"),
    "preuves": ("acquis", "critere", "reste", "source"),
}
VERBS = ("Vérifier", "Documenter", "Établir la preuve de")
BASE = Path(__file__).resolve().parent
VERSIONED = (
    "chat.py",
    "learning.py",
    "skills_runtime.py",
    "evaluate_skill.py",
    "workshop.py",
    "revision.py",
    "roadmap.json",
    "app.js",
    "index.html",
    "style.css",
)


class Invalid(ValueError):
    pass


def encode(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def fingerprint(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def release_id():
    return fingerprint(
        {
            name: hashlib.sha256((BASE / name).read_bytes()).hexdigest()
            for name in VERSIONED
        }
    )


def select(question):
    match = re.fullmatch(
        r"/jalon (M0[1-6])(?: (bilan|suite|preuves))?", question.strip()
    )
    if match:
        return match[1], match[2] or "bilan"
    return None


def validate(plan):
    if type(plan) is not dict or set(plan) != {"target", "blocks", "verb"}:
        raise Invalid("Format de compétence refusé")
    target, blocks = plan["target"], plan["blocks"]
    if type(target) is not str or target not in TARGETS or type(blocks) is not list:
        raise Invalid("Périmètre inconnu")
    if len(blocks) != len(TARGETS[target]) or any(type(x) is not str for x in blocks):
        raise Invalid("Composition non admise")
    if set(blocks) != set(TARGETS[target]) or plan["verb"] not in VERBS:
        raise Invalid("Composition non admise")


def fields(document, role):
    lines = document["text"].splitlines()
    if not lines:
        raise Invalid("Source vide")
    parts = [part.strip() for part in lines[0].split("|")]
    if (
        len(parts) != 5
        or parts[0]
        or parts[-1]
        or parts[1] != role
        or not all(parts[2:4])
    ):
        raise Invalid("Ligne incohérente")
    return parts[2], parts[3]


def render(plan, role, docs):
    validate(plan)
    if not re.fullmatch(r"M0[1-6]", role) or len(docs) != 2:
        raise Invalid("Jalon ou sources invalides")
    paths = ["ROADMAP.md", "evidence/oracle/conversation-2026-12-23/README.md"]
    for doc, path in zip(docs, paths):
        if doc["name"] != path + "@" + revision.REVISION:
            raise Invalid("Mauvaise version des pièces")
    _, criterion = fields(docs[0], role)
    observed, remaining = fields(docs[1], role)
    if observed.casefold() == remaining.casefold():
        raise Invalid("Critères contradictoires")
    action = {
        "M01": "la stabilité de l’hôte pendant une mission et après restauration",
        "M02": "la qualité des décisions sur des cas réservés à budget égal",
        "M03": "la reprise d’une tâche interrompue sans double exécution",
        "M04": "la décision sur une révision Git précise avec une référence indépendante",
        "M05": "le STOP et la reprise depuis Safari sur un profil de recette isolé",
        "M06": "la continuité des journaux aux échéances de 24 h, 7 j et 30 j",
    }[role]
    blocks = {
        "acquis": f"Acquis — {observed} [2]",
        "reste": f"À établir — {remaining} [2]",
        "action": f"Prochaine action — {plan['verb']} {action} [2]",
        "critere": f"Critère — {criterion} [1]",
        "source": f"{role} · Révision {revision.REVISION[:7]} · Roadmap [1] et bilan [2]",
    }
    return "\n\n".join(blocks[name] for name in plan["blocks"])


def frozen_docs(role):
    raw = (BASE / "roadmap.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != revision.SHA256:
        raise Invalid("Instantané non conforme")
    return json.loads(raw)[role]


def run(plan, role, docs):
    # A user attachment must never take the place of a controller-provided Git row.
    original = [{"name": d["name"], "text": d["text"]} for d in docs]
    if original != frozen_docs(role):
        raise Invalid("Substitution de pièce")
    return render(plan, role, original)
