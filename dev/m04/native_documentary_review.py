"""Pinned private editorial review through native Hermes; mock inference only."""
import secrets

from dev.m04.documentary_review import DocumentaryReview
from dev.m04.l06_review_answer import REPORT_PIN
from dev.m04.native_document_agent_rehearsal import ALIAS, BASE, KEY, make_fixture_agent
from dev.m04.native_document_bridge_rehearsal import require
from jarvis.core import Refusal, canonical
from jarvis.model import strict_json

NAME = "jarvis_document_brief_evidence"
TOOLSET = "jarvis-document-brief-dev"
QUESTIONS = ("documents", "perimetre", "tests", "activation", "actuel")
PROMPT = ("Utilise l’outil de preuve autorisé pour ces cinq questions historiques. "
          "Choisis seulement les preuves référencées par l’outil. N’invente pas d’état actuel.")


class FixtureProvider:
    def __init__(self, *, swap=False):
        self.seen = 0
        self.call_id = "brief_" + secrets.token_hex(8)
        self.swap = swap
        self.final = None

    def send(self, req):
        import httpx
        require(str(req.url) == BASE + "/chat/completions" and req.method == "POST"
                and req.headers.get("authorization") == "Bearer " + KEY)
        data = strict_json(req.read())
        tools = data["tools"]
        require(data["model"] == ALIAS and data.get("stream",False) is False
                and len(tools) == 1 and tools[0]["function"]["name"] == NAME)
        tail = [m for m in data["messages"] if m["role"] not in ("system", "developer")]
        require(tail[0]["role"] == "user" and tail[0]["content"] == PROMPT)
        if self.seen == 0:
            require(len(tail) == 1)
            msg = {"role": "assistant", "content": None, "tool_calls": [
                {"id": self.call_id, "type": "function",
                 "function": {"name": NAME, "arguments": canonical({"questions":list(QUESTIONS)})}}
            ]}
            reason = "tool_calls"
        elif self.seen == 1:
            require([m["role"] for m in tail] == ["user", "assistant", "tool"]
                    and tail[2]["tool_call_id"] == self.call_id)
            returned = strict_json(tail[2]["content"])
            require(type(returned) is list and tuple(row["question_id"] for row in returned) == QUESTIONS)
            chosen = [{"question_id": row["question_id"], "preuve": row["preuve"]} for row in returned]
            if self.swap:
                chosen[0]["preuve"],chosen[2]["preuve"] = chosen[2]["preuve"],chosen[0]["preuve"]
            self.final = canonical({"choix": chosen})
            msg = {"role": "assistant", "content": self.final}
            reason = "stop"
        else:
            raise RuntimeError("unexpected additional provider call")
        self.seen += 1
        return httpx.Response(200, json={"object":"chat.completion","id":"brief-mock","created":0,
            "model":ALIAS,"choices":[{"index":0,"message":msg,"finish_reason":reason}],
            "usage":{"prompt_tokens":0,"completion_tokens":0,"total_tokens":0}})


def scenario(native, agent_class, scope, report, note, *, swap=False):
    view = DocumentaryReview(QUESTIONS, report=report, report_pin=REPORT_PIN, note=note)
    provider = FixtureProvider(swap=swap)
    tool_runs = []
    active = True

    def observe(args):
        try:
            require(active and native.current_session_tool_scope() == scope
                    and provider.seen == 1 and not tool_runs
                    and type(args) is dict and args.keys() == {"questions"} and args["questions"] == list(QUESTIONS))
            result = [view.observe(k) for k in args["questions"]]
            tool_runs.append(True)
            return canonical(result)
        except (ValueError, Refusal, TypeError):
            return canonical({"error":"DOCUMENTARY_REVIEW_REFUSED"})

    schema = {"name":NAME,"description":"Return the five curated historical L06 observations, not the current service status.",
              "parameters":{"type":"object","properties":{"questions":{"type":"array","items":{"type":"string","enum":list(QUESTIONS)},
              "minItems":5,"maxItems":5,"uniqueItems":True}},"required":["questions"],"additionalProperties":False}}

    reg=native.registry
    agent=None
    with native.session_tool_scope(scope):
        require(reg.get_entry(NAME) is None and not reg.get_tool_names_for_toolset(TOOLSET))
        reg.register(name=NAME,toolset=TOOLSET,schema=schema,handler=observe,
                     scope=scope,override=False,max_result_size_chars=4096,execution_timeout=10.0)
        try:
            agent=make_fixture_agent(agent_class,provider,toolset=TOOLSET,tool_name=NAME)
            result=agent.run_conversation(PROMPT,conversation_history=[])
            require(provider.seen == 2 and len(tool_runs) == 1 and result.get("completed") is True
                    and result.get("api_calls")==2 and result.get("final_response")==provider.final)
            try:
                public=view.publish(provider.final.encode("utf-8"))
            except Refusal:
                require(swap)
                public=None
            else:
                require(not swap)
        finally:
            active=False
            try:
                if agent is not None:
                    agent.close()
            finally:
                view.close()
                reg.deregister(NAME,scope=scope)
    require(reg.get_entry(NAME,scope=scope) is None)
    if not swap:
        require([r["statut"] for r in public["reponses"]]==["COMPTAGE_HISTORIQUE","PREVU",
                 "TEST_ARCHIVE","NON_ETABLI","ACTUALITE_NON_VERIFIEE"])
        require("7 documents et 18 références" in public["reponses"][0]["reponse"]
                and public["reponses"][4]["source"] is None
                and all(o["preuve"] is None or o["preuve"] not in canonical(public)
                        for o in strict_json(provider.final)["choix"]))
    return {"publication": public, "tours_agent": provider.seen, "lectures_preuves": len(tool_runs),
            "retrait_outil_confirme": True, "preuves_permutees_refusees": swap}


def run_historical_review(native, agent_class, home, report, note):
    nominal=scenario(native,agent_class,str(home/"brief-native"),report,note)
    refused=scenario(native,agent_class,str(home/"brief-wrong-reference"),report,note,swap=True)
    return dict(nominal=nominal,wrong_references=refused,real_model_calls=0,original_dossier_used=False)
