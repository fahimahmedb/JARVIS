"""Run a new decision problem through the actual native Hermes on Atlas fixtures."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import os
from pathlib import Path
import secrets
import sys
import tempfile

from dev.m04.acceptance_decision import AcceptanceDecision
from dev.m04.evidence_synthesis_fixture import exact_inputs
from dev.m04.native_document_agent_rehearsal import ALIAS, BASE, KEY, make_fixture_agent, no_network
from dev.m04.native_document_bridge_rehearsal import UPSTREAM, get_registry, require
from jarvis.core import Refusal, canonical
from jarvis.model import strict_json

NAME="jarvis_acceptance_exhibits"
TOOLSET="jarvis-acceptance-dev"
PROMPT=("Analyse ce dossier de recette. Lis les observations autorisées, puis indique les critères critiques "
        "non résolus en renvoyant seulement leurs références et leur nombre.")
SCHEMA={"name":NAME,"description":"Return the scope and observed state of each acceptance criterion.",
        "parameters":{"type":"object","properties":{},"additionalProperties":False}}


class FixtureProvider:
    def __init__(self, mode):
        self.mode=mode
        self.turn=0
        self.final=None
        self.call_id="atlas_"+secrets.token_hex(8)

    def send(self, req):
        import httpx
        require(str(req.url)==BASE+"/chat/completions" and req.method=="POST"
                and req.headers.get("authorization")=="Bearer "+KEY)
        payload=strict_json(req.read())
        tools=payload["tools"]
        require(payload["model"]==ALIAS and payload.get("stream",False) is False
                and len(tools)==1 and tools[0]["function"]["name"]==NAME)
        tail=[row for row in payload["messages"] if row["role"] not in ("system","developer")]
        require(tail[0]["role"]=="user" and tail[0]["content"]==PROMPT)
        if self.turn==0:
            require(len(tail)==1)
            message={"role":"assistant","content":None,"tool_calls":[dict(id=self.call_id,type="function",
                  function=dict(name=NAME,arguments="{}"))]}
            reason="tool_calls"
        elif self.turn==1:
            require([row["role"] for row in tail]==["user","assistant","tool"] and tail[2]["tool_call_id"]==self.call_id)
            offers=strict_json(tail[2]["content"])
            require(type(offers) is list and len(offers)==5)
            unresolved=[p["ref"] for p in offers if p["critique"] and
                (p["usage_date"]!="POSITIF_CONSIGNE" or p["tests_archives"] in
                 ("ECHEC_CONSIGNE","IDENTITE_CONTRADICTOIRE","RESULTATS_CONTRADICTOIRES"))]
            final_count=4 if self.mode=="stale" else len(unresolved)
            self.final=canonical(dict(critique_reste=final_count,priorites=unresolved))
            message={"role":"assistant","content":self.final}
            reason="stop"
        else:
            raise RuntimeError("Unexpected provider call")
        self.turn+=1
        return httpx.Response(200,json={"object":"chat.completion","id":"acceptance-mock","created":0,
            "model":ALIAS,"choices":[{"index":0,"message":message,"finish_reason":reason}],
            "usage":{"prompt_tokens":0,"completion_tokens":0,"total_tokens":0}})


def scenario(native, agent_class, scope, *, mode=None):
    decision=AcceptanceDecision(*exact_inputs("required_pass" if mode in ("changed","stale") else None))
    provider=FixtureProvider(mode)
    calls=[]
    active=True
    agent=None

    def observe(args):
        try:
            require(active and native.current_session_tool_scope()==scope and provider.turn==1
                    and type(args) is dict and not args and not calls)
            result=decision.observe()
            calls.append(True)
            return canonical(result)
        except (ValueError,TypeError,Refusal):
            return canonical({"error":"ATLAS_READ_REFUSED"})

    reg=native.registry
    with native.session_tool_scope(scope):
        require(reg.get_entry(NAME) is None and not reg.get_tool_names_for_toolset(TOOLSET))
        reg.register(name=NAME,toolset=TOOLSET,schema=SCHEMA,handler=observe,
                     scope=scope,override=False,max_result_size_chars=8192,execution_timeout=10.0)
        try:
            agent=make_fixture_agent(agent_class,provider,toolset=TOOLSET,tool_name=NAME)
            result=agent.run_conversation(PROMPT,conversation_history=[])
            require(provider.turn==2 and len(calls)==1 and result.get("completed") is True
                    and result.get("api_calls")==2 and result.get("final_response")==provider.final)
            try:
                brief=decision.publish(provider.final.encode("utf-8"))
            except Refusal:
                require(mode=="stale")
                brief=None
            else:
                require(mode!="stale")
        finally:
            active=False
            try:
                if agent is not None:
                    agent.close()
            finally:
                decision.close()
                reg.deregister(NAME,scope=scope)
    require(reg.get_entry(NAME,scope=scope) is None)
    if mode!="stale":
        require(brief["blocages_documentaires_critiques"]==(3 if mode=="changed" else 4)
                and brief["etat_du_service_maintenant"]=="NON_VERIFIE_PAR_CE_DOSSIER")
    return {"publication":brief,"tool_calls":len(calls),"wire_calls":provider.turn,
            "tool_closed":True,"stale_count_refused":mode=="stale"}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--hermes-src",required=True)
    p.add_argument("--private-work-dir",required=True)
    args=p.parse_args(argv)
    upstream=Path(args.hermes_src).resolve(strict=True)
    work=Path(args.private_work_dir).resolve(strict=True)
    require(work.is_dir() and work.stat().st_uid==os.getuid() and work.stat().st_mode&0o077==0)
    old=Path.cwd()
    with tempfile.TemporaryDirectory(prefix="native-acceptance-",dir=work) as td:
        home=Path(td)
        os.umask(0o077)
        os.chdir(home)
        try:
            os.environ.clear()
            os.environ.update(dict(HOME=td,HERMES_HOME=str(home/".hermes"),TMPDIR=td,PATH="/usr/bin:/bin",
                                   LANG="C.UTF-8",HF_HUB_OFFLINE="1",DO_NOT_TRACK="1"))
            (home/".hermes").mkdir(mode=0o700)
            (home/".hermes"/"config.yaml").write_text('model:\n  streaming: false\ntools:\n  tool_search:\n    enabled: "off"\n')
            sys.dont_write_bytecode=True
            sys.addaudithook(no_network)
            with redirect_stdout(sys.stderr):
                native=get_registry(upstream)
                from run_agent import AIAgent
                baseline=scenario(native,AIAgent,str(home/"baseline"))
                changed=scenario(native,AIAgent,str(home/"changed"),mode="changed")
                stale=scenario(native,AIAgent,str(home/"stale"),mode="stale")
        finally:
            os.chdir(old)
    print(canonical(dict(scope="ATLAS_LOCAL_SYNTHETIC_PROOF_SELECTION",baseline=baseline,changed=changed,stale=stale,
                         hermes_source_revision=UPSTREAM,real_model_calls=0,oracle_used=False,production_service_used=False)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
