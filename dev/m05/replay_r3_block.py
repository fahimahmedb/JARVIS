"""Replay the scoped M06 review notice in the existing R3 fixture harness."""
from base64 import b64encode
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


SCENARIOS = r"""// Compare the historical closed read and the exact proposed BLOCK reason.
assert.equal(tool.playwrightPackage,'1.62.1');
assert.equal(tool.babelSha256,'01511e45db7646e2a12890de8d7866caa0754c8799db6407a6345236f4bed0c4');
const {capture, phase}=JSON.parse(Buffer.from(process.argv.at(-2),'base64').toString('utf8'));
const c=JSON.parse(capture), reason='DOCUMENT_REVIEW_OR_CONSUMPTION_UNKNOWN';
assert.equal(c.case,'M05_R3_SYNTHETIC_REVIEW_UNKNOWN_ONLY');
assert.equal(c.project,'integration');
assert.equal(c.turns.length,5);
const held=c.blocked.raw_tasks[0][0],good=c.completed.task_id;
assert.equal(c.turns[1],held);assert.equal(c.turns[4],good);
assert.notEqual(held,good);
const outer=(task,rows,document)=> {
  const scope=['fixture-only',c.project,task];
  return {scope,status:{source:'PINNED_CLOSED_DEV',scope,source_sha256:sha(capture),
    captured_at:150,observed_at:151,freshness:'UNKNOWN',fleet_sentinel:'ABSENT_OBSERVED',
    profile_sentinel:'ABSENT_OBSERVED',raw_tasks:rows,execution:'UNKNOWN',stop_barrier:'UNKNOWN',
    quiescence:'UNKNOWN',verified_completion:'UNKNOWN'},
    environment:'SYNTHETIC_DEV_ONLY',execution:'UNKNOWN',verified_completion:'UNKNOWN',...document};
};
const ready=outer(good,[c.completed.raw_task],
  {document:c.completed.document,document_sha256:c.completed.document_sha256});
const stop=outer(held,c.blocked.raw_tasks,{document:null,document_sha256:null,document_notice:reason});
const {parseConsultation}=dependencies['./m05-consultation-core'];
assert.ok(parseConsultation(ready));
assert.equal(Boolean(parseConsultation(stop)),phase==='AFTER');
const readyNow=()=>waitFor(()=>!!orNull(e=>e.props['aria-label']==='Synthèse documentaire'));
const heldNow=()=>waitFor(()=>!!orNull(e=>e.props['aria-label']==='Preuve documentaire indisponible'));
const checks=[];
try {
  enqueue(ready);mountConsultation();await readyNow();signals(1);
  assert.match(txt(label('Synthèse documentaire')),/brief-10\.txt/);
  const old=button('Afficher la preuve brute').props.onClick;
  old();flush();assert.ok(projectionVisible());
  enqueue(stop);activator('Actualiser');signals(2);
  assert.equal(projectionVisible(),false);
  if(phase==='BEFORE'){
    await waitFor(()=>statusText().includes('Source indisponible'));
    assert.equal(orNull(e=>e.props['aria-label']==='Tâches'),null);
    checks.push('review_reason_hidden_as_generic_unavailable');
  } else {
    await heldNow();
    assert.match(statusText(),/La relecture n’a pas confirmé le résultat de cette demande/);
    const status=txt(label('Tâches'));
    assert.ok(status.includes(held));assert.ok(!status.includes(good));
    assert.match(status,/BLOCK.*achèvement vérifié : UNKNOWN/);
    assert.ok(!txt(tree).includes('brief-10.txt'));
    assert.ok(!txt(tree).includes('Aucune recherche documentaire demandée'));
    assert.equal(projectionVisible(),false);
    assert.equal(orNull(e=>e.props['aria-label']==='Synthèse documentaire'),null);
    assert.equal(orNull(e=>e.type==='button'&&txt(e)==='Afficher la preuve brute'),null);
    old();flush();assert.equal(projectionVisible(),false);
    checks.push('only_selected_blocked_task_with_review_unknown_explanation');

    const row=c.blocked.raw_tasks[0];
    const withRows=(rows)=>({...stop,status:{...stop.status,raw_tasks:rows}});
    for(const invalid of [
      withRows([]), withRows([row,c.completed.raw_task]),
      withRows([[good,...row.slice(1)]]),
      withRows([[held,'DONE_VERIFIED',1,reason,null]]),
      withRows([[held,'BLOCK',2,reason,null]]),
      withRows([[held,'BLOCK',true,reason,null]]),
      withRows([[held,'BLOCK',1,'DOCUMENT_NOT_REQUESTED',null]]),
      withRows([[held,'BLOCK',1,reason,123]]),
      {...stop,status:{...stop.status,verified_completion:'DONE_VERIFIED'}},
      {...stop,document:ready.document,document_sha256:ready.document_sha256},
      {...stop,status:{...stop.status,scope:ready.scope}}
    ])assert.equal(parseConsultation(invalid),null);
    checks.push('eleven_wrong_or_contaminated_states_refused');

    enqueue(ready);activator('Actualiser');signals(3);
    await readyNow();
    assert.equal(projectionVisible(),false);
    old();flush();assert.equal(projectionVisible(),false);
    activator('Afficher la preuve brute');
    assert.deepEqual(JSON.parse(txt(label('Projection complète reçue'))),ready.document);
    assert.equal(txt(tree).includes(held),false);
    checks.push('return_to_independent_result_requires_fresh_gesture');
  }
  assert.equal(mockReplies.length,0);
} finally {
  for(const f of cleanup.reverse())f();
  assert.deepEqual(listeners,{window:0,document:0});
  assert.equal(pendingTimers.size,0);
}
console.log(JSON.stringify({profile:'M05_R3_REVIEW_BLOCK',phase,
  node:process.version,babel:tool.babelSha256,fixture:sha(capture),checks,
  pins:Object.fromEntries(Object.entries(src).map(([k,v])=>[k,git(v)])),
  simulatedGET:rawFetches.length,bodyReads:reads.length,liveNetwork:0,device:false},null,2));"""
