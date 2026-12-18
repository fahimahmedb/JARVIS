"""L06 advice from the already-redacted reviewed note, never aggregate counts."""
from __future__ import annotations

import argparse
import sys

from dev.m04.evidence_synthesis import summarize
from dev.m04.l06_review_answer import NOTE_PIN, read_bounded
from jarvis.core import Refusal, canonical, digest

SCHEMA="JARVIS-M04-L06-TOOL-ADVICE/1"
ORIGINE="NOTE_HISTORIQUE_RELUE"
TOOLS={
    "git.manifest": ("Lire le manifeste au commit exact.","Manifeste et source exacts."),
    "git.source": ("Lire uniquement une source déclarée au commit exact.","Source exacte ; source non déclarée et commit obsolète refusés."),
    "python.syntax": ("Vérifier la syntaxe Python sans exécution.","Contrôle de syntaxe sans exécuter le code."),
    "task.verify": ("Relire la preuve d’une tâche sans écriture.","Vérification et état sans écriture."),
    "project.status": ("Consulter l’état d’un seul projet.","Vérification et état sans écriture."),
}
GROUP="JOURNAL_ARCHIVE_UNIQUE"


def need(value):
    if not value:
        raise Refusal("M04_L06_ADVICE_REFUSED")


def _test(tool,result,execution,date,ref):
    row=dict(topic=tool,environment="DEV",result=result,observed_at=date,execution=execution,
             observation_sha256=digest(canonical([tool,result,execution]).encode()))
    return row,{"piece":ref}


def _compose(note,*,contradiction_fixture=False):
    need(type(note) is bytes and digest(note)==NOTE_PIN and type(contradiction_fixture) is bool)
    rows=[]
    for tool,(expected,coverage) in TOOLS.items():
        # One underlying archive for all five entries. The role- and tool-
        # scoped records are editorial annotations, not five executions.
        proofs=[_test(tool,"PASS","journal_archive_unique","historique_sans_date_verifiee","R02")]
        if contradiction_fixture and tool=="git.source":
            proofs.append(_test(tool,"FAIL","contre_preuve_fictive","simulation","X01"))
        archive=summarize(proofs,"DEV")
        conflict=archive["etat"]=="RESULTATS_CONTRADICTOIRES"
        rows.append(dict(outil=tool,
           exigence={"etat":"SPECIFIE","constat":expected,"ref":"R01"},
           livraison={"etat":"DECLAREE_DANS_LE_DOSSIER_DU_LOT","ref":"R03"},
           test={"etat":"EN_DESACCORD" if conflict else "POSITIF_ARCHIVE",
                 "constat":"Une contre-preuve contredit la lecture au commit exact." if conflict else coverage,
                 "refs":[r["piece"] for r in archive["preuves"]],"groupe":GROUP},
           usage_prouve={"etat":"NON_ETABLI","constat":"Aucune preuve d’usage par le service dans ces pièces."},
           inconnue="Activation ou fonctionnement actuels non vérifiés."))
    action=("Suspendre l’avis sur git.source : réconcilier la contre-preuve sur le refus d’un commit obsolète."
            if contradiction_fixture else
            "Ne pas annoncer les cinq outils comme opérationnels. Vérifier d’abord git.source au commit exact sur une demande admise.")
    return dict(schema=SCHEMA,origine="CONTRE_EPREUVE_SYNTHETIQUE" if contradiction_fixture else ORIGINE,
                decision="ABSTENTION_SUR_GIT_SOURCE" if contradiction_fixture else "USAGE_REEL_NON_ETABLI",
                prochaine_action=action,outils=rows,journaux_archives_independants=1,
                limite="Note déjà relue : ni nouvelle lecture des pièces, ni nouveau test, ni état actuel.")


def historical_advice(note):
    return _compose(note)


def challenge_fixture(note):
    """Teaching/validation counterexample, not an item that can enter historical delivery."""
    return _compose(note,contradiction_fixture=True)


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--reviewed-note",required=True)
    arg=cli.parse_args(argv)
    try:
        out=historical_advice(read_bounded(arg.reviewed_note))
    except (Refusal,OSError,ValueError,TypeError):
        print("Avis non disponible : source de relecture non reconnue.",file=sys.stderr)
        return 2
    print(canonical(out))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
