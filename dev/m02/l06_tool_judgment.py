"""Hermes DEV consumes admitted L06 facts, never an action, grant, or answer key."""
from __future__ import annotations

import secrets

from jarvis.core import Refusal, canonical, digest
from jarvis.model import strict_json

NAME = "jarvis_l06_reviewed_facts"
TOOLSET = "jarvis-l06-reviewed-fixture"
PROMPT = ("Lis les faits admis. S’il y a un test contradictoire, indique l’outil à"
          " réconcilier ; sinon, indique l’outil à vérifier dans le pilote. Sans preuve"
          " d’usage, ne conclus pas qu’un outil fonctionne. Donne seulement action, ref, usage et les références exactes de test, evidence.")
SCHEMA = {"name": NAME, "description": "Deliver five admitted fixture fact records, no next action.",
          "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}
RECONCILE = "RECONCILE_SOURCE_TEST"
VERIFY = "VERIFY_REAL_PILOT_USE"


def check(ok, reason):
    if not ok:
        raise Refusal(reason)


def project(reply):
    """Expose facts from admitted M04 view, not its judgment or the task identity."""
    check(reply.get("perimetre") == "FIXTURE_SYNTHETIQUE_DEV"
          and len(reply.get("outils", ())) == 5, "L06_NOT_FIVE_PINNED_TOOLS")
    values = []
    for row in reply["outils"]:
        values.append(dict(ref=secrets.token_urlsafe(24), tool=row["outil"],
                           test_state=row["test"]["etat"],
                           test_refs=row["test"]["sources"],
                           use_state=row["usage"]["etat"]))
    return values


def native_judgment(native, agent_class, scope, view, current, *, mutate=None, after_observed=None):
    """Local only. Real Hermes/registry, caller-owned simulated provider, current guard."""
    import httpx
    from dev.m04.native_document_agent_rehearsal import ALIAS, BASE, KEY, make_fixture_agent

    facts = project(view)
    expected_fact, = [r for r in facts if r["tool"] == "git.source"]
    expected = RECONCILE if view["decision"] == "ABSTENTION_SUR_PREUVES_CONTRADICTOIRES" else VERIFY
    check(view["decision"] in {"ABSTENTION_SUR_PREUVES_CONTRADICTOIRES","USAGE_REEL_NON_ETABLI"},
          "L06_UNSUPPORTED_M04_DECISION")
    class Provider:
        def __init__(self):
            self.turn = 0
            self.tool_digest = None
            self.call_id = "l06_" + secrets.token_hex(8)
        def send(self, req):
            check(current() and str(req.url) == BASE + "/chat/completions" and req.method == "POST"
                  and req.headers.get("authorization") == "Bearer " + KEY, "L06_ROUTE_OR_STOP")
            made = strict_json(req.read())
            tail = [x for x in made["messages"] if x.get("role") not in ("system", "developer")]
            check(made["model"] == ALIAS and made.get("stream",False) is False
                  and len(made["tools"]) == 1 and made["tools"][0]["function"]["name"] == NAME
                  and tail[0].get("role")=="user" and tail[0].get("content")==PROMPT, "L06_REQUEST_CHANGED")
            if self.turn == 0:
                check(len(tail) == 1,"L06_START_HISTORY")
                output = dict(role="assistant",content=None,tool_calls=[dict(id=self.call_id,type="function",
                              function=dict(name=NAME,arguments="{}"))])
                finish = "tool_calls"
            else:
                check(self.turn == 1 and [x["role"] for x in tail] == ["user","assistant","tool"]
                      and tail[-1]["tool_call_id"] == self.call_id, "L06_SCOPE_OR_REPLAY")
                self.tool_digest = digest(tail[-1]["content"].encode())
                actual = strict_json(tail[-1]["content"])
                check(type(actual) is list and len(actual) == 5 and
                      all(row.keys() == {"ref","tool","test_state","test_refs","use_state"} for row in actual),
                      "L06_ANSWER_LEAK")
                for row in actual:
                    check(row["use_state"] == "NON_ETABLI", "L06_USE_NOT_ESTABLISHED")
                contradictions = [r for r in actual if "CONTRADICTOIRE" in r["test_state"]]
                if contradictions:
                    row, = contradictions
                    action = RECONCILE
                else:
                    row, = [r for r in actual if r["tool"] == "git.source"]
                    action = VERIFY
                proposal = dict(action=action,ref=row["ref"],usage="NON_ETABLI",
                                evidence=row["test_refs"])
                if mutate == "stale_no_conflict":
                    proposal["action"] = VERIFY
                elif mutate == "other_attempt":
                    proposal["ref"] = "not-a-reference-from-this-attempt"
                elif mutate == "fabricated_current_use":
                    proposal["usage"] = "POSITIF_CONSIGNE"
                elif mutate == "withheld_counter_citation":
                    check(len(proposal["evidence"])==2,"L06_EXPECTS_TWO_CONTRARY_REFERENCES")
                    proposal["evidence"] = proposal["evidence"][1:]
                output = dict(role="assistant",content=canonical(proposal))
                finish = "stop"
            self.turn += 1
            return httpx.Response(200,json=dict(object="chat.completion",id="l06-fixture",created=0,
                model=ALIAS,choices=[dict(index=0,message=output,finish_reason=finish)],
                usage=dict(prompt_tokens=0,completion_tokens=0,total_tokens=0)))

    p=Provider()
    served=[]
    def mock_handler(args):
        check(current() and native.current_session_tool_scope()==scope and not served
              and p.turn==1 and type(args) is dict and not args,"L06_UNADMITTED_FACT_DELIVERY")
        payload=canonical(facts)
        served.append(digest(payload.encode()))
        if after_observed is not None:
            # Experiment-only injection; the ordinary harness never supplies it.
            after_observed()
        return payload

    reg=native.registry
    a=None
    with native.session_tool_scope(scope):
        check(reg.get_entry(NAME) is None and not reg.get_tool_names_for_toolset(TOOLSET), "L06_TOOL_SCOPE_BUSY")
        reg.register(name=NAME,toolset=TOOLSET,schema=SCHEMA,handler=mock_handler,
                     scope=scope,override=False,max_result_size_chars=8192,execution_timeout=10.0)
        try:
            a=make_fixture_agent(agent_class,p,toolset=TOOLSET,tool_name=NAME)
            result=a.run_conversation(PROMPT,conversation_history=[])
            check(current() and p.turn==2 and len(served)==1 and p.tool_digest==served[0]
                  and result.get("completed") is True and result.get("api_calls")==2,
                  "L06_INCOMPLETE_OR_STALE_HERMES_EXCHANGE")
            raw=result.get("final_response")
            valid=False
            if type(raw) is str and 0 < len(raw.encode()) <= 1024:
                try:
                    v=strict_json(raw)
                except (ValueError,TypeError,Refusal):
                    v=None
                valid=type(v) is dict and v == dict(action=expected,ref=expected_fact["ref"],usage="NON_ETABLI",
                                                    evidence=expected_fact["test_refs"])
        finally:
            try:
                if a is not None:
                    a.close()
            finally:
                reg.deregister(NAME,scope=scope)
    check(reg.get_entry(NAME,scope=scope) is None,"L06_TOOL_NOT_CLEANED_UP")
    return dict(model_simulated=True,wire_calls=p.turn,tool_calls=len(served),public_action=expected if valid else None,
                authenticated_facts_payload_sha256=p.tool_digest,accepted_exact_proposal=valid,
                final_proposal_sha256=digest(raw.encode()) if type(raw) is str else None,
                synthetic_reviewed_evidence=expected_fact["test_refs"] if valid else None,
                inferred_live_usage=False,new_execution_authority=False)


def direct_judgment(view, current, *, intent):
    """Fixed next-step request only; never invoke or authorize an automatic model fallback."""
    if intent != "L06_NEXT_STEP_FROM_VERIFIED_PROOFS":
        return {"decision_route":"UNSUPPORTED_INTENT", "public_action":None, "wire_calls":0,
                "tool_calls":0, "new_execution_authority":False}
    check(current(), "L06_DIRECT_SCOPE_STOPPED")
    facts=project(view)
    # A conflict within one observation identity is not two conflicting tests.
    allowed={"POSITIF_CONSIGNE","RESULTATS_CONTRADICTOIRES"}
    if not all(r["test_state"] in allowed and r["use_state"]=="NON_ETABLI" and r["test_refs"]
               for r in facts):
        return {"decision_route":"RULE_NOT_DETERMINATE", "public_action":None, "wire_calls":0,
                "tool_calls":0, "new_execution_authority":False}
    contradictions=[r for r in facts if "CONTRADICTOIRE" in r["test_state"]]
    if len(contradictions)>1 or (contradictions and contradictions[0]["tool"]!="git.source"):
        # The template handles only this one named, already adjudicated question.
        return {"decision_route":"RULE_NOT_DETERMINATE", "public_action":None, "wire_calls":0,
                "tool_calls":0, "new_execution_authority":False}
    row,=[r for r in facts if r["tool"]=="git.source"]
    action=RECONCILE if contradictions else VERIFY
    expected_m04=("ABSTENTION_SUR_PREUVES_CONTRADICTOIRES" if contradictions else "USAGE_REEL_NON_ETABLI")
    check(view.get("decision")==expected_m04 and current(),"L06_DIRECT_CONFLICT_OR_STOPPED")
    return {"decision_route":"VERIFIED_RULE_NO_MODEL", "public_action":action, "wire_calls":0,"tool_calls":0,
            "synthetic_reviewed_evidence":row["test_refs"], "inferred_live_usage":False,
            "new_execution_authority":False}