INJECTION = r"""const testEnv=JSON.parse(Buffer.from(process.argv.at(-2),'base64').toString('utf8'));
assert.equal(git(testEnv.blockPatch),'c8f4726601338dd93a19ae10e0ed767a6bc84e34');
if(testEnv.phase==='AFTER'||testEnv.phase==='HISTORICAL_AFTER'){
  for(const section of testEnv.blockPatch.split(/^diff --git /m).slice(1)){
    const id=/^a\/apps\/desktop\/src\/app\/shell\/(m05-consultation-(core|view)\.tsx?) b\/apps\/desktop\/src\/app\/shell\/\1\n/.exec(section);
    assert.ok(id);
    src[id[2]]=inMemoryApply(src[id[2]],section);
  }
  assert.equal(git(src.core),'054b9f76a44b96111cc266dd086c8147d6adfd72');
  assert.equal(git(src.view),'b68b7748c5675ab4ab2acecb3cb18251a8be4f3f');
}
assert.equal(git(testEnv.refreshPatch),'b007afca1fc19eff5fd39432de5dd0b5b436736e');
const summarySection=testEnv.refreshPatch.split(/^diff --git /m)[1].trimEnd()+'\n';
src.summary=inMemoryApply(src.summary,summarySection);
assert.equal(git(src.summary),'762346a31754d5ec3eea62209a8bb2a4055f6cdb');
"""
PIN = {
  "patch": "60a1e5b127a5ea461946bd933060868a1225e2b1cec7993b5a00cdae245518c1",
  "status-only": "f4e98ff0979b9add7f36a19db1ef82a03b55b704650a3f20722425f19bc8fdfe",
  "harness": "469a70581fdfff23d61d3c03ca02371d7511c9e55e086b1a66d601e4bbc51031",
  "spec": "346431da744bb1f58b056002aad8233c69e7de1d7626a1846a54a71307c5ec37",
  "refresh": "57bf676771adbd01128b45270fdca00c4bf2a3148fa5a7af2fb820b36b805551",
  "case": "c507aedf0049fef4999557930d41e173a0ea804c9ecc9e73ef39d04139e0dfae",
  "diff": "7eda59231fbdb8c90cff02d2980da6a1a509266279a134a9df7f19380a7991f4"
}


def pinned(raw, kind):
    if hashlib.sha256(raw).hexdigest() != PIN[kind]:
        raise ValueError(f"Unverified R3 replay input: {kind}")
    return raw.decode("utf-8")


def replay(phase, paths, capture):
    if phase not in {"BEFORE","AFTER","HISTORICAL_AFTER"}:
        raise ValueError("Unsupported phase")
    docs = {k:pinned(v,k) for k,v in paths.items()}
    specimen = pinned(capture, "case")
    source = docs["harness"]
    if phase!="HISTORICAL_AFTER":
        head, sep, _ = source.partition("const checks=[];")
        if not sep:
            raise ValueError("Unexpected R3 harness")
        source = head + SCENARIOS
    marker = "const executedPins="
    if source.count(marker) != 1:
        raise ValueError("Unexpected R3 compile point")
    source = source.replace(marker, INJECTION+"\n"+marker)
    payload = {"phase":phase,"capture":specimen,"blockPatch":docs["diff"],"refreshPatch":docs["refresh"]}
    inner = dict(proposal=docs["status-only"], fixture=docs["spec"], mode="green", archive=None)
    body = dict(patch=docs["patch"], fixtureRaw=json.dumps(inner, ensure_ascii=False))
    run = subprocess.run(
        ["node","--input-type=module","-e",source,"--",
         b64encode(json.dumps(payload,ensure_ascii=False).encode("utf-8")).decode("ascii"),"--source-stdin"],
        input=json.dumps(body,ensure_ascii=False).encode("utf-8"),timeout=20,
        env={"PATH":os.environ["PATH"],"LC_ALL":"C.UTF-8"})
    return run.returncode


if __name__=="__main__":
    if len(sys.argv)!=8:
        sys.exit("Provide phase, overlay, status-only patch, harness, base fixture, refresh patch, block patch")
    keys = ("patch","status-only","harness","spec","refresh","diff")
    docs = {k:Path(v).read_bytes() for k,v in zip(keys,sys.argv[2:],strict=True)}
    sys.exit(replay(sys.argv[1],docs,sys.stdin.buffer.read(4097)))
