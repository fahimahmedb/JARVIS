"""M04: give M02 authorized facts, not an earlier model answer or an action."""
from __future__ import annotations

import re

from dev.m04.bound_tool_advice import TOOLS,VIEW,active
from jarvis.authorized_advice_readback import AdviceReadback,BOUND,COUNT_ONLY
from jarvis.core import Refusal,canonical
from jarvis.model import strict_json


SCHEMA="JARVIS-M04-AUTHORIZED-DECISION-FACTS/1"
SCOPE="FIXTURE_SYNTHETIQUE_DEV"
MISSING="NON_ETABLI"
TEST_OUTCOMES={
    "POSITIF_CONSIGNE":{"PASS"},
    "ECHEC_CONSIGNE":{"FAIL"},
    "RESULTATS_CONTRADICTOIRES":{"PASS","FAIL"},
}
IDENTITY="IDENTITE_CONTRADICTOIRE"
NATIVE_KEYS={"task_id","receipt_sha256","status","result"}
MAX_REFS=24


def need(condition):
    if not condition:
        raise Refusal("M04_AUTHORIZED_FACTS_UNAVAILABLE")


def for_decision(admitted, native_recheck, *, requested_tools, may_release):
    """Run inside the current native readback fence; never use JSON from the browser."""
    return _project(admitted,native_recheck,requested_tools=requested_tools,may_release=may_release,
                    tests_only=False)


def archived_tests_for_tool(admitted, native_recheck, *, tool, may_release):
    """An archive-only private consumer requests just the test facts.

    Do not use this as a full documentary view. Omitted plan/delivery
    references aren't resolved or represented as evidence by this result.
    """
    packet=_project(admitted,native_recheck,requested_tools=(tool,),may_release=may_release,
                    tests_only=True)
    return None if packet is None else packet["tools"][0]["archived_tests"]


def _project(admitted, native_recheck, *, requested_tools, may_release, tests_only):
    need(type(admitted) is AdviceReadback and type(native_recheck) is dict and native_recheck.keys()==NATIVE_KEYS
         and native_recheck.get("status")=="VERIFIED_DOCUMENT_RESULT_AVAILABLE"
         and canonical(admitted.readback)==canonical(native_recheck) and active(may_release))
    need(type(requested_tools) is tuple and 1<=len(requested_tools)<=len(TOOLS)
         and all(type(tool) is str and tool in TOOLS for tool in requested_tools)
         and len(set(requested_tools))==len(requested_tools))
    if admitted.status==COUNT_ONLY:
        need(admitted.advice is None and admitted.resolve is None and admitted.version is None
             and active(may_release))
        return None
    need(admitted.status==BOUND and type(admitted.advice) is dict and callable(admitted.resolve))
    snapshot=canonical(admitted.advice)
    need(0<len(snapshot.encode())<=16384)
    a=strict_json(snapshot)
    need(a.keys()=={"schema","perimetre","outils","decision","prochaine_action"} and
         a["schema"]==VIEW and a["perimetre"]==SCOPE and type(a["outils"]) is list and len(a["outils"])==len(TOOLS))
    table={}
    for row in a["outils"]:
        need(type(row) is dict and row.keys()=={"outil","exigence","livraison","test","usage","actualite"}
             and type(row["outil"]) is str and row["outil"] in TOOLS and row["outil"] not in table)
        table[row["outil"]]=row
    used=set()

    def reserve(points_to):
        need(type(points_to) is dict and points_to.keys()=={"source","ligne"}
             and type(points_to["source"]) is str and re.fullmatch(r"E0[1-4]",points_to["source"])
             and type(points_to["ligne"]) is int and 1<=points_to["ligne"]<=99999)
        coord=(points_to["source"],points_to["ligne"])
        need(coord not in used and len(used)<MAX_REFS)
        used.add(coord)
        return coord

    def lookup(tool,stage,points_to,coord,expected):
        found=admitted.resolve(*coord)
        need(type(found) is dict and found.keys()=={"perimetre","repere","outil","etape","constat"}
             and found["perimetre"]==SCOPE and found["repere"]==points_to and found["outil"]==tool
             and found["etape"]==stage and type(found["constat"]) is str and found["constat"] in expected)
        return dict(ref=dict(points_to),stage=stage,constat=found["constat"])

    def claim(tool,stage,points_to,expected):
        return lookup(tool,stage,points_to,reserve(points_to),expected)

    facts=[]
    for tool in requested_tools:
        row=table[tool]
        # This fixture never establishes active operation.
        need(row["usage"]=={"etat":"NON_ETABLI"} and row["actualite"]=="NON_VERIFIEE")
        requirement,delivery,test=(row[k] for k in ("exigence","livraison","test"))
        need(type(requirement) is dict and requirement.keys()=={"etat","source"}
             and requirement["etat"]=="SPECIFIE" and type(delivery) is dict
             and delivery.keys()=={"etat","source"} and type(test) is dict
             and test.keys()=={"etat","sources","preuves_distinctes"} and type(test["etat"]) is str
             and type(test["sources"]) is list)
        plan_coord=reserve(requirement["source"])
        proof=None
        if not tests_only:
            proof=lookup(tool,"PLAN",requirement["source"],plan_coord,{"SPECIFIE"})
        shipment=None
        if delivery["etat"]=="DECLAREE":
            delivery_coord=reserve(delivery["source"])
            if not tests_only:
                shipment=lookup(tool,"DELIVERY",delivery["source"],delivery_coord,{"DECLARATION_DU_LOT"})
        else:
            need(delivery["etat"]=="NON_ETABLIE" and delivery["source"] is None)
        status,n,refs=(test[k] for k in ("etat","preuves_distinctes","sources"))
        if status==MISSING:
            need(type(n) is int and n==0 and not refs)
            if tests_only:
                # With no TEST anchor, still exercise the live resolver
                # once rather than deriving freshness from a saved packet.
                lookup(tool,"PLAN",requirement["source"],plan_coord,{"SPECIFIE"})
            checked=[]
        elif status==IDENTITY:
            need(n is None and 2<=len(refs)<=MAX_REFS)
            # Disagreement in identity is not counted as distinct executions.
            checked=[claim(tool,"TEST",ref,{"PASS","FAIL"}) for ref in refs]
        else:
            allowed=TEST_OUTCOMES.get(status)
            need(allowed is not None and type(n) is int and n==len(refs) and len(allowed)<=n<=MAX_REFS)
            checked=[claim(tool,"TEST",ref,allowed) for ref in refs]
            need({x["constat"] for x in checked}==allowed)
        facts.append(dict(tool=tool,requirement=proof,delivery_statement=shipment,
                          archived_tests=dict(state=status,references=checked),
                          observed_use="NON_ETABLI",current_service="NON_VERIFIE"))
    need(active(may_release))
    return dict(schema=SCHEMA,scope=SCOPE,tools=facts)
