"""Private, read-only DEV projection for a pinned, independently obtained receipt.

No repository/file/URL lookup. The private evidence envelope stays with its
authorized reader. References in the short view are local to that envelope.
"""
import argparse
import re
import sys

from jarvis.core import Refusal, canonical, digest
from jarvis.model import strict_json

MAX = 131072
CARDS = "JARVIS-M04-EVIDENCE-CARDS/1"
MANUAL = "JARVIS-M03-MANUAL-READ-AND-REVIEW/1"
VERIFIED = "LITERAL_ANCHOR_VERIFIED_SEMANTIC_REVIEW_NEEDED"
KINDS = {"REQUIREMENT": "Exigence écrite", "ARCHIVED_TEST": "Test archivé",
         "LIVE_OPERATION": "Activation réelle"}
STATUS = {
    VERIFIED: "Le passage a été retrouvé à la ligne indiquée ; son sens reste à relire.",
    "SOURCE_KIND_MISMATCH": "Le type de pièce ne permet pas de répondre à cette question.",
    "NOT_REQUESTED": "Ce point n’a pas été recherché dans cette pièce.",
    "NO_LITERAL_MATCH": "Le marqueur recherché n’a pas été trouvé dans cette pièce.",
    "LINE_NOT_RETAINED": "La ligne visée ne figure pas parmi les références retenues.",
    "NOT_ESTABLISHED_BY_OFFLINE_EVIDENCE": "La lecture hors ligne ne démontre pas une activation réelle.",
}
SCOPE = {"commit","mode","project","plan_sha256","handoff_sha256",
         "literal_review_sha256","schema","status","report_sha256",
         "source_receipt_sha256","semantic_claim","task_finish","model_used"}
CARD_KEYS = SCOPE | {"policy_sha256","cards","distinct_matching_log_contents",
                      "independent_test_executions","live_activation"}
MANUAL_KEYS = SCOPE | {"counts","independent_authorship","summary_fr_reviewed",
                        "profile_screen_reviewed","remote_freshness","authority_granted","mission_qualified"}


def need(truth):
    if not truth:
        raise Refusal("BRIEF_INPUT")


def hexof(value, length):
    return type(value) is str and len(value) == length and re.fullmatch("[0-9a-f]+",value)


def integer(value, low=0, high=2**31-1):
    return type(value) is int and low <= value <= high


def bound(raw, expected):
    need(type(raw) is bytes and 0 < len(raw) <= MAX and hexof(expected,64))
    data = strict_json(raw.decode("utf-8"))
    need(type(data) is dict and data.get("schema") in (MANUAL,CARDS))
    need(data.keys() == (CARD_KEYS if data["schema"] == CARDS else MANUAL_KEYS))
    need(data["report_sha256"] == expected ==
         digest(canonical({k:v for k,v in data.items() if k != "report_sha256"}).encode("utf-8")))
    need(all(hexof(v,64) for k,v in data.items() if k.endswith("_sha256")))
    need(hexof(data["commit"],40) and type(data["project"]) is str and data["project"]
         and data["mode"] in ("HISTORICAL_CAPTURE_ONLY","LOCAL_MAIN_ONLY")
         and data["semantic_claim"] == "UNKNOWN" and data["task_finish"] == "NOT_EXECUTED"
         and data["model_used"] is False)
    return data


def manual(d):
    need(d["status"] == "LITERAL_FIELDS_RECOMPUTED" and d["independent_authorship"] == "UNKNOWN"
         and d["remote_freshness"] == "NOT_ESTABLISHED_BY_THIS_COMMAND"
         and all(d[k] is False for k in ("summary_fr_reviewed","profile_screen_reviewed",
                                         "authority_granted","mission_qualified")))
    c = d["counts"]
    need(type(c) is dict and c.keys() == {"bytes","displayed_coordinates","distinct_contents",
                                          "paths","queries","references"}
         and all(integer(v) for v in c.values())
         and 1 <= c["distinct_contents"] <= c["paths"] and c["displayed_coordinates"] >= c["references"])
    return {"lecture": "Lecture manuelle hors service.",
            "documents_lus": c["paths"], "contenus_distincts": c["distinct_contents"],
            "reperes_recherches": c["queries"], "references_relevees": c["references"],
            "coordonnees_affichees": c["displayed_coordinates"],
            "source": "Reçu de lecture, rubrique des comptages.",
            "limite": "Ces comptages ne valident ni une conclusion métier, ni une exécution autonome."}


def cards(d):
    need(d["status"] == "EVIDENCE_ROUTED" and d["live_activation"] == "NOT_ESTABLISHED"
         and d["independent_test_executions"] == "UNKNOWN" and type(d["cards"]) is list
         and 1 <= len(d["cards"]) <= 12)
    questions, seen, logs, sources, links = [], set(), set(), {}, {}
    for i, card in enumerate(d["cards"], 1):
        need(type(card) is dict and card.keys() == {"id","kind","status","evidence"})
        key, kind, status, evidence = (card[k] for k in ("id","kind","status","evidence"))
        need(type(key) is str and key and key not in seen and kind in KINDS and status in STATUS)
        seen.add(key)
        need((kind == "LIVE_OPERATION") == (status == "NOT_ESTABLISHED_BY_OFFLINE_EVIDENCE"))
        ref = f"Q{i:02d}"
        item = {"question":ref,"sujet":KINDS[kind],"constat":STATUS[status],"source":None}
        if status != VERIFIED:
            need(evidence is None)
        else:
            need(type(evidence) is dict and evidence.keys() == {"path","query","line","blob","source_sha256"})
            path, query, line, blob, sha = (evidence[k] for k in ("path","query","line","blob","source_sha256"))
            need(type(path) is str and path and type(query) is str and query
                 and integer(line,1) and hexof(blob,40) and hexof(sha,64))
            alias = sources.setdefault(sha, f"P{len(sources)+1:02d}")
            if kind == "ARCHIVED_TEST":
                logs.add(sha)
            item["source"] = {"piece":alias,"ligne_LF":line}
            # Only the separate private lookup gets the actual path and immutable revision.
            links[ref] = {"chemin_prive":path,"ligne_LF":line,"revision":d["commit"],"blob":blob}
        questions.append(item)
    need(integer(d["distinct_matching_log_contents"]) and d["distinct_matching_log_contents"] == len(logs))
    out = {"questions":questions,"journaux_distincts_reperes":len(logs),
           "executions_independantes":"Inconnu : plusieurs citations peuvent désigner le même journal.",
           "activation":"Non établie par les pièces hors ligne."}
    return out, links


def project(raw, expected, private_ref=None):
    data = bound(raw,expected)
    if data["schema"] == MANUAL:
        need(private_ref is None)
        return manual(data)
    brief, links = cards(data)
    if private_ref is None:
        return brief
    need(type(private_ref) is str and private_ref in links)
    return links[private_ref]


def main(argv=None, *, source=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--expected-report-sha256",required=True,
                   help="expected canonical report hash from a separate trusted record")
    p.add_argument("--private-reference",help="Qnn: print locator to private operator only")
    args = p.parse_args(argv)
    try:
        raw = (sys.stdin.buffer if source is None else source).read(MAX+1)
        result = project(raw,args.expected_report_sha256,args.private_reference)
    except (Refusal, ValueError, UnicodeError, KeyError, TypeError, RecursionError, OSError):
        print("Restitution refusée : aucun résultat émis.", file=sys.stderr)
        return 2
    print(canonical(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
