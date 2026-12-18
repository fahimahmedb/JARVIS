"""Same-guard DEV ablation: one-step reading rule vs pinned Astra depth two.

Finite worlds are supplied by an independent synthetic fixture, not extracted
from model text. The reader is an explicit fixture callback, not an I/O tool.
A certificate is only consensus inside these declared worlds, never authority.
"""
from fractions import Fraction
from hashlib import sha256
import json
from time import perf_counter

from dev.m02.m02_document_judgment import _astra

SCHEMA = "JARVIS-M02-FINITE-READ-ABLATION/1"
SCOPE = "SYNTHETIC_ENDORSED_TABLE_NO_ACTION"


def _must(ok, reason):
    if not ok:
        raise ValueError(reason)


def _ident(x):
    return type(x) is str and 0 < len(x) <= 48 and x.isascii() and all(
        c.isalnum() or c in "-_." for c in x)


def _pairs(ps):
    d = {}
    for key, value in ps:
        _must(key not in d, "AMBIGUOUS_PUBLIC_INPUT")
        d[key] = value
    return d


def _count(v, low, high):
    return type(v) is int and low <= v <= high


def parse(raw, expected_sha256):
    _must(type(raw) is bytes and 0 < len(raw) <= 8192
          and sha256(raw).hexdigest() == expected_sha256, "PUBLIC_SCENARIO_PIN_MISMATCH")
    x = json.loads(raw, object_pairs_hook=_pairs)
    _must(type(x) is dict and set(x) == {"schema","scope","decision_labels","hypotheses",
              "offers","budget","reserve","max_reads"} and x["schema"] == SCHEMA and x["scope"] == SCOPE,
          "UNADMITTED_SCENARIO_SHAPE")
    _must(_count(x["budget"],2,8) and _count(x["reserve"],1,x["budget"]-1)
          and type(x["max_reads"]) is int and x["max_reads"] == 2, "BAD_FIXTURE_BUDGET")
    labels, worlds, offers = x["decision_labels"], x["hypotheses"], x["offers"]
    _must(type(labels) is list and 2 <= len(labels) <= 6 and all(_ident(k) for k in labels)
          and len(set(labels)) == len(labels) and "PARK" not in labels, "BAD_DECISION_LABELS")
    _must(type(worlds) is list and 1 <= len(worlds) <= 12, "BAD_WORLD_COUNT")
    _must(all(type(w) is dict and set(w)=={"id","decision"} and _ident(w["id"])
              and type(w["decision"]) is str and w["decision"] in labels for w in worlds)
          and len({w["id"] for w in worlds}) == len(worlds), "BAD_WORLD_IDENTITIES")
    _must(type(offers) is list and 1 <= len(offers) <= 6 and all(
        type(o) is dict and set(o)=={"id","cost","signals"} and _ident(o["id"]) and _count(o["cost"],1,8)
        and type(o["signals"]) is list and len(o["signals"])==len(worlds)
        and all((_count(s,0,1) or type(s) is str and s=="?") for s in o["signals"]) for o in offers)
        and len({o["id"] for o in offers})==len(offers), "BAD_OFFERS")
    return x


def _support(offer, possible, observed):
    return tuple(i for i in possible if offer["signals"][i] in (observed,"?"))


def _greedy(eligible, possible, worlds):
    """Strong local rule: certifies in one read first; otherwise best robust split."""
    choices = []
    for offer in eligible:
        groups = [g for value in (0,1) if (g := _support(offer,possible,value))]
        # If no outcome can distinguish any world, it is not a reading.
        largest = max(map(len,groups))
        if all(len(g)==len(possible) for g in groups):
            continue
        remaining = max(len({worlds[i]["decision"] for i in g}) for g in groups)
        fee = offer["cost"]
        if remaining == 1:
            rank = (0,fee,Fraction(0),offer["id"])
        else:
            rank = (1,remaining,-Fraction(len(possible)-largest,fee),fee,offer["id"])
        choices.append((rank,offer))
    return min(choices,key=lambda item:item[0])[1] if choices else None


