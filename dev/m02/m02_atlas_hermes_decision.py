"""Atlas and pinned holdouts, same explicit fake provider; real Hermes transport when requested."""
from contextlib import redirect_stdout
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from time import perf_counter

from dev.m04.acceptance_decision import AcceptanceDecision
from dev.m04.evidence_synthesis import compile_brief
from dev.m02.m02_document_judgment import Offer, atlas_cases, choose
from jarvis.core import Refusal, canonical, digest
from jarvis.model import strict_json

NATIVE_FILE="m02_atlas_hermes_decision"
M06_HOLDOUT_SHA="c51470b48e912e2112f6bd76febad347aface676847de569d0305bcdabd5aae6"


def _packet(data):
    return canonical(data).encode()


def _summary(brief):
    return dict(critical_holds=brief["blocages_documentaires_critiques"],
                current_status=brief["etat_du_service_maintenant"], decision=brief["decision"],
                criteria=[dict(label=x["point"],critical=x["critique"],hold=x["suite_proposee"],
                               tests=x["tests_archives"]["etat"],
                               distinct_tests=x["tests_archives"]["preuves_distinctes"],
                               mentions=x["tests_archives"]["mentions"],usage=x["usage_date"]["etat"])
                          for x in brief["criteres"]])


def _proposal(data, *, stale=False):
    references=[r["ref"] for r in data if r["critique"] and
                (r["usage_date"]!="POSITIF_CONSIGNE" or r["tests_archives"] in
                 ("ECHEC_CONSIGNE","IDENTITE_CONTRADICTOIRE","RESULTATS_CONTRADICTOIRES"))]
    return canonical(dict(critique_reste=len(references)+(1 if stale else 0),priorites=references))


def native_receive(agent_class, native, scope, inputs, current, *, stale=False):
    import httpx
    import secrets
    from dev.m04.native_acceptance_decision import NAME, TOOLSET, PROMPT, SCHEMA
    from dev.m04.native_document_agent_rehearsal import ALIAS, BASE, KEY, make_fixture_agent
    from dev.m04.native_document_bridge_rehearsal import require
    t=perf_counter()
    decision=AcceptanceDecision(*inputs)
    offered=compile_brief(*inputs)
    class Provider:
        def __init__(self):
            self.turn=0
            self.digest=None
            self.final=None
            self.call_id="atlas_"+secrets.token_hex(8)
        def send(self,req):
            require(str(req.url)==BASE+"/chat/completions" and req.method=="POST"
                    and req.headers.get("authorization")=="Bearer "+KEY)
            p=strict_json(req.read())
            tail=[r for r in p["messages"] if r["role"] not in ("system","developer")]
            require(current() and p["model"]==ALIAS and p.get("stream",False) is False
                    and len(p["tools"])==1 and p["tools"][0]["function"]["name"]==NAME and
                    tail[0]=={"role":"user","content":PROMPT})
            if self.turn==0:
                require(len(tail)==1)
                m=dict(role="assistant",content=None,tool_calls=[dict(id=self.call_id,type="function",
                              function=dict(name=NAME,arguments="{}"))])
                reason="tool_calls"
            else:
                require(self.turn==1 and [r["role"] for r in tail]==["user","assistant","tool"]
                        and tail[2]["tool_call_id"]==self.call_id)
                self.digest=digest(tail[2]["content"].encode())
                values=strict_json(tail[2]["content"])
                require(type(values) is list and len(values)==len(offered["criteres"]))
                self.final=_proposal(values,stale=stale)
                m=dict(role="assistant",content=self.final)
                reason="stop"
            self.turn+=1
            return httpx.Response(200,json=dict(object="chat.completion",id="atlas-paired-mock",
                created=0,model=ALIAS,choices=[dict(index=0,message=m,finish_reason=reason)],
                usage=dict(prompt_tokens=0,completion_tokens=0,total_tokens=0)))
    provider=Provider()
    calls=[]
    a=None
    def observe(args):
        require(current() and native.current_session_tool_scope()==scope and provider.turn==1
                and type(args) is dict and not args and not calls)
        output=canonical(decision.observe())
        calls.append(digest(output.encode()))
        return output
    with native.session_tool_scope(scope):
        reg=native.registry
        require(reg.get_entry(NAME) is None and not reg.get_tool_names_for_toolset(TOOLSET))
        reg.register(name=NAME,toolset=TOOLSET,schema=SCHEMA,handler=observe,
                     scope=scope,override=False,max_result_size_chars=8192,execution_timeout=10.0)
        try:
            a=make_fixture_agent(agent_class,provider,toolset=TOOLSET,tool_name=NAME)
            result=a.run_conversation(PROMPT,conversation_history=[])
            require(current() and provider.turn==2 and len(calls)==1 and calls[0]==provider.digest
                    and result.get("completed") is True and result.get("api_calls")==2
                    and result.get("final_response")==provider.final)
            try:
                brief=decision.publish(provider.final.encode("utf-8"))
            except Refusal:
                brief=None
            require((brief is None)==stale)
        finally:
            try:
                if a is not None:
                    a.close()
            finally:
                decision.close()
                reg.deregister(NAME,scope=scope)
    require(reg.get_entry(NAME,scope=scope) is None)
    return dict(hermes_calls=provider.turn,tool_calls=len(calls),handoff_sha256=provider.digest,
                final_proposed_sha256=digest(provider.final.encode()),proposal_accepted=brief is not None,
                user_effect=False,result=_summary(brief) if brief is not None else None,
                hermes_seconds=perf_counter()-t)


