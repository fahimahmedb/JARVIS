"""Two real Hermes agent turns and a real M04 scoped reader; mock provider only.

Run this isolated DEV process by itself. HOME, cwd, tmp and credentials are
replaced before importing Hermes. Inputs are generated; no project file is read.
"""
import argparse
from contextlib import redirect_stdout
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sys
import tempfile

from dev.m04.document_canary import Case
from dev.m04.native_document_bridge_rehearsal import get_registry, require, UPSTREAM
from jarvis.core import Refusal, canonical, digest
from jarvis.hermes_document import bind_document_tool, TOOL_NAME, TOOLSET
from jarvis.memory import DocumentGrant, pinned_document_from_bytes
from jarvis.model import strict_json

BASE="http://jarvis.invalid/v1"
KEY="non-secret-m04-fixture"
ALIAS="m04-document-mock"


def no_network(event,args):
    # All allowed provider calls go to httpx.MockTransport; no network endpoint exists.
    if event=="socket.__new__" and args[1] in (socket.AF_INET,socket.AF_INET6):
        raise RuntimeError("IP sockets disabled for documentary fixture")
    if event in ("socket.connect","socket.bind"):
        raise RuntimeError("socket connections disabled for documentary fixture")


class IncorrectDocumentAnswer(ValueError):
    pass


class SimulatedProvider:
    """The answer is derived exclusively from the second request's actual tool message."""
    def __init__(self, selection, prompt, stale_count=False):
        self.stale_count=stale_count
        self.selection=dict(selection)
        self.prompt=prompt
        self.call_id="doc_"+secrets.token_hex(8)
        self.posts=[]
        self.final=None

    def answer_from_returned_page(self,page):
        found=[(i,m) for i,line in enumerate(page["text"].split("\n"),1)
               if (m:=re.fullmatch(r"VERIFIE=([0-9]) TEMOIN=([a-f0-9]{32})",line))]
        require(len(found)==1)
        line,m=found[0]
        return canonical(dict(passed=(3 if self.stale_count else int(m[1])),witness=m[2],path=page["path"],
                                  line=line,source_sha256=page["source_sha256"]))

    def send(self, req):
        import httpx
        require(str(req.url)==BASE+"/chat/completions" and req.method=="POST"
                and req.headers.get("authorization")=="Bearer "+KEY)
        body=strict_json(req.read())
        tools=body["tools"]
        require(body["model"]==ALIAS and body.get("stream",False) is False and len(tools)==1
                and tools[0]["function"]["name"]==TOOL_NAME)
        messages=body["messages"]
        n=len(self.posts)+1
        require(n in (1,2))
        tail=[m for m in messages if m["role"] not in ("system","developer")]
        require(tail[0]["role"]=="user" and tail[0]["content"]==self.prompt)
        if n==1:
            require(len(tail)==1)
            msg={"role":"assistant","content":None,"tool_calls":[dict(id=self.call_id,type="function",
                  function=dict(name=TOOL_NAME,arguments=canonical(self.selection)))]}
            reason="tool_calls"
        else:
            require([m["role"] for m in tail]==["user","assistant","tool"])
            calls=tail[1].get("tool_calls")
            require(type(calls) is list and len(calls)==1 and calls[0]["id"]==self.call_id
                    and calls[0]["function"]["name"]==TOOL_NAME
                    and strict_json(calls[0]["function"]["arguments"])==self.selection)
            tool=tail[2]
            require(tool["tool_call_id"]==self.call_id)
            page=strict_json(tool["content"])
            require(page["commit"]==self.selection["commit"] and page["path"]==self.selection["path"]
                    and page["index"]==0 and page["start"]==0
                    and digest(page["text"].encode())==page["source_sha256"])
            self.final=self.answer_from_returned_page(page)
            msg={"role":"assistant","content":self.final}
            reason="stop"
        self.posts.append(body)  # process-local diagnostic; never serialize private transcripts
        return httpx.Response(200,json={"object":"chat.completion","id":"doc-mock","created":0,
            "model":ALIAS,"choices":[{"index":0,"message":msg,"finish_reason":reason}],
            "usage":{"prompt_tokens":0,"completion_tokens":0,"total_tokens":0}})


def make_fixture_agent(agent_class, provider, *, toolset=TOOLSET, tool_name=TOOL_NAME):
    import httpx
    class FixtureAgent(agent_class):
        def _create_openai_client(self,kwargs,*,reason,shared):
            require(reason in ("agent_init","chat_completion_request")
                    and str(kwargs.get("base_url","")).rstrip("/")==BASE and kwargs.get("api_key")==KEY)
            cli=httpx.Client(transport=httpx.MockTransport(provider.send),trust_env=False,follow_redirects=False)
            try:
                return super()._create_openai_client({**kwargs,"http_client":cli,"max_retries":0},
                                                     reason=reason,shared=shared)
            except BaseException:
                cli.close()
                raise
    agent=FixtureAgent(base_url=BASE,api_key=KEY,provider="custom",api_mode="chat_completions",
        model=ALIAS,max_iterations=2,max_tokens=256,run_budget_seconds=60,
        enabled_toolsets=[toolset],skip_context_files=True,load_soul_identity=False,
        skip_memory=True,skip_background_review=True,save_trajectories=False,quiet_mode=True,
        fallback_model={},credential_pool=None,checkpoints_enabled=False,session_id="m04-"+secrets.token_hex(12))
    require(agent.valid_tool_names=={tool_name} and agent._disable_streaming is True and not agent._fallback_chain)
    return agent


