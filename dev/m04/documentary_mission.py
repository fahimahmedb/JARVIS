"""Bounded documentary questions over already-held sources. No reader or queue writes.

An authorized host supplies bytes from a private scope and independently known pins.
This adapter neither grants access, claims a lease, nor treats its output as a current status.
"""
from __future__ import annotations

import argparse
import re
import sys

from dev.m04.document_brief import MAX, bound, hexof, integer, manual, need
from dev.m04.l06_review_answer import REPORT_PIN, answer, read_bounded
from jarvis.core import Refusal, canonical, digest
from jarvis.model import strict_json

DELIVERY_SCHEMA = "JARVIS-M03-OFFLINE-DOSSIER-DELIVERY/1"
SOURCE_SCHEMA = "JARVIS-M04-DOCUMENTARY-BRIEF/1"
QUESTION_KEYS = {
    "perimetre": ("Que prévoyait ce lot ?", "PREVU"),
    "tests": ("Quelle vérification est attestée ?", "TEST_ARCHIVE"),
    "activation": ("Cela démontre-t-il une activation réelle ?", "NON_ETABLI"),
    "documents": ("Combien de documents et de références ont été relevés ?", "COMPTAGE_HISTORIQUE"),
    "actuel": ("Que fait le système aujourd’hui ?", "ACTUALITE_NON_VERIFIEE"),
}


def readback_report(raw, *, request_id, attempt, plan_pin, delivery_pin, report_pin):
    """Read the exact M03 envelope as data. Never touches an M03 database."""
    need(type(raw) is bytes and 0 < len(raw) <= MAX)
    need(type(request_id) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", request_id))
    need(integer(attempt, 1) and all(hexof(pin, 64) for pin in (plan_pin, delivery_pin, report_pin)))
    value = strict_json(raw.decode("utf-8"))
    need(type(value) is dict and value.keys() == {"schema", "request_id", "attempt", "status",
                                                  "report", "delivery_sha256"})
    need(value["schema"] == DELIVERY_SCHEMA and value["status"] == "DELIVERED_OFFLINE_READ"
         and value["request_id"] == request_id and type(value["attempt"]) is int and value["attempt"] == attempt)
    payload = {k: v for k, v in value.items() if k != "delivery_sha256"}
    need(value["delivery_sha256"] == delivery_pin == digest(canonical(payload).encode("utf-8")))
    report = canonical(value["report"]).encode("utf-8")
    data = bound(report, report_pin)
    manual(data)
    need(data["plan_sha256"] == plan_pin)
    return report


def documentary_brief(questions, *, report, report_pin, note=None):
    """Admitted historical facts only. Select an ordered subset of fixed question keys."""
    need(type(questions) in (tuple, list) and 1 <= len(questions) <= len(QUESTION_KEYS))
    need(all(type(k) is str and k in QUESTION_KEYS for k in questions)
         and len(set(questions)) == len(questions))
    data = bound(report, report_pin)
    counts = manual(data)
    editorial = {}
    if note is not None:
        need(report_pin == REPORT_PIN)
        editorial = dict(zip(("perimetre", "tests", "activation"), answer(note, report)["reponses"], strict=True))
    rows = []
    for key in questions:
        question, status = QUESTION_KEYS[key]
        source = None
        if key == "documents":
            n, m = counts["documents_lus"], counts["references_relevees"]
            sentence = f"La lecture manuelle a relevé {n} documents et {m} références."
            source = {"type": "recu_de_lecture", "repere": "Comptages"}
        elif key == "actuel":
            sentence = "Le reçu ne montre pas ce qui fonctionne maintenant. Il faut une vérification actuelle."
        elif key in editorial:
            row = editorial[key]
            need(row["question"] == question)
            sentence = row["reponse"]
            source = {"type": "note_metier_relue", "repere": row["reference"]}
        else:
            status = "SOURCE_NON_FOURNIE"
            sentence = "Le reçu de comptage seul ne permet pas de répondre à cette question."
        rows.append({"question": question, "statut": status, "reponse": sentence, "source": source})
    return {"schema": SOURCE_SCHEMA, "portee": "RESTITUTION_HISTORIQUE",
            "reponses": rows, "nouvelle_lecture": False, "fraicheur_etablie": False,
            "limite": "Ni les pièces d’origine ni les tests n’ont été rejoués. Ceci n’est pas un état du service."}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--receipt", help="already pinned raw redacted report")
    source.add_argument("--readback", help="already-exported pinned M03 redacted delivery")
    p.add_argument("--report-pin", required=True)
    p.add_argument("--note", help="the exact authorized L06 reviewed note only")
    p.add_argument("--request-id")
    p.add_argument("--attempt", type=int)
    p.add_argument("--plan-pin")
    p.add_argument("--delivery-pin")
    p.add_argument("questions", nargs="+", choices=tuple(QUESTION_KEYS))
    a = p.parse_args(argv)
    try:
        args = dict(request_id=a.request_id, attempt=a.attempt, plan_pin=a.plan_pin, delivery_pin=a.delivery_pin)
        need((all(v is not None for v in args.values()) if a.readback
              else all(v is None for v in args.values())))
        raw = read_bounded(a.readback or a.receipt)
        if a.readback:
            raw = readback_report(raw, **args, report_pin=a.report_pin)
        result = documentary_brief(a.questions, report=raw, report_pin=a.report_pin,
                                    note=read_bounded(a.note) if a.note else None)
    except (Refusal, ValueError, UnicodeError, OSError, RecursionError, TypeError, KeyError):
        print("Restitution refusée : aucune réponse émise.", file=sys.stderr)
        return 2
    print(canonical(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
