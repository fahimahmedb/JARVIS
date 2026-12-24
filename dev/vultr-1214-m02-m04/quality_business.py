"""JARVIS M04 domain DEV helpers. Synthetic data only, no advice/orders or authority.
Pure exact arithmetic and rules: these are independent deterministic oracles, not a second runtime.
"""
from __future__ import annotations
from datetime import date
from fractions import Fraction
import hashlib
from quality_contracts import QualityRefusal,_need,canonical_json
from quality_optimization import _hexd,_name,_natural,sha_obj

DOMAIN_REV="JARVIS-M04-DOMAIN-CONTRACTS/1"
LIMIT=10**14
SYNTHETIC="CALLER_VERIFIED_SYNTHETIC"

def _cents(x):return type(x) is int and 0<=x<=LIMIT
def _signed(x):return type(x) is int and abs(x)<=LIMIT
def _qty(x):return type(x) is int and 0<=x<=10**7
def _day(s):
    _need(type(s) is str,"MISSING_DATE")
    try:v=date.fromisoformat(s)
    except ValueError as exc:raise QualityRefusal("INVALID_DATE") from exc
    _need(v.isoformat()==s,"INVALID_DATE")
    return v
def _source(s,*,project,commit,expected_state):
    _need(type(s) is dict and set(s)=={"source_id","project","commit","data_sha256","state","authentication"},"SOURCE_SHAPE")
    _need(_name(s["source_id"]) and s["project"]==project and s["commit"]==commit and _hexd(commit,40) and _hexd(s["data_sha256"],64),"SOURCE_SCOPE")
    _need(s["authentication"]==SYNTHETIC and s["state"]==expected_state,"SOURCE_NOT_ADMITTED")
    return s["source_id"]
def _source_data(s,data,**kwargs):
    id=_source(s,**kwargs)
    _need(s["data_sha256"]==sha_obj(data),"SOURCE_DATA_MISMATCH")
    return id
def _scope(project,commit):
    _need(_name(project) and project.startswith("fixture-") and _hexd(commit,40),"SYNTHETIC_ONLY")
def _out(payload,sources):
    return {"schema":DOMAIN_REV,"scope":"SYNTHETIC_EXACT_CALCULATION_ONLY","payload":payload,
            "source_ids":list(sources),"execution_authorized":False,"model_calls":0,"production_GO":False}

def nav_exact(*,project,commit,source,ledger):
    """Integer-cent ledger. No market data or order operation. Price vs position value explicit."""
    _scope(project,commit)
    id=_source_data(source,ledger,project=project,commit=commit,expected_state="APPROVED")
    _need(type(ledger) is dict and set(ledger)=={"initial_cash_cents","trades","mark_price_cents"},"LEDGER_SHAPE")
    cash=ledger["initial_cash_cents"];initial=cash;mark=ledger["mark_price_cents"];units=0
    _need(_cents(cash) and cash>0 and _cents(mark) and type(ledger["trades"]) is list and len(ledger["trades"])<=1000,"LEDGER_LIMIT")
    for t in ledger["trades"]:
        _need(type(t) is dict and set(t)=={"side","qty","unit_price_cents","fee_cents"} and t["side"] in ("BUY","SELL"),"TRADE_SHAPE")
        q,p,f=t["qty"],t["unit_price_cents"],t["fee_cents"]
        _need(_qty(q) and q>0 and _cents(p) and _cents(f) and q*p<=LIMIT,"TRADE_LIMIT")
        if t["side"]=="BUY":cash-=q*p+f;units+=q
        else:cash+=q*p-f;units-=q
        _need(_cents(cash) and _qty(units),"INSUFFICIENT_CASH_OR_UNITS")
    value=units*mark;nav=cash+value;pnl=nav-initial;_need(_cents(value) and _cents(nav) and _signed(pnl),"NAV_LIMIT")
    # exact percentage ratio numerator/denominator, not undefined rounded float or unit confusion.
    ratio=Fraction(100*pnl,initial)
    return _out({"cash_cents":cash,"units":units,"mark_price_cents":mark,"position_value_cents":value,"nav_cents":nav,
                 "pnl_cents":pnl,"return_pct_exact":{"numerator":ratio.numerator,"denominator":ratio.denominator}},[id])

