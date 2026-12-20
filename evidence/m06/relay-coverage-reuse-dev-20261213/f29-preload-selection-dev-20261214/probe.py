import hashlib, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
PINS = {'native.py':'095ca082c97ad5e8ade07e90ca4433f73557fe44','candidate.md':'486d74b7c5712d8c886bd9a8dfe87f3d5599a795'}
for file, expected in PINS.items():
    data = (ROOT/file).read_bytes()
    assert hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest() == expected
candidate = (ROOT/'candidate.md').read_text()
name = 'm06-receipt-verification'
alias = 'dev/'+name
state = {'off':False,'disabled':set()}
reads, renders, forbidden = [], [], []
def audit(event, args):
    if event.startswith(('socket.','subprocess.','os.exec','os.spawn','os.system')):
        forbidden.append(event)
        raise RuntimeError(event)
sys.addaudithook(audit)
def load(identifier, task_id=None):
    reads.append((identifier,task_id))
    if identifier not in (name,alias): return None
    # Synthetic mapping: two identifiers return exactly the same resolved payload.
    return ({'content':candidate}, ROOT, name)
def render(loaded, note, task_id):
    renders.append((loaded[2],task_id))
    return note+'\n\n'+loaded[0]['content']
ns = {'_skills_off':lambda:state['off'], '_disabled_skill_names':lambda:state['disabled'], '_missing_skill_label':lambda x:x, '_load_skill_payload':load, '_render_skill_block':render}
exec(compile((ROOT/'native.py').read_bytes(), 'native.py','exec'),ns)
build=ns['build_preloaded_skills_prompt']
def test(label, ids, expected, reads_expected, loaded_expected, missing_expected, exclude=None, off=False, disabled=()):
    reads.clear(); renders.clear(); state.update(off=off,disabled=set(disabled))
    prompt,loaded,missing = build(ids,task_id='fixture',excluded_loaded_names=exclude)
    assert len(renders)==expected and len(reads)==reads_expected, (label,reads,renders)
    assert prompt.count(candidate)==expected, (label,prompt)
    assert loaded==loaded_expected and missing==missing_expected, (label,loaded,missing)
    print(f'{label}: blocks={expected} reads={len(reads)} rendered_bytes={len(prompt.encode())} candidate_bytes={len(candidate.encode())*expected} loaded={len(loaded)} missing={len(missing)}')
    return prompt
print(f'pid={os.getpid()} python={sys.version.split()[0]} pins={len(PINS)}/{len(PINS)}')
assert test('baseline',[],0,0,[],[]) == ''
one=test('single',[name],1,1,[name],[])
assert test('repeat_identifier',[name,name],1,1,[name],[])==one
assert test('trim_identifier',[' '+name+' ',name],1,1,[name],[])==one
two=test('alias_collision_conditional',[name,alias],2,2,[name,name],[])
assert two==one+'\n\n'+one
assert test('one_exact_identifier_reuse',[name],1,1,[name],[])==one
assert test('excluded_preloaded_canonical',[name,alias],0,2,[name,name],[],exclude={name})==''
assert test('operator_disabled',[name,alias],0,2,[],[name,alias],disabled={name})==''
assert test('missing',['missing-fixture'],0,1,[],['missing-fixture'])==''
assert test('skills_off',[name,alias],0,0,[],[name,alias],off=True)==''
assert not forbidden
print('PASS_SCOPE_M06_F29_NATIVE_PRELOAD_BLOCK_SELECTION_DEV_ONLY=10/10; conditional alias witness; no real resolver, renderer, telemetry, runtime or model; forbidden_attempts=0')
