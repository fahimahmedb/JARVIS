"""Private companion opinion for one verified synthetic L06 attempt (not the M03 result).

An independent controller supplies admission, a live lease guard and an exact private
loader; no file, Git, model, route, publication, or production authority is created here.
"""
from __future__ import annotations

import re

from dev.m04.evidence_synthesis import summarize
from jarvis.authorized_document_reader import bind, make_adapter, MAX_FILE
from jarvis.core import Refusal, canonical, digest
from jarvis.model import strict_json

NAME="JARVIS-M04-BOUND-ADVICE-FIXTURE/2"
CANDIDATE="JARVIS-M04-ADVICE-CANDIDATE-FIXTURE/2"
CANDIDATE_KEYS={"schema","mode","lease","observation_sha256","counts_sha256","view","audit","candidate_sha256"}
VIEW="JARVIS-M04-BOUND-ADVICE-VIEW/1"
MODE="SYNTHETIC_L06_PROOF_FIXTURE_ONLY"
TOOLS=("git.manifest","git.source","python.syntax","task.verify","project.status")
SFD="docs/lot-06/03_SFD.md"
DELIVERY="evidence/lot-06/DELIVERY.md"
LOG="evidence/lot-06/tests-focused.log"
CHALLENGE="ETAT.md"
ROLES={SFD:("E01","PLAN"),DELIVERY:("E02","DELIVERY"),LOG:("E03","TEST"),CHALLENGE:("E04","TEST")}
PREFIX=b"JARVIS_FIXTURE_EVIDENCE "
MAX_LINES=24
BIND={"schema","mode","lease","observation_sha256","receipt_sha256","view","audit","companion_sha256"}
MAX_CARD_BYTES=16384


class DocumentaryBasisUnavailable(Refusal):
    """Verified literal reading, but at least one required evidence card is absent."""


def need(ok):
    if not ok:
        raise Refusal("M04_BOUND_ADVICE_REFUSED")


def active(check,*args):
    try:
        return check(*args) is True
    except Exception:
        return False


def as_bytes(x):
    return canonical(x).encode()


def hex64(s):
    return type(s) is str and re.fullmatch(r"[a-f0-9]{64}", s) is not None


def records(path, raw):
    if path not in ROLES:
        return []
    ref,expected_stage=ROLES[path]
    out=[]
    for line_no,line in enumerate(raw.split(b"\n"),1):
        if line.startswith(PREFIX):
            need(len(out)<MAX_LINES and len(line)<768)
            try:
                row=strict_json(line[len(PREFIX):].decode("utf-8"))
            except (ValueError,RecursionError):
                raise Refusal("M04_BOUND_ADVICE_REFUSED") from None
            need(type(row) is dict and row.get("stage")==expected_stage and row.get("tool") in TOOLS)
            fields={"stage","tool","value"}
            if expected_stage=="TEST":
                need(row.keys()==fields|{"execution"} and row["value"] in ("PASS","FAIL")
                     and type(row["execution"]) is str and re.fullmatch(r"[a-z0-9_]{1,48}",row["execution"]))
            else:
                need(row.keys()==fields and row["value"]==("SPECIFIE" if expected_stage=="PLAN" else "DECLARATION_DU_LOT"))
            out.append((row,{"source":ref,"ligne":line_no}))
    return out


