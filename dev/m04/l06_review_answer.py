"""Lot 06: show selected findings from a prior pinned documentary review.

This is an editorial presentation of that specific reviewed note, not new
semantic inference, a reread of the seven sources, or a live capability test.
"""
import argparse
import os
import stat
import sys

from dev.m04.document_brief import MAX, bound, manual, need
from jarvis.core import Refusal, canonical, digest

REPORT_PIN = "90a9f2b1723c04f68fb48cb9ba71476b0bcfa94d2919e430b11ff8e37808fe17"
NOTE_PIN = "af298ef27d20cde2653cc707e610b61976d505a119c50306b51f4d4635b1fc4f"
REVISION = "f4c015a33d55eaba33e0dae5d721d2738740f29a"
NOTE_REVISION = "6cacc5a2b7dee914cb9aca1b2e46edb518f4d417"
NOTE_PATH = "dev/m04/plans/L06-lecture-sourcee.md"
QUESTIONS = {
    "perimetre": ("R01",7,"Que prévoyait ce lot ?",
                  "La spécification décrit cinq outils locaux en lecture seule. "
                  "Ce n’est pas un accès général à la machine."),
    "tests": ("R02",8,"Quelle vérification est attestée ?",
              "Le journal archivé consigne cinq tests ciblés réussis. La livraison cite ce même journal : "
              "ce ne sont pas deux exécutions indépendantes."),
    "activation": ("R03",9,"Cela démontre-t-il une activation réelle ?",
                   "Non. Les pièces ne prouvent pas que le terminal général, le web ou le navigateur "
                   "étaient activés. Elles ne disent pas ce qui fonctionne aujourd’hui."),
}


def answer(review_bytes, receipt_bytes, question=None, private_ref=None):
    need(type(review_bytes) is bytes and 0 < len(review_bytes) <= MAX and digest(review_bytes) == NOTE_PIN)
    data = bound(receipt_bytes, REPORT_PIN)
    counts = manual(data)
    need(data["project"] == "JARVIS" and data["commit"] == REVISION
         and data["mode"] == "HISTORICAL_CAPTURE_ONLY")
    if private_ref is not None:
        need(question is None)
        line = next((v[1] for v in QUESTIONS.values() if v[0] == private_ref),None)
        need(line is not None)
        return {"note_de_relecture":NOTE_PATH,"revision_note":NOTE_REVISION,"ligne_LF":line}
    need(question is None or question in QUESTIONS)
    selected = QUESTIONS.values() if question is None else [QUESTIONS[question]]
    return {"lecture_manuelle":{"documents":counts["documents_lus"],
                               "references":counts["references_relevees"]},
            "reponses":[{"question":q,"reponse":a,"reference":ref} for ref,_,q,a in selected],
            "origine":"Les réponses reprennent la note métier déjà relue ; les comptages viennent du reçu de lecture.",
            "limite":"Restitution historique. Aucun fichier source rouvert, aucun test rejoué, aucun modèle appelé."}


def read_bounded(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as src:
        info = os.fstat(fd)
        need(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX)
        data = src.read(MAX+1)
        need(len(data) <= MAX)
        return data


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--review",required=True,help="local, independently pinned M04 reviewed note")
    p.add_argument("--receipt",required=True,help="local, pinned redacted M03/M06 report")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--question", choices=tuple(QUESTIONS))
    group.add_argument("--private-reference", choices=[x[0] for x in QUESTIONS.values()])
    a = p.parse_args(argv)
    try:
        out = answer(read_bounded(a.review),read_bounded(a.receipt),a.question,a.private_reference)
    except (Refusal, ValueError, UnicodeError, OSError, RecursionError, TypeError, KeyError):
        print("Sources de relecture non reconnues : aucune réponse émise.",file=sys.stderr)
        return 2
    print(canonical(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