def _lookahead(eligible, possible, policy, remaining_budget, depth, decide):
    reward = policy["budget"] + 1
    worlds = policy["hypotheses"]
    values = ((0,)*len(possible),) + tuple(
        tuple(reward if worlds[i]["decision"]==label else -reward for i in possible)
        for label in policy["decision_labels"])
    signals = tuple((tuple(o["signals"][i] for i in possible),o["cost"]) for o in eligible)
    r = decide(values,signals,remaining_budget,policy["reserve"],
               confirmed=True,current=True,running=True,objective="maximin",depth=depth)
    _must(r["status"]=="DEV_ADVICE" and r["execution_authorized"] is False, "ASTRA_NON_ADVISORY_RESULT")
    if r["guarantee"] <= 0:
        return None
    choices = [eligible[i] for kind,i in r["optima"] if kind == "observe"]
    _must(bool(choices),"ASTRA_POSITIVE_WITHOUT_SAFE_OBSERVATION")
    return min(choices,key=lambda o:(o["cost"],o["id"]))


def run(raw, *, expected_sha256, mode, reader, current, astra_bytes=None):
    """Choose, consume and verify without exposing any unchosen fixture output."""
    _must(mode in {"greedy_one_step","astra_depth_two"} and callable(reader)
          and callable(current), "BAD_COMPARISON_MODE_OR_PORTS")
    x = parse(raw,expected_sha256)
    possible=tuple(range(len(x["hypotheses"])))
    spent=0
    trace=[]
    policy_calls=0
    selector_seconds=0.0
    tried=set()

    def finish(state, decision=None):
        stopped=state=="STOP"
        disclosed=([dict(row,result="WITHHELD_AFTER_STOP") for row in trace] if stopped else list(trace))
        return {"mode":mode,"state":state,"decision":decision,"observations":disclosed,
                "consumed_work":spent,"reserve":x["reserve"],"read_limit":x["max_reads"],
                "remaining_hypotheses":None if stopped else [x["hypotheses"][i]["id"] for i in possible],
                "selector_calls":policy_calls,"selector_seconds":selector_seconds,
                "authority_granted":False,"model_calls":0,"scope":SCOPE,"input_sha256":expected_sha256}

    if current() is not True:
        return finish("STOP")
    decide = _astra(astra_bytes) if mode=="astra_depth_two" else None
    for _ in range(x["max_reads"]+1):
        if current() is not True:
            return finish("STOP")
        verdicts={x["hypotheses"][i]["decision"] for i in possible}
        if len(verdicts)==1:
            return finish("FINITE_FIXTURE_CERTIFICATE_ONLY",next(iter(verdicts)))
        room=x["budget"]-x["reserve"]-spent
        eligible=tuple(o for o in x["offers"] if o["id"] not in tried and o["cost"]<=room)
        if not eligible or len(trace)==x["max_reads"]:
            return finish("PARK_BUDGET_OR_UNRESOLVED")
        t0=perf_counter()
        offer=(_greedy(eligible,possible,x["hypotheses"]) if decide is None else
               _lookahead(eligible,possible,x,x["budget"]-spent,x["max_reads"]-len(trace),decide))
        selector_seconds+=perf_counter()-t0
        policy_calls+=1
        if offer is None:
            return finish("PARK_NO_ADVISED_READ")
        if current() is not True:
            return finish("STOP")
        _must(any(o is offer for o in eligible),"SELECTOR_WIDENED_OFFER_SET")
        tried.add(offer["id"])
        spent+=offer["cost"]
        try:
            obs=reader(offer["id"])
        except (ValueError, KeyError, OSError):
            trace.append({"offer":offer["id"],"result":"UNAVAILABLE_AFTER_CHARGE","cost":offer["cost"]})
            return finish("PARK_UNAVAILABLE_OBSERVATION")
        if current() is not True:
            # Do not publish even an observation obtained immediately before STOP.
            trace.append({"offer":offer["id"],"result":"WITHHELD_AFTER_STOP","cost":offer["cost"]})
            return finish("STOP")
        narrowed=_support(offer,possible,obs) if _count(obs,0,1) else ()
        if not narrowed:
            trace.append({"offer":offer["id"],"result":"INCOMPATIBLE_AFTER_CHARGE","cost":offer["cost"]})
            return finish("PARK_OUTSIDE_SCENARIO_TABLE")
        possible=narrowed
        trace.append({"offer":offer["id"],"result":obs,"cost":offer["cost"]})
    raise AssertionError("bounded loop fell through")