def _cases(holdout):
    for name in ("fresh_usage","duplicate"):
        base,offers,pool=atlas_cases(name)
        yield name,base,offers,pool,"export",2,0
    if holdout is not None:
        raw=holdout.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=M06_HOLDOUT_SHA:
            raise Refusal("M06_HOLDOUT_PIN")
        wrapper=strict_json(raw.decode())
        if wrapper["schema"]!="M06-BLINDED-SYNTHETIC-EVIDENCE-CHOICE/1":
            raise Refusal("M06_HOLDOUT_SCHEMA")
        for r in wrapper["cases"]:
            base=(r["raw_manifest_utf8"].encode(),r["manifest_pin"],{k:v.encode() for k,v in r["exhibits_utf8"].items()})
            yield r["case"],base,tuple(Offer(**o) for o in r["offers"]),{k:v.encode() for k,v in r["optional_bodies_utf8"].items()},r["target_topic"],r["budget"],r["reserve"]


def run(astra_bytes, holdout=None, *, consume=None):
    outputs={}
    for name,base,offers,pool,target,budget,reserve in _cases(holdout):
        o=outputs[name]={}
        for mode in ("fixed","astra"):
            read_order=[]
            def reader(eid):
                read_order.append(eid)
                return pool[eid]
            try:
                chosen,trace=choose(base,offers=offers,reader=reader,source=astra_bytes,target=target,
                                    budget=budget,reserve=reserve,mode=mode,current=lambda:True)
                if read_order!=[x["offer"] for x in trace["observations"]]:
                    raise Refusal("TRACE_READ_DISAGREES")
                expected=compile_brief(*chosen)
                delivery=consume(name+"-"+mode,chosen) if consume is not None else None
                if delivery is not None and (delivery["result"]!=_summary(expected)
                                             or delivery["proposal_accepted"] is not True):
                    raise Refusal("NATIVE_FINAL_DIFFERS_FROM_LOCAL_CONTROLLER")
                o[mode]=dict(trace,controller_result=_summary(expected),read_order=read_order,delivery=delivery,
                             critical_error=False,controller_refused=False)
            except (Refusal,ValueError,TypeError,KeyError,RuntimeError,AssertionError) as e:
                # Failed variants are retained; they are never excluded from comparison.
                o[mode]=dict(read_order=read_order,error_class=type(e).__name__,critical_error=True,
                             controller_refused=True,proposal_accepted=False)
    return outputs


def counter_run(astra_bytes, consume):
    """Same synthetic cases and provider; deliberately keep the V1 critical miss."""
    from dev.m02.m02_atlas_counterexamples import inputs
    traces={}
    for name in ("contrary","byte_duplicate","alias_no_lineage"):
        base,offers,pool=inputs(name)
        modes=traces[name]={}
        for mode in ("fixed","astra","astra_guarded"):
            reads=[]
            def read(i):
                reads.append(i)
                return pool[i]
            try:
                chosen,trace=choose(base,offers=offers,reader=read,source=astra_bytes,target="export",
                                    budget=2,reserve=0,mode=mode,current=lambda:True)
                delivered=consume(name+"-"+mode,chosen)
                critical=name=="contrary" and not trace["target_remains_held"]
                require_same=delivered["result"]["critical_holds"]==trace["observed_holds"]
                modes[mode]=dict(trace,reads=reads,delivery=delivered,
                                 critical_miss_against_full_fixture=critical,
                                 delivered_count_matches_controller=require_same)
            except (Refusal,ValueError,TypeError,KeyError,RuntimeError,AssertionError) as err:
                modes[mode]=dict(reads=reads,adapter_error=type(err).__name__,reply_published=False)
    return traces


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--astra",required=True,type=Path)
    p.add_argument("--holdout",type=Path)
    p.add_argument("--hermes-src",type=Path)
    p.add_argument("--private-work-dir",type=Path)
    p.add_argument("--contradiction-tests",action="store_true")
    ns=p.parse_args()
    astra_bytes=ns.astra.read_bytes()
    if ns.hermes_src is None:
        if ns.contradiction_tests:
            from dev.m02.m02_atlas_counterexamples import test
            print(canonical(test(astra_bytes)))
            return 0
        result=run(astra_bytes,ns.holdout)
        print(canonical(dict(scope="CONTROLLER_ONLY_NO_MODEL",cases=result)))
        return 0
    from dev.m04.native_acceptance_decision import get_registry, no_network, require
    upstream=ns.hermes_src.resolve(strict=True)
    work=ns.private_work_dir.resolve(strict=True)
    holdout=ns.holdout.resolve() if ns.holdout else None
    require(work.is_dir() and work.stat().st_uid==os.getuid() and work.stat().st_mode&0o077==0)
    old=Path.cwd()
    with tempfile.TemporaryDirectory(prefix="m02-atlas-native-",dir=work) as td:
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
                def consume(tag,chosen):
                    return native_receive(AIAgent,native,str(home/tag),chosen,lambda:True)
                if ns.contradiction_tests:
                    result=counter_run(astra_bytes,consume)
                    stale=None
                else:
                    result=run(astra_bytes,holdout,consume=consume)
                    b,_,_=atlas_cases("fresh_usage")
                    stale=native_receive(AIAgent,native,str(home/"stale"),b,lambda:True,stale=True)
        finally:
            os.chdir(old)
    print(canonical(dict(scope="ACTUAL_HERMES_WITH_IDENTICAL_SIMULATED_PROVIDER",cases=result,
                         stale_variant=stale,oracle_used=False,real_model_calls=0)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
