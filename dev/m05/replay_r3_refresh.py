"""Replay the R3 disclosure case using the pinned, already-installed Babel.

Explicit DEV use only: no browser or network. Requires overlay, harness,
historical component fixture and patch as local paths, synthetic case on stdin.
"""
from base64 import b64encode
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


SCENARIOS = r"""// Refresh presentation with a fixture from two actually distinct attempts.
assert.equal(tool.playwrightPackage, '1.62.1');
assert.equal(tool.babelSha256, '01511e45db7646e2a12890de8d7866caa0754c8799db6407a6345236f4bed0c4');
const {capture, phase} = JSON.parse(Buffer.from(process.argv.at(-2),'base64').toString('utf8'));
assert.ok(phase === 'BEFORE' || phase === 'AFTER');
const samples = JSON.parse(capture);
assert.equal(samples.case, 'SYNTHETIC_R3_TWO_CYCLES_ONLY');
assert.deepEqual(Object.keys(samples.document).sort(), ['document','document_sha256']);
assert.equal(samples.document.document.path, 'docs/a.txt');
assert.equal(samples.document.document.commit,'98c75a6fc237ce70d589f29ca2c8e6904d03697b');
assert.equal(samples.document.document_sha256,'978b121f737a056f5ec31de0e59815d2c53b088db35b3d56267af9fc21ee41d3');
assert.equal(samples.attempts.length,2);
for(const k of ['attempt_id','review_sha256']){
  for(const a of samples.attempts)assert.match(a[k],/^[0-9a-f]{64}$/);
  assert.notEqual(samples.attempts[0][k],samples.attempts[1][k]);
}
const scope = ['fixture-only','alpha','same-document-check'];
const snapshots = samples.attempts.map((_,i)=>({scope,...samples.document,environment:'SYNTHETIC_DEV_ONLY',
  status:{source:'PINNED_CLOSED_DEV',scope,source_sha256:sha('fixture-only-R3'),
    captured_at:150,observed_at:151+i,freshness:'UNKNOWN',fleet_sentinel:'ABSENT_OBSERVED',
    profile_sentinel:'ABSENT_OBSERVED',raw_tasks:[],execution:'UNKNOWN',stop_barrier:'UNKNOWN',
    quiescence:'UNKNOWN',verified_completion:'UNKNOWN'},
  execution:'UNKNOWN',verified_completion:'UNKNOWN'}));
const ready=()=>waitFor(()=>!!orNull(e=>e.props['aria-label']==='Synthèse documentaire'));
function summary(){
  assert.match(txt(label('Synthèse documentaire')),/docs\/a\.txt/);
  assert.match(txt(label('Synthèse documentaire')),/Résultat métier : UNKNOWN/);
  assert.ok(txt(label('Preuve documentaire')).includes(samples.document.document_sha256));
}
function detail(){
  assert.deepEqual(JSON.parse(txt(label('Projection complète reçue'))),samples.document.document);
}
const checks=[];
let reopened;
try{
  enqueue(snapshots[0]);mountConsultation();await ready();signals(1);summary();
  const old=button('Afficher la preuve brute').props.onClick;
  old();flush();detail();
  const resolve=enqueue(snapshots[1],200,true);
  activator('Actualiser');signals(2);assert.equal(projectionVisible(),false);
  old();flush();assert.equal(projectionVisible(),false);
  resolve();await ready();summary();
  reopened=projectionVisible();
  assert.equal(reopened,phase==='BEFORE',
    phase==='BEFORE'?'historical reopening no longer present':'attempt 2 inherits old detail');
  checks.push('different_review_same_raw_projection_'+(reopened?'reopened':'stayed_closed'));
  if(phase==='AFTER'){
    old();flush();assert.equal(projectionVisible(),false);
    activator('Afficher la preuve brute');detail();
    checks.push('requires_fresh_explicit_gesture');
    enqueue(snapshots[1]);activator('Actualiser');await ready();signals(3);summary();
    assert.equal(projectionVisible(),false);
    checks.push('identical_repeat_keeps_summary_but_not_raw_detail');
    // Advance the actual scheduled recheck without a wall-time wait. The
    // controlled harness has one timed 8 s callback after a ready status.
    activator('Afficher la preuve brute');
    const due = [...timerCallbacks.entries()];
    assert.equal(due.length,1);
    assert.equal(due[0][1].ms,8000);
    enqueue(snapshots[1]);cancel(due[0][0]);due[0][1].fn();flush();
    signals(4);assert.equal(projectionVisible(),false);
    await ready();summary();assert.equal(projectionVisible(),false);
    checks.push('eight_second_recheck_does_not_restore_raw_detail');
    // A previous response may still resolve after cancellation. It must not
    // restore anything even when subsequent auth refuses the exact document.
    activator('Afficher la preuve brute');const delayed=enqueue(snapshots[0],200,true);
    activator('Actualiser');signals(5);assert.equal(projectionVisible(),false);
    enqueue(null,401);activator('Actualiser');signals(6);
    await waitFor(()=>rawFetches.at(-1).opts.signal.aborted);
    assert.equal(rawFetches[4].opts.signal.aborted,true);
    delayed();await settle();
    assert.equal(projectionVisible(),false);
    assert.equal(orNull(e=>e.props['aria-label']==='Synthèse documentaire'),null);
    assert.equal(reads.length,4);
    checks.push('stale_200_and_401_do_not_render_or_retry');
  }
  assert.equal(mockReplies.length,0);
} finally {
  for(const f of cleanup.reverse())f();
  assert.deepEqual(listeners,{window:0,document:0});
  assert.equal(pendingTimers.size,0);
  assert.equal(timerCallbacks.size,0);
}
console.log(JSON.stringify({version:'R3-DISCLOSURE-ONLY/1',phase,
  node:process.version,babel:tool.babelSha256,summary:git(src.summary),checks,
  distinctControllerAttempts:2,attemptPin:sha(capture),rawWire:samples.document.document_sha256,
  automaticReopenAfterRefresh:reopened,simulatedGET:rawFetches.length,bodyReads:reads.length,
  network:0,nativeRenderer:false,device:false},null,2));"""
