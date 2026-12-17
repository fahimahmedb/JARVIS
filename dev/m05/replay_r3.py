"""Replay the three pinned, non-sensitive synthetic pairs in the offline R3 test harness.

Inputs: local copies of overlay-input.patch, component-witness.mjs and
component-fixture.json, exactly as identified in R3.md; --fixture JSON on stdin.
No browser; the playbook reuses only the already-installed Babel transformer.
"""
from base64 import b64encode
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


SCENARIOS = r"""// Append to the pinned, unmodified R3 component harness before its old scenarios.
// Each request below is an in-memory test double, not a call to a server.
assert.equal(tool.playwrightPackage, '1.62.1');
assert.equal(tool.babelSha256, '01511e45db7646e2a12890de8d7866caa0754c8799db6407a6345236f4bed0c4');
const capture = Buffer.from(process.argv.at(-2),'base64').toString('utf8');
assert.equal(sha(capture), 'd4617a00dc156936ef165acd36370379d89e3ea68558a0987f6a07708bac2c71');
const derived = JSON.parse(capture);
assert.equal(derived.fixture_review, 'ed073d3816ec97456f2ce42a2c6ce882c0a8d804a24ade991d6c619d0ce05682');
assert.equal(derived.raw_task[1], 'LEASED');
const scope = ['fixture-only', derived.project, 'offline-comparison'];
// Timestamp, sentinel and outer delivery identity are test doubles. The
// three real document fields come from the already exercised Git/SQLite test.
const status = { source:'PINNED_CLOSED_DEV', scope, source_sha256:sha(capture),
  captured_at:150, observed_at:151, freshness:'UNKNOWN', fleet_sentinel:'ABSENT_OBSERVED',
  profile_sentinel:'ABSENT_OBSERVED', raw_tasks:[derived.raw_task], execution:'UNKNOWN',
  stop_barrier:'UNKNOWN', quiescence:'UNKNOWN', verified_completion:'UNKNOWN' };
const snapshots = derived.pairs.map(pair => ({scope,status,...pair,environment:'SYNTHETIC_DEV_ONLY',
  execution:'UNKNOWN',verified_completion:'UNKNOWN'}));
const paths = ['docs/a.txt', 'evidence/b.txt', 'brief.txt'];
const expected = [[['proof',1],['alpha',1],['gamma',0],['delta',0]],
                  [['proof',1],['alpha',1]], [['proof',1],['gamma',1],['delta',0]]];
const ready = async () => await waitFor(() => !!orNull(e => e.props['aria-label']==='Synthèse documentaire'));
const shown = [];
assert.deepEqual(snapshots.map(x=>x.document.path), paths);
assert.equal(snapshots[0].document.source_blob,snapshots[1].document.source_blob);
try {
  let oldAction;
  for (const [i,s] of snapshots.entries()) {
    assert.deepEqual(Object.keys(derived.pairs[i]).sort(),['document','document_sha256']);
    enqueue(s);
    if (!i) mountConsultation();
    else {
      activator('Actualiser');
      assert.equal(projectionVisible(),false);
    }
    await ready();
    signals(i+1);
    const summary = txt(label('Synthèse documentaire'));
    assert.match(summary,/Résultat métier : UNKNOWN/);
    assert.ok(summary.includes(paths[i]));
    for (const p of paths.filter(p=>p!==paths[i])) assert.ok(!txt(tree).includes(p));
    assert.ok(txt(label('Preuve documentaire')).includes(s.document_sha256));
    assert.match(txt(label('Tâches')),/LEASED.*achèvement vérifié : UNKNOWN/);
    const lines = [...all(label('Synthèse documentaire'))].filter(n=>n.type==='li').map(txt);
    assert.equal(lines.length,expected[i].length);
    for(const [j,[q,count]] of expected[i].entries())
      assert.ok(lines[j].startsWith(q+count+' ligne(s) correspondante(s)'));
    assert.equal(projectionVisible(),false);
    if(oldAction) { oldAction();flush();assert.equal(projectionVisible(),false); }
    oldAction = button('Afficher la preuve brute').props.onClick;
    activator('Afficher la preuve brute');
    assert.deepEqual(JSON.parse(txt(label('Projection complète reçue'))),s.document);
    assert.equal(txt(tree).includes(derived.fixture_review),false);
    shown.push({path:paths[i],wire:s.document_sha256,counts:expected[i].map(([,n])=>n)});
  }
  // An outstanding successful response must not reopen the withdrawn card.
  const delayed = enqueue(snapshots[0],200,true);
  activator('Actualiser');signals(4);assert.equal(projectionVisible(),false);
  emit(window,'pagehide');
  assert.equal(rawFetches[3].opts.signal.aborted,true);
  enqueue(null,403);emit(window,'pageshow');signals(5);
  await waitFor(()=>rawFetches[4].opts.signal.aborted);
  delayed();await settle();
  assert.equal(projectionVisible(),false);
  assert.match(statusText(),/Source indisponible.*UNKNOWN/);
  assert.equal(orNull(e=>e.props['aria-label']==='Synthèse documentaire'),null);
  for (const p of paths) assert.ok(!txt(tree).includes(p));
  assert.deepEqual(reads,[200,200,200]);
  assert.equal(mockReplies.length,0);
} finally {
  for (const f of cleanup.reverse()) f();
  assert.deepEqual(listeners,{window:0,document:0});
  assert.equal(pendingTimers.size,0);
}
console.log(JSON.stringify({profile:'M05-R3-COMPARE-OFFLINE/1',node:process.version,tool,pins,
  fixture:sha(capture),subject:derived.fixture_review,shown,
  simulatedGET:rawFetches.length,bodyReads:reads.length,oldHandlersIgnored:true,
  lateSuccessAfterRefusalHidden:true,network:0,realReact:false,realDOM:false,device:false},null,2));"""


def pinned(data, expected):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("R3 fixture or source changed")
    return data.decode("utf-8")


def replay(overlay, harness, fixture, capture):
    # Pass only this exact, wholly fictitious fixture to the test process.
    pinned(capture, "d4617a00dc156936ef165acd36370379d89e3ea68558a0987f6a07708bac2c71")
    prefix = harness.partition(b"const terminal=[];")[0]
    source = pinned(prefix, "3faa72314dbd511e3d885d55cb6a7ea5c970fe18a89290ae12c898a086b22e97")
    body = dict(patch=pinned(overlay, "60a1e5b127a5ea461946bd933060868a1225e2b1cec7993b5a00cdae245518c1"),
                fixtureRaw=pinned(fixture, "0b4fd94639f544af97306ebeccfeaba47dacf323f0491ca530b1691eac853644"))
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", source + SCENARIOS, "--",
         b64encode(capture).decode("ascii"), "--source-stdin"],
        input=json.dumps(body, ensure_ascii=False).encode("utf-8"), timeout=20,
        env={"PATH": os.environ["PATH"], "LC_ALL": "C.UTF-8"})
    return proc.returncode


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("Provide pinned overlay, harness and test component fixture paths")
    sys.exit(replay(*(Path(p).read_bytes() for p in sys.argv[1:]), sys.stdin.buffer.read(3674)))
