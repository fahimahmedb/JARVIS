"""Separate verified JARVIS documentary stages from a production claim.

Consumes the exact five existing receipts, supplied as local bytes. It neither
starts a check on Oracle nor discovers new or newer evidence from the network.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dev.m04.document_brief import need
from dev.m04.evidence_synthesis import decode
from dev.m04.l06_review_answer import read_bounded
from jarvis.core import Refusal, canonical

# Aliases for the accepted, rehashed bytes. Do not mix the receipts of separate tests.
PINS = {
    "oracle_text": "d3a65bcf7b260b932964c96989d9735a6c206900885569175450c32b71a6aa32",
    "local_worker": "34cdc8c68bcad69795388e1d1267ef36dc0c29c7665b27826751c0e8493d8127",
    "offline_readback": "5b280f2d56c9d2593c13dae8d2b3615a26bf642a215e4fcee51591de981f2318",
    "desktop_view": "710edf459dd67ad000033ff4f320b9ac755ddd021398b89db72a95bfbf43b5b6",
    "editorial_tool": "7315b2ab4c6941ffc97897c1c31fce84fca1e636d5a90bb16cf9c5a31213875f",
}
READBACK_SCHEMA="JARVIS-M04-DOCUMENTARY-BRIEF/1"


def compose(receipts):
    need(type(receipts) is dict and receipts.keys()==PINS.keys())
    rows={k:decode(v,PINS[k]) for k,v in receipts.items()}
    text=rows["oracle_text"]
    live=text["result"]
    need(text["date_utc"]=="2026-12-17" and live["text_canary"]=="PASS" and live["tool_calls"]==0 and
         live["wire_calls"]==1 and live["final_equals_wire"] is True and
         live["socket_peer_matches_process"] is True and live["pinned_model_mapped_by_process"] is True)

    agent=rows["editorial_tool"]
    nominal,refused=agent["nominal"],agent["wrong_references"]
    need(agent["real_model_calls"]==0 and agent["oracle_used"] is False
         and agent["original_dossier_used"] is False and agent["production_service_used"] is False
         and nominal["tours_agent"]==refused["tours_agent"]==2
         and nominal["lectures_preuves"]==refused["lectures_preuves"]==1
         and nominal["publication"]["schema"]==READBACK_SCHEMA
         and len(nominal["publication"]["reponses"])==5
         and refused["publication"] is None and refused["preuves_permutees_refusees"] is True)

    w=rows["local_worker"]
    green=w["independent_cases"]
    need(w["same_task_generation_ticket"] is True and w["different_stores_and_leases"] is True
         and w["foreign_checks_refused"]==4 and len(green)==2
         and all(row["worker_result"]=="DONE_VERIFIED" and row["receipts"]==1 and
                 row["model_used"] is False and row["separate_process_session"] is True for row in green)
         and w["v2_stop_after_reading"]["receipts"]==0
         and w["v2_stop_after_reading"]["worker_result"]=="STOP"
         and w["real_mission"] is False and w["oracle_used"] is False and w["service_installed"] is False)

    s=rows["offline_readback"]
    need(s["source_archive_absent_at_readback"] is True and s["performed_attempts"]==1
         and s["new_model_calls"]==0 and s["network_deliveries"]==0
         and s["nominal"]["publication"]["schema"]==READBACK_SCHEMA and s["interrupted"]["publication"] is None)

    mobile=rows["desktop_view"]
    m=mobile["summary"]
    need(mobile["source"]["sha256"]==PINS["offline_readback"]
         and mobile["exact_render_of_nominal_readback"] is True and m["replacements"]==6
         and m["widths"]==[320,393,430] and m["zooms"]==[100,200] and m["old_brief_rows_after_replacement"]==0)

    return {
        "schema":"JARVIS-M04-SCOPED-QUALIFICATION-BRIEF/1",
        "acquis":[
            {"preuve":"oracle_text","perimetre":"Oracle ARM, Qwen réel, un échange texte daté du 17 décembre.",
             "limite":"Aucun appel d’outil et aucun dossier traité."},
            {"preuve":"editorial_tool","perimetre":"Le vrai Hermes restitue cinq constats du dossier historique et refuse les citations permutées.",
             "limite":"Fournisseur simulé, pièces d’origine non rouvertes."},
            {"preuve":"local_worker","perimetre":"Deux files DEV détachées produisent chacune un reçu ; leurs reçus croisés et la publication après STOP sont refusés.",
             "limite":"Tâches fictives, fournisseur simulé, pas le service Oracle."},
            {"preuve":"offline_readback","perimetre":"Une remise SQLite fictive relue après disparition de l’archive ; aucune deuxième tentative.",
             "limite":"Un historique n’est pas une nouvelle lecture."},
            {"preuve":"desktop_view","perimetre":"WebKit sur ordinateur efface l’ancien brief sur les six cas de remplacement.",
             "limite":"Pas de test Safari sur iPhone ou de remise via canal privé."},
        ],
        "conclusion":"Les pièces ne démontrent pas le service documentaire autonome de bout en bout.",
        "preuves_manquantes":[
            "Un essai unique où le vrai Qwen choisit l’outil autorisé, reçoit sa preuve et l’utilise correctement.",
            "Une demande admise, traitée et relue sans intervention par le vrai service, avec reçu lié à cette tentative.",
            "La consultation de la même remise dans Safari sur l’iPhone par le canal privé prévu.",
        ],
        "statut_actuel":"NON_VERIFIE_PAR_CETTE_RELECTURE",
    }


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--receipt-dir",required=True,
                     help="local copies named oracle_text.json, local_worker.json, offline_readback.json, desktop_view.json, editorial_tool.json")
    args=cli.parse_args(argv)
    try:
        base=Path(args.receipt_dir)
        result=compose({key:read_bounded(base/(key+".json")) for key in PINS})
    except (Refusal, ValueError, UnicodeError, KeyError, TypeError, OSError, RecursionError):
        print("Reçu absent ou non reconnu : aucune qualification produite.",file=sys.stderr)
        return 2
    print(canonical(result))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