INJECTION = r"""const p = JSON.parse(Buffer.from(process.argv.at(-2),'base64').toString('utf8'));
assert.ok(p.phase==='BEFORE'||p.phase==='AFTER');
if(p.phase==='AFTER'){
  assert.equal(git(src.summary), '920e255b6fe025a6c6880050775bdf6d9957e330');
  assert.equal(src.summary.split(p.old).length,2);
  src.summary=src.summary.replace(p.old,p.proposed);
  assert.equal(git(src.summary),'762346a31754d5ec3eea62209a8bb2a4055f6cdb');
}
"""
OLD_CLOCK = """const pendingTimers=new Set();
function later(fn,ms){const id=setTimeout(()=>{pendingTimers.delete(id);fn();},ms);pendingTimers.add(id);return id;}
function cancel(id){pendingTimers.delete(id);clearTimeout(id);}"""
OBSERVED_CLOCK = """const pendingTimers=new Set(),timerCallbacks=new Map();
function later(fn,ms){const id=setTimeout(()=>{timerCallbacks.delete(id);pendingTimers.delete(id);fn();},ms);pendingTimers.add(id);timerCallbacks.set(id,{fn,ms});return id;}
function cancel(id){timerCallbacks.delete(id);pendingTimers.delete(id);clearTimeout(id);}"""
PINS = {
    "overlay": "60a1e5b127a5ea461946bd933060868a1225e2b1cec7993b5a00cdae245518c1",
    "harness": "5b989d13b5105657c06f876aa41047420e7799b527e50e2c7d4750812b0c4f89",
    "component": "0b4fd94639f544af97306ebeccfeaba47dacf323f0491ca530b1691eac853644",
    "patch": "57bf676771adbd01128b45270fdca00c4bf2a3148fa5a7af2fb820b36b805551",
    "wire": "978b121f737a056f5ec31de0e59815d2c53b088db35b3d56267af9fc21ee41d3",
}


def pinned(data, expected):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("R3 input does not match the selected source")
    return data.decode("utf-8")


def exactly_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("R3 source changed")
    return source.replace(old, new)


def example_case(raw):
    obj = json.loads(raw)
    if type(obj) is not dict or set(obj) != {"case", "document", "attempts"}:
        raise ValueError("R3 fixture shape")
    if obj["case"] != "SYNTHETIC_R3_TWO_CYCLES_ONLY" or set(obj["document"]) != {"document", "document_sha256"}:
        raise ValueError("R3 fixture shape")
    wire = json.dumps(obj["document"]["document"], ensure_ascii=False, separators=(",", ":")).encode()
    pinned(wire, PINS["wire"])
    if obj["document"]["document_sha256"] != PINS["wire"]:
        raise ValueError("R3 fixture wire changed")
    attempts = obj["attempts"]
    if (type(attempts) is not list or len(attempts) != 2 or
            not all(type(a) is dict and set(a) == {"attempt_id", "review_sha256"} and
                    all(isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v) for v in a.values())
                    for a in attempts)
            or any(attempts[0][k] == attempts[1][k] for k in attempts[0])):
        raise ValueError("Two distinct synthetic attempts are required")
    # Canonical representation for this fixture preserves the verified wire.
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def replay(phase, overlay, harness, fixture, patch, capture):
    if phase not in ("BEFORE", "AFTER", "HISTORICAL_AFTER"):
        raise ValueError("R3 replay phase")
    patch = pinned(patch, PINS["patch"])
    summary_hunk = patch.split("\n@@ ", 1)[1].split("\ndiff --git ", 1)[0].splitlines(keepends=True)
    old = "".join(s[1:] for s in summary_hunk[1:] if s.startswith("-")).removesuffix("\n")
    proposed = "".join(s[1:] for s in summary_hunk[1:] if s.startswith("+")).removesuffix("\n")
    historical = phase == "HISTORICAL_AFTER"
    source = pinned(harness, PINS["harness"])
    if not historical:
        source = source.split("const terminal=[];", 1)[0]
        source = exactly_once(source, OLD_CLOCK, OBSERVED_CLOCK)
    source = exactly_once(source, "const transformed={};", INJECTION + "\nconst transformed={};")
    if not historical:
        source += SCENARIOS
    body = dict(patch=pinned(overlay, PINS["overlay"]),
                fixtureRaw=pinned(fixture, PINS["component"]))
    transport = {"phase": "AFTER" if historical else phase, "capture": example_case(capture),
                 "old": old, "proposed": proposed}
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", source, "--",
         b64encode(json.dumps(transport).encode("utf-8")).decode("ascii"), "--source-stdin"],
        input=json.dumps(body, ensure_ascii=False).encode("utf-8"), timeout=20,
        env={"PATH": os.environ["PATH"], "LC_ALL": "C.UTF-8"})
    return proc.returncode


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit("Provide phase, pinned overlay, harness, component fixture and patch")
    sys.exit(replay(sys.argv[1], *(Path(p).read_bytes() for p in sys.argv[2:]), sys.stdin.buffer.read(4097)))