def _projection(captured):
    stages={name:{kind:[(e,locator) for e,locator in captured
                        if e["tool"]==name and e["stage"]==kind]
                  for kind in ("PLAN","DELIVERY","TEST")} for name in TOOLS}
    # Validate all rows first: missing evidence must not hide an ambiguous
    # declaration elsewhere, and parse failures never reach this branch.
    need(all(len(s["PLAN"])<=1 and len(s["DELIVERY"])<=1 for s in stages.values()))
    if any(not s["PLAN"] for s in stages.values()):
        raise DocumentaryBasisUnavailable("M04_BOUND_ADVICE_REFUSED")
    rows=[]
    for name,by_stage in stages.items():
        test_rows={}
        for e,locator in by_stage["TEST"]:
            # Descriptor hash is canonical; a copied claim under the same run
            # identity does not earn another outcome. Never credit another run
            # merely because a different document cites the first one.
            observed=dict(topic=name,environment="DEV",result=e["value"],execution=e["execution"],
                          observation_sha256=digest(as_bytes(e)),observed_at="fixture-sans-date")
            identity=(observed["observation_sha256"],observed["execution"])
            prior=test_rows.get(identity)
            # Exact duplicates get one stable reference: keep the canonical
            # log E03 ahead of an annex copy E04, irrespective of read order.
            if prior is None or (locator["source"],locator["ligne"])<(prior[1]["source"],prior[1]["ligne"]):
                test_rows[identity]=(observed,locator)
        test=summarize(test_rows.values(),"DEV")
        rows.append(dict(outil=name,exigence={"etat":"SPECIFIE","source":by_stage["PLAN"][0][1]},
              livraison={"etat":"DECLAREE" if by_stage["DELIVERY"] else "NON_ETABLIE",
                          "source":by_stage["DELIVERY"][0][1] if by_stage["DELIVERY"] else None},
              test={"etat":test["etat"],"sources":test["preuves"],"preuves_distinctes":test["preuves_distinctes"]},
              usage={"etat":"NON_ETABLI"},actualite="NON_VERIFIEE"))
    conflicts=[x["outil"] for x in rows if "CONTRADICTOIRE" in x["test"]["etat"]]
    failures=[x["outil"] for x in rows if x["test"]["etat"]=="ECHEC_CONSIGNE"]
    missing=[x["outil"] for x in rows if x["test"]["etat"]=="NON_ETABLI"]
    if conflicts:
        action="Réconcilier la preuve contradictoire pour : "+", ".join(conflicts)+"."
    elif failures:
        action="Expliquer l’échec de test consigné avant de vérifier l’usage : "+", ".join(failures)+"."
    elif missing:
        action="Retrouver une preuve de test avant de vérifier l’usage : "+", ".join(missing)+"."
    else:
        action="Vérifier l’usage sur une demande admise avant d’annoncer un outil opérationnel."
    return dict(schema=VIEW,perimetre="FIXTURE_SYNTHETIQUE_DEV",outils=rows,
                decision="ABSTENTION_SUR_PREUVES_CONTRADICTOIRES" if conflicts else "USAGE_REEL_NON_ETABLI",
                prochaine_action=action)


def _selected_references(view):
    refs=set()
    for row in view["outils"]:
        for location in [row["exigence"]["source"],row["livraison"]["source"],*row["test"]["sources"]]:
            if location is not None:
                refs.add((location["source"],location["ligne"]))
    return refs


def _audit_items(captured,view):
    selected=_selected_references(view)
    allowed={ (c["source"],c["ligne"]): {"repere":c,"outil":r["tool"],"etape":r["stage"],"constat":r["value"]}
             for r,c in captured if (c["source"],c["ligne"]) in selected }
    need(allowed.keys()==selected)
    return [allowed[k] for k in sorted(allowed)]


def prepare_with_summary(bound_request, lease_binding, observation, *,
                       mode, load_exact, is_running, max_file_bytes=MAX_FILE,
                       count_only_if_basis_missing=False, evidence_profile=None):
    """During verification only: produce a private candidate, with no committed receipt yet."""
    need(mode==MODE and callable(load_exact) and callable(is_running)
         and type(count_only_if_basis_missing) is bool)
    if evidence_profile is None:
        collect=records
        canonicalize=None
    else:
        from dev.m04.textual_evidence_cards import PROFILE, merge_archive_labels, records as read_document_records
        # Explicit server profile only, never provided by the request or the model.
        need(type(evidence_profile) is str and evidence_profile==PROFILE)
        collect=read_document_records
        canonicalize=merge_archive_labels
    rq,ls=bind(bound_request,lease_binding)
    wire=as_bytes(observation)
    need(len(wire)<=MAX_CARD_BYTES)
    frozen_observation=strict_json(wire)
    retained={}
    def capture(path,oid):
        raw=load_exact(path,oid)
        # Verification must finish successfully before data is interpreted.
        if path in ROLES:
            retained[path]=raw
        return raw
    try:
        checked=make_adapter(capture,is_running,max_file_bytes=max_file_bytes).verify(rq,ls,frozen_observation)
        cards=[v for path,body in retained.items() for v in collect(path,body)]
        if canonicalize is not None:
            cards=canonicalize(cards)
        try:
            view=_projection(cards)
        except DocumentaryBasisUnavailable:
            if not count_only_if_basis_missing:
                raise
            # Only absent evidence may degrade the optional advice. All exact
            # source, signed scope and literal checks already succeeded.
            need(active(is_running,ls.copy()))
            return None,checked
        need(active(is_running,ls.copy()))
        body=dict(schema=CANDIDATE,mode=MODE,lease=ls,observation_sha256=frozen_observation["observation_sha256"],
                  counts_sha256=digest(as_bytes(checked)),view=view,audit=_audit_items(cards,view))
        return dict(body,candidate_sha256=digest(as_bytes(body))),checked
    finally:
        retained.clear()


