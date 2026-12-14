"""M06 DEV: post-PR50 owner pilot pin drift, full local CLI on synthetic Git."""
import ast, hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent
PILOT = ROOT/'tools/m06_l10_owner_pilot.py'
OLD = '922502559bf84ffdd2d12ec83d9a3c70bf92aa77'
NEW = 'ff02e85e5a31fa1a745534847d226f83f6323fda'
PAIRS = ((b'd2082b3e6d81836a878d6eea5275d28a628ce542', b'74fe8113f3512d58450d3342d33ed8cdaebd8d56'), (b'457b1c8c70240cc6608a1c1221e63dd31f8b8165', b'c6dad37397d7aa2853b3b05822baff6bb5d619f8'))
def blob(data): return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
raw = PILOT.read_bytes(); assert blob(raw) == NEW
old = raw
for a,b in PAIRS:
    assert old.count(b)==1; old=old.replace(b,a)
assert blob(old)==OLD
node=next(n for n in ast.parse(raw).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='PINS' for t in n.targets))
# PINS includes concatenations of fixed strings, evaluate only this expression with fixed NATIVE.
pins=eval(compile(ast.Expression(node.value),'pins','eval'),{'__builtins__':{}},{'NATIVE':'deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/'})
assert len(pins)==10
for rel,expected in pins.items(): assert blob((ROOT/rel).read_bytes())==expected,rel
print(f'PID={os.getpid()} PYTHON={sys.version.split()[0]} PINS={len(pins)}/{len(pins)} PILOT={blob(raw)} BASELINE={blob(old)}',flush=True)
with tempfile.TemporaryDirectory(prefix='m06-cli-regression-') as tmp:
    base=Path(tmp); home=base/'home'; home.mkdir(mode=0o700); work=base/'tmp';work.mkdir(mode=0o700)
    env={'PATH':os.defpath,'HOME':str(home),'TMPDIR':str(work),'LC_ALL':'C.UTF-8'}
    def run(*args, flags=('-I','-B')):
        return subprocess.run([sys.executable,*flags,str(PILOT),*args],cwd=ROOT,env=env,capture_output=True,timeout=30)
    try:
        PILOT.write_bytes(old)
        r=run('--search','snapshot');assert r.returncode==1 and not r.stdout and r.stderr==b'PILOT_BLOCK: COMPONENT_DRIFT jarvis/memory.py\n',r
        print('RED original exit=1 COMPONENT_DRIFT jarvis/memory.py',flush=True)
        PILOT.write_bytes(old.replace(*PAIRS[0]))
        r=run('--search','snapshot');assert r.returncode==1 and not r.stdout and r.stderr==b'PILOT_BLOCK: COMPONENT_DRIFT tools/m06_l10_receipt_dev.py\n',r
        print('RED partial exit=1 COMPONENT_DRIFT tools/m06_l10_receipt_dev.py',flush=True)
    finally: PILOT.write_bytes(raw)
    def check(label,args,rc,status,extra=lambda v:True):
        r=run(*args);assert r.returncode==rc and not r.stderr,(label,r)
        v=json.loads(r.stdout);assert v['pilot']=='synthetic-only' and v['result']==status and v['authority_granted'] is False,(label,v)
        if rc in (0,3): assert v['claim_status']=='UNKNOWN' and len(v['commit'])==40 and len(v['blob'])==40
        assert extra(v),(label,v)
        print(f'PASS {label} exit={rc} result={status}',flush=True)
    check('search_hit',('--search','snapshot'),0,'BOUND_TEXT_ONLY',lambda v:v['matching_lines']==2 and v['matches'][1]['excerpt'].startswith('NOTE: not '))
    check('search_absent',('--search','no-such-literal'),3,'NO_MATCH',lambda v:v['matching_lines']==0 and v['matches']==[])
    check('maintenance_current',(),0,'BOUND_TEXT_ONLY',lambda v:v['context']=='DECISION: snapshot transfer rejected' and v['line']==1)
    check('training_negation',('--family','training','--case','negation'),0,'BOUND_TEXT_ONLY',lambda v:v['context']=='NOTE: not reference calculation verified' and v['line']==2)
    check('stale_quote',('--case','stale'),2,'REFUSED',lambda v:v['reason']=='CANONICAL_HEAD_DRIFT')
    check('foreign_search',('--case','cross-project','--search','snapshot'),2,'REFUSED',lambda v:v['reason']=='DOCUMENT_PROJECT_NOT_GRANTED')
    check('invalid_search',('--search',''),2,'REFUSED',lambda v:v['reason']=='DOCUMENT_SEARCH_INVALID')
    check('ambiguous_literal',('--quote','snapshot'),2,'REFUSED',lambda v:v['reason']=='QUOTE_NOT_EXACT_OR_AMBIGUOUS')
    check('multiline_quote',('--quote','snapshot\ntransfer'),2,'REFUSED',lambda v:v['reason']=='ONE_LINE_QUOTE_REQUIRED')
    # Same-size drift and mandatory isolated interpreter remain fail-closed.
    dep=ROOT/'tools/m06_l10_receipt_dev.py';original=dep.read_bytes()
    try:
        dep.write_bytes(original[:-1]+bytes([original[-1]^1]))
        r=run('--search','snapshot');assert r.returncode==1 and not r.stdout and r.stderr==b'PILOT_BLOCK: COMPONENT_DRIFT tools/m06_l10_receipt_dev.py\n'
        print('PASS same_size_tamper exit=1',flush=True)
    finally:dep.write_bytes(original)
    r=run('--search','snapshot',flags=('-B',));assert r.returncode==1 and not r.stdout and b'Python 3.11+ POSIX, -I and no optimization required' in r.stderr
    print('PASS nonisolated exit=1',flush=True)
    r=run('--search','snapshot',flags=('-I','-B','-O'));assert r.returncode==1 and not r.stdout and b'Python 3.11+ POSIX, -I and no optimization required' in r.stderr
    print('PASS optimized exit=1',flush=True)
    # Rerun historical frozen suite ONLY because its full dependency versions changed.
    code='import sys,runpy;sys.path[:0]=[sys.argv[1],sys.argv[1]+"/deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts"];runpy.run_path(sys.argv[1]+"/tools/m06_l10_receipt_dev_test.py",run_name="__main__")'
    r=subprocess.run([sys.executable,'-I','-B','-c',code,str(ROOT)],cwd=ROOT,env=env,capture_output=True,timeout=30)
    print(r.stdout.decode(),end='',flush=True);assert r.returncode==0 and not r.stderr and b'PASS_L10_RECEIPT_COMPOSITION_DEV=18/18' in r.stdout,r
    assert not list(work.iterdir())
    print('PASS GREEN 12/12 CLI and 18/18 receipt regression; 2 historical RED; own CLI fixtures cleaned',flush=True)
for rel,expected in pins.items(): assert blob((ROOT/rel).read_bytes())==expected
assert blob(PILOT.read_bytes())==NEW
assert not base.exists()
print('PASS_SCOPE_M06_OWNER_PILOT_REPIN_DEV_ONLY',flush=True)
