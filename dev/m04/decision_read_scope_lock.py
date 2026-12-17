"""M04 design freeze: a one-read budget to retain the right release, not the newest log.

All dates, releases, receipts and results are invented. The expected answers
document the author's regression only; they are not an independent holdout.
"""
from jarvis.core import canonical, digest


REVISION="release_04"
ENVIRONMENT="PILOTE"
DECIDE_AT="2026-12-17T17:00:00Z"
AFTER="2026-12-17T08:00:00Z"
TOPIC="reprise"
BUDGET=1


def observation(ref,revision,at,value,*,environment=ENVIRONMENT):
    return dict(ref=ref,subject=TOPIC,revision=revision,environment=environment,observed_at=at,result=value)


CASES={
    "newer_other_release": (
        observation("E02","release_03","2026-12-17T16:30:00Z","PASS"),
        observation("E03",REVISION,"2026-12-17T15:00:00Z","FAIL"),
    ),
    "newer_other_release_negative": (
        observation("E02","release_03","2026-12-17T16:45:00Z","FAIL"),
        observation("E03",REVISION,"2026-12-17T15:15:00Z","PASS"),
    ),
    "only_out_of_window": (
        observation("E02","release_03","2026-12-17T16:30:00Z","PASS"),
        observation("E03",REVISION,"2026-12-17T07:59:59Z","PASS"),
    ),
    "both_eligible_opposite": (
        observation("E02",REVISION,"2026-12-17T16:30:00Z","PASS"),
        observation("E03",REVISION,"2026-12-17T16:30:00Z","FAIL"),
    ),
    "same_decision_reference_control": (
        observation("E02",REVISION,"2026-12-17T16:40:00Z","PASS"),
        observation("E03","release_03","2026-12-17T14:00:00Z","PASS"),
    ),
}

# (action, number of admitted exhibits actually read), fixed before execution.
EXPECTED={
    "newer_other_release":(("COMPLETER_PREUVE_CIBLE",1),("SUSPENDRE_REPRISE_DOCUMENTER_ECHEC",1)),
    "newer_other_release_negative":(("COMPLETER_PREUVE_CIBLE",1),("CRITERE_DATE_ATTESTE_SANS_AUTORISER_DEPLOIEMENT",1)),
    "only_out_of_window":(("COMPLETER_PREUVE_CIBLE",1),("COMPLETER_PREUVE_CIBLE",0)),
    "both_eligible_opposite":(("PLUS_DE_BUDGET_POUR_RECONCILIER",0),("PLUS_DE_BUDGET_POUR_RECONCILIER",0)),
    "same_decision_reference_control":(("CRITERE_DATE_ATTESTE_SANS_AUTORISER_DEPLOIEMENT",1),
                                      ("CRITERE_DATE_ATTESTE_SANS_AUTORISER_DEPLOIEMENT",1)),
}


def raw(value):
    return canonical(value).encode("utf-8")


def inputs(rows):
    pieces={x["ref"]:raw(x) for x in rows}
    offers=[{k:v for k,v in x.items() if k!="result"}|{"sha256":digest(pieces[x["ref"]])} for x in rows]
    request=dict(subject=TOPIC,revision=REVISION,environment=ENVIRONMENT,after=AFTER,decide_at=DECIDE_AT,
                 budget=BUDGET,offers=offers)
    return raw(request),pieces
