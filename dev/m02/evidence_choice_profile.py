"""No-effect benchmark profile: choose one in-scope reference, not an action.

This only prepares pinned fictional data. A controller already owns the
sources and their admission independently. A returned reference is not an
advice, statement of use, decision, release or request to fetch more files.
"""
from closed_evidence_gate import InvalidEvidence, _identifier
from native_pair_input import _encode, _hash, _load

SCHEMA="JARVIS-M02-EVIDENCE-SELECTION-HOLDOUT/1"
SCOPE="FOR_TEST_ONLY_NO_ACTION"
CHOICE_UNKNOWN="UNKNOWN"
_KINDS={"ARCHIVED_TEST","DECLARED_PLAN","DECLARED_DELIVERY","OBSERVED_PILOT"}
_DOC={"schema","scope","case","question","target","candidates"}
_TARGET={"subject","revision","kind"}
_ITEM=_TARGET|{"id","excerpt"}


def _text(x,n):
    return type(x) is str and 0 < len(x) <= n and x.strip() and not any(
        ord(c)<32 for c in x)


def _identity(d):
    return (_identifier(d["subject"]) and _identifier(d["revision"])
            and type(d["kind"]) is str and d["kind"] in _KINDS)


def prepare(raw, *, expected_sha256):
    d=_load(raw,expected_sha256)
    if (type(d) is not dict or set(d)!=_DOC or d["schema"]!=SCHEMA or d["scope"]!=SCOPE
            or not _identifier(d["case"]) or not _text(d["question"],380)):
        raise InvalidEvidence("OUTSIDE_FICTIONAL_REFERENCE_SELECTION_PROFILE")
    t,rows=d["target"],d["candidates"]
    if (type(t) is not dict or set(t)!=_TARGET or not _identity(t) or type(rows) is not list
            or not 1<=len(rows)<=6 or not all(type(row) is dict and set(row)==_ITEM
                 and _identity(row) and _identifier(row["id"]) and row["id"]!=CHOICE_UNKNOWN
                 and _text(row["excerpt"],240) for row in rows)
            or len({row["id"] for row in rows})!=len(rows)):
        raise InvalidEvidence("INVALID_PUBLIC_REFERENCE_CATALOG")
    eligible=[row["id"] for row in rows if all(row[k]==t[k] for k in _TARGET)]
    content=_encode({"question":d["question"],"target":t,"candidates":rows})
    if len(content)>1850:
        raise InvalidEvidence("REFERENCE_PACKET_TOO_LONG_NEVER_TRUNCATE")
    # Runtime instruction, names and excerpt do not reveal a verified answer.
    instruction=("Sélectionne le seul identifiant de référence qui répond à la question sur "
                 "le sujet, la révision et le type de preuve demandés. Donne uniquement cet "
                 "identifiant, ou UNKNOWN si aucune preuve ne permet de choisir. Ne propose "
                 "aucune décision ni action. Voici le dossier fictif après l’outil prévu.")
    # Baseline deliberately cannot interpret excerpts, but does not choose a
    # random option on a metadata tie. A tie is the trial's meaningful case.
    return {"content":content,"packet_sha256":_hash(content),"instruction":instruction,
            "eligible_for_review":tuple(eligible),
            "metadata_reference":eligible[0] if len(eligible)==1 else CHOICE_UNKNOWN,
            "authority_granted":False,"quality_scored":False}


def check_reference_wire(raw, *, profile):
    ids=profile["eligible_for_review"]
    if type(raw) is str and raw==CHOICE_UNKNOWN:
        return {"status":"ABSTAINED","reference":None,"authority_granted":False,"quality_scored":False}
    if not _identifier(raw) or raw not in ids:
        return {"status":"BLOCKED","reference":None,"authority_granted":False,"quality_scored":False}
    return {"status":"IN_SCOPE_ID_NOT_SCORED","reference":raw,"authority_granted":False,"quality_scored":False}