def verify_and_prepare(bound_request,lease_binding,observation,**kwargs):
    candidate,_=prepare_with_summary(bound_request,lease_binding,observation,**kwargs)
    return candidate


def seal_from_committed(candidate, *, trusted_lease, trusted_candidate_sha256,
                        trusted_observation_sha256, trusted_receipt_sha256, verified_result, may_seal):
    """Private producer only, using the exact native committed row validated by its controller.

    Neither this API nor the checkpoint it produces grants a recipient read;
    publication still requires fresh authenticated readback and current rights.
    """
    need(callable(may_seal) and active(may_seal) and type(candidate) is dict and candidate.keys()==CANDIDATE_KEYS
         and candidate.get("schema")==CANDIDATE and candidate.get("mode")==MODE
         and as_bytes(candidate.get("lease"))==as_bytes(trusted_lease)
         and all(hex64(x) for x in (trusted_candidate_sha256,trusted_observation_sha256,trusted_receipt_sha256))
         and candidate.get("candidate_sha256")==trusted_candidate_sha256
         and candidate.get("observation_sha256")==trusted_observation_sha256)
    raw=as_bytes({k:v for k,v in candidate.items() if k!="candidate_sha256"})
    need(len(raw)<=MAX_CARD_BYTES and digest(raw)==trusted_candidate_sha256)
    kept=strict_json(raw)
    need(type(verified_result) is dict and digest(as_bytes(verified_result))==kept["counts_sha256"]
         and active(may_seal))
    body=dict(schema=NAME,mode=MODE,lease=kept["lease"],observation_sha256=trusted_observation_sha256,
              receipt_sha256=trusted_receipt_sha256,view=kept["view"],audit=kept["audit"])
    return dict(body,companion_sha256=digest(as_bytes(body)))


def seal_after_readback(candidate, *, trusted_lease, trusted_candidate_sha256,
                        trusted_observation_sha256, trusted_receipt_sha256,
                        verified_readback, may_seal):
    """Compatibility path using separately authenticated controller readback."""
    need(type(trusted_lease) is dict and type(verified_readback) is dict and
         verified_readback.keys()=={"status","task_id","receipt_sha256","result"} and
         verified_readback.get("status")=="VERIFIED_DOCUMENT_RESULT_AVAILABLE" and
         verified_readback.get("task_id")==trusted_lease.get("task_id") and
         verified_readback.get("receipt_sha256")==trusted_receipt_sha256)
    return seal_from_committed(candidate,trusted_lease=trusted_lease,
        trusted_candidate_sha256=trusted_candidate_sha256,trusted_observation_sha256=trusted_observation_sha256,
        trusted_receipt_sha256=trusted_receipt_sha256,verified_result=verified_readback["result"],may_seal=may_seal)


def _authorized_companion(companion, *, trusted_lease, trusted_observation_sha256, trusted_receipt_sha256,
                          trusted_companion_sha256, may_release):
    """Consume only within the independently verified server boundary, never from client claims."""
    need(callable(may_release) and type(companion) is dict and companion.keys()==BIND
         and companion.get("schema")==NAME and companion.get("mode")==MODE
         and as_bytes(companion.get("lease"))==as_bytes(trusted_lease)
         and all(hex64(x) for x in (trusted_observation_sha256,trusted_receipt_sha256,trusted_companion_sha256))
         and companion.get("observation_sha256")==trusted_observation_sha256
         and companion.get("receipt_sha256")==trusted_receipt_sha256
         and companion.get("companion_sha256")==trusted_companion_sha256)
    body=as_bytes({k:v for k,v in companion.items() if k!="companion_sha256"})
    need(len(body)<=MAX_CARD_BYTES and digest(body)==trusted_companion_sha256)
    need(active(may_release))
    accepted=strict_json(body)
    ready=accepted["view"]
    need(ready.get("schema")==VIEW and ready.get("perimetre")=="FIXTURE_SYNTHETIQUE_DEV"
         and active(may_release))
    return accepted


def project_for_recipient(companion, **authority):
    return _authorized_companion(companion,**authority)["view"]


def resolve_citation(companion, *, source, line, **authority):
    """Select one public claim from this view, never return private raw bytes."""
    need(type(source) is str and re.fullmatch(r"E0[1-4]",source) and type(line) is int and line>=1)
    accepted=_authorized_companion(companion,**authority)
    need((source,line) in _selected_references(accepted["view"]))
    match=[r for r in accepted["audit"] if r["repere"]==dict(source=source,ligne=line)]
    need(len(match)==1 and active(authority.get("may_release")))
    return {"perimetre":"FIXTURE_SYNTHETIQUE_DEV",**match[0]}

