"""M05 DEV · Render M04's typed documentary brief without source identifiers.

Only the two independently replayed and pinned variants are admitted by this
DEV fixture adapter. Neither mode opens documents, asserts current service
health, or grants access to the private citation resolver.
"""
from __future__ import annotations

import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import runpy
import sys


SHARED=runpy.run_path(str(Path(__file__).with_name("render_m03_delivery.py")))
PIN={"l06":"58797b12c31f315eccadbad438e8c259ca5e8618b72e70c612bbfb1d2596ca62","readback":"4a4ccf0f740cac9be6990a524e1d67fa5108fbc5e58fa5baa0356be6698ae671"}
STATUS={
    "COMPTAGE_HISTORIQUE":("Comptage historique","Reçu de lecture"),
    "PREVU":("Prévu","Note relue"),
    "TEST_ARCHIVE":("Test archivé","Note relue"),
    "NON_ETABLI":("Activation non établie","Note relue"),
    "ACTUALITE_NON_VERIFIEE":("État actuel non vérifié",None),
    "SOURCE_NON_FOURNIE":("Source non fournie",None),
}
TYPE={"COMPTAGE_HISTORIQUE":"recu_de_lecture","PREVU":"note_metier_relue",
      "TEST_ARCHIVE":"note_metier_relue","NON_ETABLI":"note_metier_relue"}
CASES={
    "l06":("Brief du lot 06","Dossier historique relu.",
           ("COMPTAGE_HISTORIQUE","PREVU","TEST_ARCHIVE","NON_ETABLI","ACTUALITE_NON_VERIFIEE")),
    "readback":("Brief d’une remise de test","Dossier synthétique déjà relu, distinct du lot 06.",
                ("COMPTAGE_HISTORIQUE","SOURCE_NON_FOURNIE","SOURCE_NON_FOURNIE","SOURCE_NON_FOURNIE","ACTUALITE_NON_VERIFIEE")),
}
CSS=SHARED["CSS"]+"""
.badge{display:inline-block;font-size:.875rem;line-height:1.35;font-weight:650;color:#0a5b63;background:#e4f4f4;padding:4px 8px;border-radius:6px}
article[data-brief-status=NON_ETABLI] .badge,article[data-brief-status=ACTUALITE_NON_VERIFIEE] .badge,
article[data-brief-status=SOURCE_NON_FOURNIE] .badge{color:#68400a;background:#fff2d6}
.source{font-size:.875rem;color:#41526b}"""


def verified(raw,case,expected_sha256):
    require=SHARED["require"]
    require(type(raw) is bytes and 0<len(raw)<=32_768 and case in CASES and expected_sha256==PIN[case]
            and hashlib.sha256(raw).hexdigest()==expected_sha256)
    value=json.loads(raw.decode("utf-8"), object_pairs_hook=SHARED["exact_pairs"])
    require(type(value) is dict and set(value)=={"schema","portee","reponses","nouvelle_lecture","fraicheur_etablie","limite"}
            and value["schema"]=="JARVIS-M04-DOCUMENTARY-BRIEF/1"
            and value["portee"]=="RESTITUTION_HISTORIQUE"
            and value["nouvelle_lecture"] is False and value["fraicheur_etablie"] is False
            and type(value["limite"]) is str and 0<len(value["limite"])<=300
            and type(value["reponses"]) is list and len(value["reponses"])==5)
    questions=set()
    for row,status in zip(value["reponses"],CASES[case][2]):
        require(type(row) is dict and set(row)=={"question","statut","reponse","source"} and row["statut"]==status
                and all(type(row[k]) is str and 0<len(row[k])<=600 for k in ("question","reponse")))
        require(row["question"] not in questions)
        questions.add(row["question"])
        source=row["source"]
        if status in TYPE:
            require(type(source) is dict and set(source)=={"type","repere"} and source["type"]==TYPE[status]
                    and type(source["repere"]) is str and 0<len(source["repere"])<=32)
        else:
            require(source is None)
    return value


def render(raw,case,expected_sha256):
    data=verified(raw,case,expected_sha256)
    header,scope,_=CASES[case]
    rows=[]
    for row in data["reponses"]:
        status=row["statut"]
        title,source=STATUS[status]
        credit=f'<p class="source">{source}</p>' if source else ""
        rows.append(f'<article data-brief-status="{status}"><small class="badge">{title}</small>'
                    f'<h2>{escape(row["question"])}</h2><p>{escape(row["reponse"])}</p>{credit}</article>')
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Brief documentaire DEV</title><style>{CSS}</style></head>
<body><main data-brief-profile="{case}"><header><small>JARVIS / ESSAI DE DÉVELOPPEMENT HORS LIGNE</small>
<h1>{header}</h1><p>{scope} Ce brief ne vérifie pas ce qui fonctionne aujourd’hui.</p></header>
{"".join(rows)}
<article><details><summary>Comment lire ces états</summary><p>{escape(data["limite"])}</p></details></article>
<footer>Vue DEV. Aucun lien vers les références ni accès au canal privé.</footer></main></body></html>"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case",required=True,choices=tuple(CASES))
    parser.add_argument("--brief-sha256",required=True)
    parser.add_argument("--webkit-json",action="store_true")
    args=parser.parse_args()
    try:
        html=render(sys.stdin.buffer.read(32769),args.case,args.brief_sha256)
    except (ValueError,TypeError,KeyError,RecursionError,UnicodeError):
        sys.exit("Brief non affiché : le reçu ou son périmètre n’a pas été vérifié.")
    raw=html.encode("utf-8")
    if args.webkit_json:
        h=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        raw=json.dumps(dict(html=html,git_blob=h),ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(raw)


if __name__=="__main__":
    main()
