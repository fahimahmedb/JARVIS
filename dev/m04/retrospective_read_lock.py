"""M04 design frozen first: a current pinned index about a past date."""
from dev.m04.decision_read_scope_lock import AFTER, ENVIRONMENT, REVISION, TOPIC, observation, raw
from jarvis.core import digest


AT = "2026-12-17T14:00:00Z"
INDEX = "2026-12-17T18:00:00Z"
IN = "2026-12-17T13:59:59Z"
LATER = "2026-12-17T14:00:01Z"
EDGE = AT
UNKNOWN = "COMPLETER_PREUVE_CIBLE"
SUSPEND = "SUSPENDRE_REPRISE_DOCUMENTER_ECHEC"
POSITIVE = "CRITERE_DATE_ATTESTE_SANS_AUTORISER_DEPLOIEMENT"
MULTIPLE = "PLUS_DE_BUDGET_POUR_RECONCILIER"


def event(ref, at, result, *, revision=REVISION, env=ENVIRONMENT):
    return observation(ref, revision, at, result, environment=env)


CASES = {
    "later_failure_not_evidence_at_cutoff": ((event("E01", IN, "PASS"), event("E02", LATER, "FAIL")), POSITIVE, ["E01"]),
    "later_success_does_not_remove_old_failure": ((event("E01", IN, "FAIL"), event("E02", LATER, "PASS")), SUSPEND, ["E01"]),
    "only_later_results": ((event("E02", LATER, "PASS"),), UNKNOWN, []),
    "before_cutoff_conflict_remains_withheld": ((event("E01", IN, "FAIL"), event("E02", EDGE, "PASS"),
                                              event("E03", LATER, "PASS")), MULTIPLE, []),
    "different_revision_still_ignored": ((event("E01", IN, "PASS", revision="release_03"),
                                          event("E02", EDGE, "FAIL")), SUSPEND, ["E02"]),
    "exact_cutoff_eligible": ((event("E01", EDGE, "PASS"),), POSITIVE, ["E01"]),
}


def inputs(rows):
    pieces={x["ref"]:raw(x) for x in rows}
    offers=[{k:v for k,v in x.items() if k!="result"}|{"sha256":digest(pieces[x["ref"]])} for x in rows]
    request=dict(subject=TOPIC,revision=REVISION,environment=ENVIRONMENT,after=AFTER,decide_at=AT,
                 index_observed_at=INDEX,budget=1,offers=offers)
    return request,pieces