def scenario(native, agent_class, case, scope, *, stale_count=False):
    raw=case.bytes()
    sha=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()
    call=case.expected_call()
    grant=DocumentGrant(call["project"],call["commit"],((call["path"],sha),))
    selection={k:call[k] for k in ("path","commit","index")}
    prompt=("Appelle "+TOOL_NAME+" une fois, avec "+canonical(selection)+
            ". Donne le nombre effectivement vérifié (pas le prévu), le témoin, la pièce, sa ligne LF et son empreinte.")
    provider=SimulatedProvider(selection,prompt,stale_count)
    consumed=[]
    def reader(active_grant,path):
        require(active_grant is grant and path==selection["path"] and len(provider.posts)==1 and not consumed)
        consumed.append(path)
        return pinned_document_from_bytes(grant,path,sha,raw)
    agent=None
    with bind_document_tool(native,scope=str(scope),grant=grant,reader=reader,is_running=lambda:True):
        try:
            agent=make_fixture_agent(agent_class,provider)
            result=agent.run_conversation(prompt,conversation_history=[])
            require(len(provider.posts)==2 and len(consumed)==1 and result.get("completed") is True
                    and result.get("api_calls")==2 and result.get("final_response")==provider.final
                    and case.witness not in canonical(provider.posts[0]))
            if strict_json(provider.final)!=case.answer():
                raise IncorrectDocumentAnswer("answer disagrees with returned document")
        finally:
            if agent is not None:
                agent.close()
    require(native.registry.get_entry(TOOL_NAME,scope=str(scope)) is None)
    answer=strict_json(provider.final)
    return dict(observed=answer["passed"],line=answer["line"],source_sha256=answer["source_sha256"],
                verified_answer_sha256=digest(provider.final.encode("utf-8")),native_document_reads=len(consumed),
                observed_model_api_posts=len(provider.posts),second_turn_used_first_tool_result=True,
                fixture_witness_not_in_first_request=True,registration_removed=True)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--hermes-src",required=True)
    p.add_argument("--private-work-dir",required=True,help="existing private disposable directory")
    p.add_argument("--check-fixture-attempt",action="store_true",help="also bind a new synthetic attempt to a local fixture ticket")
    p.add_argument("--check-fixture-instance", action="store_true", help="also test two independently named fixture stores")
    p.add_argument("--historical-reviewed-note", help="optional exact M04 reviewed L06 note, with redacted report")
    p.add_argument("--historical-redacted-receipt",help="optional exact M03 redacted report, no original dossier")
    args=p.parse_args(argv)
    derived_raw=None
    historical_note=None
    if args.historical_redacted_receipt:
        from dev.m04.l06_review_answer import read_bounded
        from dev.m04.derived_receipt_agent import counters_from_receipt
        derived_raw=read_bounded(args.historical_redacted_receipt)
        counters_from_receipt(derived_raw)
    if args.historical_reviewed_note:
        require(derived_raw is not None)
        from dev.m04.l06_review_answer import answer, read_bounded
        historical_note=read_bounded(args.historical_reviewed_note)
        answer(historical_note,derived_raw)
    upstream=Path(args.hermes_src).resolve(strict=True)
    work=Path(args.private_work_dir).resolve(strict=True)
    require(work.is_dir() and work.stat().st_uid==os.getuid() and work.stat().st_mode & 0o077==0)
    old=Path.cwd()
    with tempfile.TemporaryDirectory(prefix="native-document-",dir=work) as td:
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
                rows=[scenario(native,AIAgent,Case(n,secrets.token_hex(16)),home/("scope-"+str(n))) for n in (3,8)]
                negative_scope=home/"scope-stale"
                try:
                    scenario(native,AIAgent,Case(8,secrets.token_hex(16)),negative_scope,stale_count=True)
                except IncorrectDocumentAnswer:
                    require(native.registry.get_entry(TOOL_NAME,scope=str(negative_scope)) is None)
                else:
                    raise RuntimeError("stale answer accepted")
                derived=None
                if derived_raw is not None:
                    from dev.m04.derived_receipt_agent import run_derived_receipt
                    derived=run_derived_receipt(native,AIAgent,home/"scope-historical-redacted",derived_raw)
                instances=None
                if args.check_fixture_instance:
                    from dev.m04.instance_bound_document_rehearsal import run_instance_pair
                    instances=run_instance_pair(native,AIAgent,home)
                review=None
                if historical_note is not None:
                    from dev.m04.native_documentary_review import run_historical_review
                    review=run_historical_review(native,AIAgent,home,derived_raw,historical_note)
                binding=None
                if args.check_fixture_attempt:
                    from dev.m04.scoped_document_attempt import check,run_document_attempt
                    ctx=dict(task_id=digest(b"synthetic-M04-task"),generation=1,ticket_sha256=digest(b"redacted-M04-test-ticket"))
                    binding=run_document_attempt(native,AIAgent,home/"scope-ticket",**ctx,observed_count=8)
                    try:
                        check(binding,**{**ctx,"generation":2},expected_receipt_sha256=binding["receipt_sha256"])
                    except Refusal:
                        pass
                    else:
                        raise RuntimeError("other generation accepted")
        finally:
            os.chdir(old)
    print(canonical(dict(scope="LOCAL_ACTUAL_HERMES_WITH_DOCUMENT_TOOL_AND_MOCK_PROVIDER",
                         hermes_source_revision=UPSTREAM,observed=rows,stale_count_rejected_after_two_turns=True,real_model_calls=0,
                         oracle_used=False,original_dossier_used=False,service_used=False,fixture_attempt=binding,
                         instance_pair=instances,redacted_historical_receipt=derived,historical_review=review)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