def reconcile_exact(*,project,commit,expected_source,actual_source,expected,actual,threshold_cents):
    """Signed actual vs approved expected only, no draft substitution. Missing/conflict explicit."""
    _scope(project,commit)
    d1=_source_data(expected_source,expected,project=project,commit=commit,expected_state="APPROVED")
    d2=_source_data(actual_source,actual,project=project,commit=commit,expected_state="SIGNED")
    _need(d1!=d2 and _cents(threshold_cents),"RECONCILE_SCOPE")
    def groups(seq):
        _need(type(seq) is list and len(seq)<=1000,"RECONCILE_LIMIT")
        g={}
        for row in seq:
            _need(type(row) is dict and set(row)=={"id","amount_cents"} and _name(row["id"]) and _cents(row["amount_cents"]),"RECONCILE_ROW")
            g.setdefault(row["id"],[]).append(row["amount_cents"])
        return g
    x,y=groups(expected),groups(actual)
    _need(bool(x) and all(len(v)==1 for v in x.values()),"EXPECTED_DUPLICATE_OR_EMPTY")
    missing=sorted(x.keys()-y.keys());unexpected=sorted(y.keys()-x.keys())
    conflict=sorted(k for k in x.keys()&y.keys() if len(y[k])!=1)
    known=sorted(k for k in x.keys()&y.keys() if len(y[k])==1)
    et=sum(x[k][0] for k in known);at=sum(y[k][0] for k in known)
    _need(_cents(et) and _cents(at),"RECONCILE_TOTAL_LIMIT")
    delta={k:(y[k][0]-x[k][0] if k in known else None) for k in sorted(x)}
    incidents=[{"id":k,"delta_cents":delta[k]} for k in known if abs(delta[k])>threshold_cents]
    nonincident=[{"id":k,"delta_cents":delta[k]} for k in known if 0<abs(delta[k])<=threshold_cents]
    return _out({"missing":missing,"conflicted":conflict,"unexpected":unexpected,"delta_cents":delta,
                "incidents":incidents,"nonincident":nonincident,
                "totals":{"expected_known_cents":et,"actual_known_cents":at,"delta_known_cents":at-et},
                "conclusion":"INCOMPLET" if missing or conflict or unexpected else "COMPLET"},[d1,d2])

def apply_ba_rule(*,project,commit,source,rule,cases,as_of):
    """Prospective explicit date, cents and idempotent no-effect proposal. No mutation of records."""
    _scope(project,commit);id=_source_data(source,rule,project=project,commit=commit,expected_state="APPROVED")
    _need(type(rule) is dict and set(rule)=={"effective_from","threshold_cents","negative_allowed","repeat_policy"} and _cents(rule["threshold_cents"]) and rule["negative_allowed"] is False and rule["repeat_policy"]=="EXACT_RECEIPT_OR_CONFLICT","RULE_SHAPE")
    eff=_day(rule["effective_from"])
    if as_of is None:return _out({"status":"ABSTAIN","reason":"EFFECTIVE_DATE_UNKNOWN","decisions":[]},[id])
    if _day(as_of)<eff:return _out({"status":"ABSTAIN","reason":"RULE_NOT_YET_EFFECTIVE","decisions":[]},[id])
    _need(type(cases) is list and 0<len(cases)<=1000,"CASE_LIMIT")
    seen={};out=[]
    for r in cases:
        _need(type(r) is dict and set(r)=={"case_id","event_id","amount_cents","prior_committed"} and _name(r["case_id"]) and _name(r["event_id"]) and _signed(r["amount_cents"]) and type(r["prior_committed"]) is bool,"CASE_SHAPE")
        case,event,v=r["case_id"],r["event_id"],r["amount_cents"]
        _need(case not in {x["case_id"] for x in out},"CASE_DUPLICATE")
        if event in seen:
            decision="RECU" if seen[event]==v else "CONFLIT"
            _need(r["prior_committed"] is False,"DUPLICATE_COMMIT_CLAIM")
        elif v<0:
            decision="REJET";_need(r["prior_committed"] is False,"NEGATIVE_COMMIT")
        else:
            decision="REVUE" if v>=rule["threshold_cents"] else "AUTO"
            # Caller declares synthetic prior commit, not this function. Do not infer completion.
            if r["prior_committed"]:seen[event]=v
        out.append({"case_id":case,"decision":decision})
    return _out({"status":"RULE_APPLIED_DECLARED_DATA","decisions":out,"unknowns":[]},[id])

def adjudication_record(*,case_id,raw_receipt_sha256,strict_status,semantic_status,reason,
                        reviewer_ref,evidence_refs,critical=False):
    """Add a distinct semantic review. Never override raw verdict or move a development case to final."""
    _need(_name(case_id) and _hexd(raw_receipt_sha256,64) and strict_status in ("PASS_STRUCTURE","FAIL_STRUCTURE","FAIL_ORACLE","UNKNOWN")
          and semantic_status in ("PASS","PARTIAL","FAIL","UNKNOWN") and type(critical) is bool,"ADJUDICATION_SHAPE")
    _need(type(reason) is str and 0<len(reason)<=4096 and _name(reviewer_ref)
          and type(evidence_refs) is list and 0<len(evidence_refs)<=32 and all(_hexd(x,64) for x in evidence_refs),"ADJUDICATION_EVIDENCE")
    return {"schema":DOMAIN_REV,"case_id":case_id,"raw_receipt_sha256":raw_receipt_sha256,
            "strict_status_preserved":strict_status,"semantic_status":semantic_status,
            "reviewer_ref_declared":reviewer_ref,"independence_attested":False,
            "reason":reason,"evidence_refs":list(evidence_refs),"critical":critical,
            "machine_usable":strict_status=="PASS_STRUCTURE" and semantic_status=="PASS" and not critical,
            "production_GO":False,"execution_authorized":False}
