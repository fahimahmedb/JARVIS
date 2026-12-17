"""Compile an evidence-led decision brief from pinned acceptance exhibits (DEV).

The caller admits the exhibits and their independently known content pins.
Checks establish integrity and consistency, not authorship, execution or real-time status.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import re
import sys
import unicodedata

from dev.m04.document_brief import hexof, need
from dev.m04.l06_review_answer import read_bounded
from jarvis.core import Refusal, canonical, digest
from jarvis.model import strict_json

SCHEMA = "JARVIS-M04-ACCEPTANCE-DOSSIER/1"
OUTPUT = "JARVIS-M04-ACCEPTANCE-BRIEF/1"
MAX_BYTES = 65536
MAX_FIELD = 180
ROLES = {"PLAN", "TEST", "USAGE"}
TOKEN = re.compile(r"[a-z][a-z0-9_]{0,31}")
EXHIBIT = re.compile(r"E[0-9]{2}")
ENV = {"DEV", "PILOTE", "PRODUCTION"}
RESULTS = {"PASS", "FAIL"}


def decode(raw, pin, maximum=MAX_BYTES):
    need(type(raw) is bytes and 0 < len(raw) <= maximum and hexof(pin, 64) and digest(raw) == pin)
    return strict_json(raw.decode("utf-8"))


def text(value):
    need(type(value) is str and 0 < len(value) <= MAX_FIELD and value == value.strip()
         and all(unicodedata.category(c)[0] != "C" for c in value) and "<" not in value and ">" not in value)
    return value


def exact(value, keys):
    need(type(value) is dict and value.keys() == set(keys))


def token(value, pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def date(value):
    need(type(value) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",value))
    return datetime.strptime(value,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def manifest(raw, pin):
    doc=decode(raw,pin)
    exact(doc, ("schema","case","checked_at","target","exhibits"))
    need(doc["schema"]==SCHEMA and token(doc["case"],TOKEN) and doc["target"] in ENV)
    now=date(doc["checked_at"])
    refs=doc["exhibits"]
    need(type(refs) is list and 1 <= len(refs) <= 12)
    pins={}
    for entry in refs:
        exact(entry, ("id","role","sha256"))
        eid=entry["id"]
        need(token(eid,EXHIBIT) and eid not in pins and entry["role"] in ROLES and hexof(entry["sha256"],64))
        pins[eid]=(entry["role"],entry["sha256"])
    need(sum(role=="PLAN" for role,_ in pins.values())==1)
    return doc, now, pins


def facts(raw, pin, eid, role, now):
    need(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES and digest(raw)==pin)
    lines=raw.splitlines()
    need(1 <= len(lines) <= 64)
    for position,line in enumerate(lines,1):
        need(0 < len(line) <= 4096)
        row=strict_json(line.decode("utf-8"))
        if role=="PLAN":
            exact(row, ("topic","label","criterion","critical"))
            need(token(row["topic"],TOKEN) and type(row["critical"]) is bool)
            text(row["label"])
            text(row["criterion"])
        else:
            exact(row, ("topic","environment","execution","observation_sha256","observed_at","result"))
            need(token(row["topic"],TOKEN) and row["environment"] in ENV and row["result"] in RESULTS
                 and token(row["execution"],TOKEN) and hexof(row["observation_sha256"],64)
                 and date(row["observed_at"]) <= now)
        yield row, {"piece":eid,"ligne":position}


def evidence_shape(row):
    # All fields defining a result except the archival alias and a duplicated occurrence.
    return (row["topic"],row["environment"],row["result"],row["observed_at"])


def summarize(rows, target):
    """Deduplicate by receipt or run id; never infer independence from repeated mentions."""
    aliases=defaultdict(set)
    shapes=defaultdict(set)
    sources=defaultdict(list)
    for row,coord in rows:
        digest_id=row["observation_sha256"]
        aliases[row["execution"]].add(digest_id)
        shapes[digest_id].add(evidence_shape(row))
        sources[digest_id].append(coord)
    # Contradictory claims about the same digest or the same declared run fail closed.
    conflict=any(len(v)>1 for v in aliases.values()) or any(len(v)>1 for v in shapes.values())
    if conflict:
        return {"etat":"IDENTITE_CONTRADICTOIRE","preuves_distinctes":None,"mentions":len(rows),
                "preuves":[coord for _,coord in rows],"date_derniere":None}
    comparable=[(h,next(iter(s))) for h,s in shapes.items() if next(iter(s))[1]==target]
    if not comparable:
        return {"etat":"HORS_ENVIRONNEMENT" if rows else "NON_ETABLI",
                "preuves_distinctes":0,"mentions":len(rows),"preuves":[coord for _,coord in rows],
                "date_derniere":None}
    outcomes={s[2] for h,s in comparable}
    state="RESULTATS_CONTRADICTOIRES" if len(outcomes)>1 else (
        "POSITIF_CONSIGNE" if outcomes=={"PASS"} else "ECHEC_CONSIGNE")
    return {"etat":state,"preuves_distinctes":len(comparable),
            "mentions":sum(len(sources[h]) for h,_ in comparable),
            "preuves":[sources[h][0] for h,_ in comparable],
            "date_derniere":max(s[3] for _,s in comparable)}


def compile_brief(raw_manifest, manifest_pin, exhibits):
    """Compile the accepted statements, archived tests and dated use separately."""
    doc, now, pins=manifest(raw_manifest, manifest_pin)
    need(type(exhibits) is dict and exhibits.keys()==pins.keys())
    requirements={}
    evidence=defaultdict(list)
    for eid,(role,pin) in pins.items():
        for row,coord in facts(exhibits[eid],pin,eid,role,now):
            if role=="PLAN":
                key=row["topic"]
                need(key not in requirements)
                requirements[key]=(row,coord)
            else:
                evidence[(row["topic"],role)].append((row,coord))
    need(1 <= len(requirements) <= 16 and all(key in requirements for key,_ in evidence))
    # The same observation cannot establish an archived test *and* actual use.
    # Require globally scoped execution IDs from the trusted owner of the exhibits.
    digest_topics=defaultdict(set)
    execution_tiers=defaultdict(set)
    for (key,kind),entries in evidence.items():
        for row,_ in entries:
            digest_topics[row["observation_sha256"]].add((key,kind))
            execution_tiers[row["execution"]].add(kind)
    need(all(len(v)==1 for v in digest_topics.values())
         and all(len(v)==1 for v in execution_tiers.values()))
    outgoing=[]
    for key,(row,ref) in requirements.items():
        t=summarize(evidence[(key,"TEST")],doc["target"])
        u=summarize(evidence[(key,"USAGE")],doc["target"])
        hold="preuve contradictoire à réconcilier" if any("CONTRADICTOIRE" in x["etat"] for x in (t,u)) else (
              "échec de recette ou d’usage à corriger" if any(x["etat"]=="ECHEC_CONSIGNE" for x in (t,u)) else (
              "observation datée à compléter dans l’environnement visé" if u["etat"]!="POSITIF_CONSIGNE" else None))
        outgoing.append({"point":row["label"],"critere":row["criterion"],"exigence":ref,"critique":row["critical"],
                         "tests_archives":t,"usage_date":u,"suite_proposee":hold})
    unresolved=sum(x["critique"] and x["suite_proposee"] is not None for x in outgoing)
    return {"schema":OUTPUT,"cible":doc["target"],"criteres":outgoing,
            "blocages_documentaires_critiques":unresolved,
            "etat_du_service_maintenant":"NON_VERIFIE_PAR_CE_DOSSIER",
            "decision":"NE_PAS_CONCLURE_A_LA_MISE_EN_SERVICE" if unresolved else "PREUVES_DATEES_DISPONIBLES_A_RELIRE",
            "limite":"Une pièce épinglée atteste ce qu’elle consigne, pas l’identité de son auteur ni un service actuel."}


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--manifest",required=True)
    cli.add_argument("--manifest-pin",required=True)
    cli.add_argument("--exhibit",action="append",required=True,help="one EID=path for each admitted local exhibit")
    args=cli.parse_args(argv)
    try:
        raw=read_bounded(args.manifest)
        _,_,expected=manifest(raw,args.manifest_pin)
        paths={}
        for spec in args.exhibit:
            eid,sep,path=spec.partition("=")
            need(sep and eid in expected and eid not in paths and path)
            paths[eid]=path
        need(paths.keys()==expected.keys())
        out=compile_brief(raw,args.manifest_pin,{k:read_bounded(v) for k,v in paths.items()})
    except (Refusal, ValueError, UnicodeError, OSError, RecursionError, TypeError, KeyError):
        print("Dossier ou preuve refusés : aucun brief émis.",file=sys.stderr)
        return 2
    print(canonical(out))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
