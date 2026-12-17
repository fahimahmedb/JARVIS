#!/usr/bin/env python3
"""Read-only comparison of selected task lineage, evaluated on in-memory D04 fixtures.
Consumes a JSON object {name: exact UTF-8 data} on stdin. Does not authorize resume.
"""
import ast, base64, contextlib, hashlib, json, os, re, sqlite3, sys, types, zlib
from dataclasses import dataclass

def audit(event,args):
    if (event.startswith(('socket.','subprocess.','os.exec','os.spawn'))
        or event in {'os.system','os.remove','os.rename','os.mkdir'}
        or (event=='sqlite3.connect' and args[0]!=':memory:')
        or (event=='open' and args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC))):
        raise RuntimeError('LOCAL_MEMORY_ONLY:'+event)
sys.addaudithook(audit)

pins=dict([["historical-r4.py","2be496dd413c677ced6d882f6deb60034e359b8e"],["base-core.py","b9b480dbcf5847aefcf73803223a67473f65b57d"],["fence.patch","7ffaeccea0196a6cbf5f758a79c28c7f6f6e0874"],["two-markers.patch","957880d5ba0cbde6b8ff9d1475cdc802cad401ef"],["two-markers-postimages.json","fcf553cd1cb54489e0927b12e608686419f962ff"],["two-markers-terminal.log","801f9c249cf9bda991c20afa00ae79c98ea2725f"],["m03-vector.json","e805e5053e23449496055b76e8de6807c90b38ff"],["m06-citation.json","a6067e01cdc4959e4afbf6f784b1040941d05fd7"],["m06-cross.json","3d294dd0710a310ec2a26dbb4f314a80b453626e"]])
assert sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode and __debug__
def packed(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def h(raw): return hashlib.sha256(raw).hexdigest()
def blob(raw): return hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
def reject_duplicates(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise ValueError('DUPLICATE_JSON_KEY')
        out[k]=v
    return out
def load(raw):
    return json.loads(raw,object_pairs_hook=reject_duplicates)
packet=load(sys.stdin.read())

def byte_inputs(p):return {k:s.encode() for k,s in p.items()}
inputs=byte_inputs(packet['sources'] if sys.argv[1:]==['--reopen'] else packet)
def check_inputs():
    assert inputs.keys()==pins.keys()
    for p,g in pins.items():assert blob(inputs[p])==g,p
check_inputs()
def apply_core(src,patch):
    s=src.decode().splitlines(keepends=True)
    file=patch.decode().split('--- a/jarvis/core.py\n+++ b/jarvis/core.py\n')[1].split('--- a/',1)[0]
    only=[];i=0
    for part in file.split('@@ -')[1:]:
        hdr,body=part.split(' @@\n',1)
        patt=re.fullmatch(r'(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))?',hdr)
        assert patt
        a,n,b,m=[int(k or '1') for k in patt.groups()]
        only.extend(s[i:a-1]);i=a-1
        assert len(only)==b-1
        for line in body.splitlines(keepends=True):
            assert line[0] in ' +-'
            if line[0]!='+':
                assert s[i]==line[1:];i+=1
            if line[0]!='-':only.append(line[1:])
        assert i==a+n-1 and len(only)==b+m-1
    return ''.join(only+s[i:]).encode()
core=apply_core(inputs['base-core.py'],inputs['fence.patch'])
assert blob(core)=='3a6081115f5e616ccfd66a6b84ca446a709d7ac5'
core=apply_core(core,inputs['two-markers.patch'])
assert blob(core)==load(inputs['two-markers-postimages.json'])['jarvis/core.py']
assert inputs['two-markers-terminal.log'].endswith(b'RESULT GREEN 6 0 0 0\nEXIT 0\nPOST_PINS_OK\n')
# Read official schema and marker constants; do not activate or import runtime code.
fields={}
for node in ast.parse(core).body:
    if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name):
        k=node.targets[0].id
        if k in ('SCHEMA','_D04_BOUND','_D04_ROW_INTENT','_D04_AMBIGUOUS','_D04_CITATION_REQUIRED'):
            fields[k]=ast.literal_eval(node.value)
assert len(fields)==5
schema=fields['SCHEMA'];bound_kind=fields['_D04_BOUND'];row_marker=fields['_D04_ROW_INTENT']
vec=load(inputs['m03-vector.json']);event=vec['binding_event'];env=vec['envelope']
p,task=event['project'],event['id']
proof=load(inputs['m06-citation.json']);joined=load(inputs['m06-cross.json'])
for k in ('project','task_id','subject_commit','request_digest','objective_version','fence_sha256','envelope_sha256','generation'):
    assert joined[k]==proof[k]
assert joined['status']=='MATCHED_M04_M06_READBACK_NOT_SAME_EXECUTION'
assert proof['live_fence']=='NOT_OBSERVED' and proof['task_finish']=='NOT_EXECUTED'
assert proof['authority_granted'] is False
assert (proof['project'],proof['task_id'],proof['subject_commit'])==(p,task,env['commit'])
assert proof['envelope_sha256']==event['envelope_sha256']==h(packed(env))
assert proof['fence_sha256']==event['fence_sha256'] and proof['generation']==event['generation']
assert proof['request_digest']==h(packed(vec['request']))
assert len(proof['paths'])==len(env['sources'])==3
origin={'kind':'git-synthetic','commit':env['commit'],'manifest_blob':vec['root_task_manifest_blob'],
        'source_blob':env['sources'][2]['blob_oid'],'source_name':'brief.txt','source_sha':env['sources'][2]['sha256']}

class Unreadable(ValueError): pass
def need(test,reason):
    if not test:raise Unreadable(reason)

@contextlib.contextmanager
def db(snapshot=None,writable=False):
    with contextlib.closing(sqlite3.connect(':memory:',isolation_level=None)) as c:
        c.row_factory=sqlite3.Row
        if snapshot is None:c.executescript(schema)
        else:
            need(type(snapshot) is bytes and 0<len(snapshot)<1024*1024,'SNAPSHOT_INADMISSIBLE')
            c.deserialize(snapshot)
        c.execute('PRAGMA trusted_schema=OFF')
        c.execute('PRAGMA foreign_keys=ON')
        if not writable:c.execute('PRAGMA query_only=ON')
        yield c

def ensure(c):
    need(c.execute('PRAGMA user_version').fetchone()[0]==1,'SCHEMA_VERSION')
    need(c.execute('PRAGMA integrity_check').fetchall()[0][0]=='ok','SQLITE_INTEGRITY')
    need(c.execute('PRAGMA foreign_key_check').fetchone() is None,'SQLITE_RELATIONS')
def events(c,kind,id,detail,at):
    c.execute('INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)',(at,kind,id,packed(detail).decode()))

def snapshots():
    with db(writable=True) as c:
        c.execute('INSERT INTO projects(id) VALUES(?)',(p,))
        c.execute("""INSERT INTO tasks(id,project,op,input,source_sha,expected,label,priority,capability,status)
                     VALUES(?,?,?,?,?,?,?,?,?,?)""",
                  (task,p,'sha256','fixture-root',origin['source_sha'],packed(origin['source_sha']).decode(),
                   'D04-synthetic',1,'local','PENDING'))
        events(c,'SUBMITTED',task,{'origin':origin,'origin_sha256':h(packed(origin))},1)
        ensure(c)
        before=c.serialize()
        c.execute('BEGIN')
        c.execute("UPDATE tasks SET status='LEASED',owner=?,generation=?,attempts=1,lease_until=30,reason=? WHERE id=?",
                  (event['owner'],event['generation'],row_marker,task))
        events(c,'LEASED',task,{'owner':event['owner'],'generation':event['generation']},2)
        events(c,bound_kind,task,event,3)
        c.execute('COMMIT')
        ensure(c)
        after=c.serialize()
    return before,after

def change(old,edit):
    # Every deliberate change is on a new in-memory copy, never the source.
    with db(old,writable=True) as c:
        c.execute('BEGIN')
        edit(c)
        c.execute('COMMIT')
        ensure(c)
        return c.serialize()

def capture(c):
    t=c.execute('SELECT * FROM tasks WHERE project=? AND id=?',(p,task)).fetchone()
    project=c.execute('SELECT stopped FROM projects WHERE id=?',(p,)).fetchone()
    global_stop=c.execute('SELECT stopped FROM control WHERE id=1').fetchone()
    need(t is not None and project is not None and global_stop is not None,'TASK_SCOPE_MISSING')
    need(project[0] in (0,1) and global_stop[0] in (0,1),'STOP_STATE_INVALID')
    task_events=[];changes=[];owned=[]
    # Project/task-directed queries; only global STOP and the selected project STOP enter the digest.
    for e in c.execute("SELECT seq,at,kind,task_id,detail FROM events WHERE task_id=? OR kind IN ('STOP','RESUME') ORDER BY seq",(task,)):
        record=dict(e)
        if record['kind'] in ('STOP','RESUME'):
            detail=load(record['detail'].encode())
            need(type(detail) is dict and 'project' in detail,'STOP_EVENT_INVALID')
            if detail['project'] in (None,p):changes.append(record)
        elif record['task_id']==task:
            task_events.append(record)
            if record['kind']==bound_kind:owned.append(record['detail'].encode())
    submitted=[x for x in task_events if x['kind']=='SUBMITTED']
    need(len(submitted)==1 and load(submitted[0]['detail'].encode())==
         {'origin':origin,'origin_sha256':h(packed(origin))},'ROOT_PROVENANCE_DIFFERENT')
    receipts=[dict(x) for x in c.execute('SELECT * FROM receipts WHERE task_id=? ORDER BY generation',(task,))]
    return {'project':p,'task':dict(t),'events':task_events,'scope_stop_events':changes,
            'stop':{'global':bool(global_stop[0]),'project':bool(project[0])},'receipts':receipts},owned

@dataclass(frozen=True)
class Anchor:
    """Separate trusted fixture input. Not a signature and not created from a restored target."""
    project: str
    task_id: str
    fresh_scope_sha256: str
    citation_sha256: str|None
    global_stop: bool
    project_stop: bool

def capture_bytes(raw):
    with db(raw) as c:
        ensure(c)
        return capture(c)
def anchor(current,evidence=False):
    # Test-only capture of a separate current observation, before reading any restored copy.
    s,_=capture_bytes(current)
    return Anchor(p,task,h(packed(s)),h(inputs['m06-citation.json']) if evidence else None,
                  s['stop']['global'],s['stop']['project'])

def appraise(candidate,reference,*,external=None):
    """Compare read-only lineage, never acquire a lease or mark completion."""
    reasons=[]
    try:scope,marks=capture_bytes(candidate)
    except (ValueError,TypeError,sqlite3.Error) as e:
        return {'verdict':'BLOCK','findings':['SNAPSHOT_UNREADABLE',str(e)],'resume_authorized':False}
    t=scope['task']; marker=(t['reason']==row_marker)
    if any(scope['stop'].values()):reasons.append('PRESERVE_RESTORED_STOP')
    if reference is None:
        reasons.append('INDEPENDENT_FRESH_LINEAGE_NOT_OBSERVED')
    elif type(reference) is not Anchor or reference.project!=p or reference.task_id!=task:
        reasons.append('REFERENCE_SCOPE_MISMATCH')
    else:
        if h(packed(scope))!=reference.fresh_scope_sha256:reasons.append('HISTORY_DIFFERS_FROM_FRESH_REFERENCE')
        if reference.global_stop or reference.project_stop:reasons.append('PRESERVE_FRESH_REFERENCE_STOP')
        if reference.citation_sha256 is not None and (type(external) is not bytes or h(external)!=reference.citation_sha256):
            reasons.append('EXPECTED_CITATION_CUSTODY_UNKNOWN')
    if external is not None:
        if type(external) is not bytes or h(external)!=h(inputs['m06-citation.json']):
            reasons.append('CITATION_NOT_EXACT')
        elif not (marker or marks):
            # External issue-bundle evidence is not a new local execution receipt.
            reasons.append('EXTERNAL_BINDING_PROOF_MISSING_IN_RESTORED_HISTORY')
    if bool(marks)!=marker:reasons.append('PARTIAL_LOCAL_BINDING')
    if marks and marks!=[packed(event)]:reasons.append('BINDING_EVENT_MISMATCH')
    if t['status']=='LEASED' or t['owner'] is not None or t['lease_until'] is not None:
        reasons.append('LEASE_RECONCILIATION_REQUIRED')
    if t['status'] in {'BLOCK','UNKNOWN'}:reasons.append('PRESERVE_BLOCK_OR_UNKNOWN')
    if t['status']=='DONE_VERIFIED' or scope['receipts']:
        # No positive D04 finalizer or finished authenticated receipt exists in this fixture.
        reasons.append('NO_ADMITTED_POSITIVE_D04_COMPLETION')
    return {'verdict':'BLOCK' if reasons else 'CLEAR_LINEAGE_COMPARISON_ONLY','findings':reasons,
            'resume_authorized':False,'restored_scope_sha256':h(packed(scope)),
            'restored_stop_fields':scope['stop'],
            'local_row_marker':marker,'local_binding_events':len(marks),'d04_receipts':len(scope['receipts'])}

if sys.argv[1:]==['--reopen']:
    snap=packet['snapshot']
    aref=packet['separate_reference']
    evidence=packet['separate_citation']
    supplied=Anchor(**aref) if aref is not None else None
    decoder=zlib.decompressobj()
    object_bytes=decoder.decompress(base64.b64decode(snap,validate=True),1024*1024)
    need(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,'SNAPSHOT_TRANSPORT_INVALID')
    evidence_bytes=base64.b64decode(evidence,validate=True) if evidence is not None else None
    decision=appraise(object_bytes,supplied,external=evidence_bytes)
    print(packed(dict(decision,scope='FRESH_PROCESS_READ_ONLY_FIXTURE_REOPEN',
                      sqlite_version=sqlite3.sqlite_version,input_sha256=h(object_bytes),
                      pid=os.getpid())).decode())
    check_inputs()
    raise SystemExit(0)

before,after=snapshots()
if sys.argv[1:]==['--emit-fixtures']:
    def encode(b):return base64.b64encode(b).decode()
    print(packed({'older_snapshot':encode(zlib.compress(before)),'current_snapshot':encode(zlib.compress(after)),
                  'older_sha256':h(before),'current_sha256':h(after),'producer_pid':os.getpid(),
                  'older_reference':vars(anchor(before)),'current_reference':vars(anchor(after,True)),
                  'fixture_citation':encode(inputs['m06-citation.json'])}).decode())
    raise SystemExit(0)
assert sys.argv[1:]==[]
pref=h(before);post=h(after)
assert pref!=post and capture_bytes(before)[0]['task']['status']=='PENDING'
assert capture_bytes(after)[0]['task']['status']=='LEASED'
print('PYTHON',sys.version.split()[0],'SQLITE',sqlite3.sqlite_version,'PINS',len(pins),'CORE',blob(core),flush=True)

# Compare the actual historical R4 logic on a new-schema in-memory fixture.
# Only the loader and two isolate labels are substituted; the R4 SQL is untouched.
hist=types.ModuleType('legacy_r4')
exec(compile(inputs['historical-r4.py'],'historical-r4.py','exec'),hist.__dict__)
@contextlib.contextmanager
def memory_snapshot(label):
    with db(after if label=='source' else before) as c:
        ensure(c)
        yield c
hist.Path=lambda _:types.SimpleNamespace(samefile=lambda _:False)
hist.snapshot=memory_snapshot
legacy=hist.inspect('source','restored')
assert legacy['verdict']=='BLOCK' and legacy['resume_authorized'] is False
assert any('no such column: title' in s for s in legacy['issues'])
print('LEGACY_R4_SCHEMA_BOUNDARY',packed(legacy).decode(),flush=True)

external=inputs['m06-citation.json']
a0=anchor(before);a1=anchor(after,True)
cases=[]
def test(name,raw,ref,expect,with_proof=None,clear=False):
    result=appraise(raw,ref,external=with_proof)
    assert result['verdict']==('CLEAR_LINEAGE_COMPARISON_ONLY' if clear else 'BLOCK'),(name,result)
    assert result['resume_authorized'] is False and sorted(result['findings'])==sorted(expect),(name,result,expect)
    cases.append((name,result))
    print('CASE',name,packed(result).decode(),flush=True)
test('bounded_exact_quiescent_comparison',before,a0,[],clear=True)
test('complete_older_snapshot_loses_both_markers',before,a1,
     ['HISTORY_DIFFERS_FROM_FRESH_REFERENCE','EXTERNAL_BINDING_PROOF_MISSING_IN_RESTORED_HISTORY'],external)
test('complete_older_snapshot_even_without_external_copy',before,a1,
     ['HISTORY_DIFFERS_FROM_FRESH_REFERENCE','EXPECTED_CITATION_CUSTODY_UNKNOWN'])
test('intact_archive_with_no_independent_anchor',before,None,['INDEPENDENT_FRESH_LINEAGE_NOT_OBSERVED'])
test('identical_old_archive_with_known_later_evidence',before,a0,
     ['EXTERNAL_BINDING_PROOF_MISSING_IN_RESTORED_HISTORY'],external)
test('intact_live_lease_snapshot_is_not_resumable',after,a1,['LEASE_RECONCILIATION_REQUIRED'],external)
row_only=change(after,lambda c:c.execute('DELETE FROM events WHERE task_id=? AND kind=?',(task,bound_kind)))
event_only=change(after,lambda c:c.execute('UPDATE tasks SET reason=NULL WHERE id=?',(task,)))
for title,b in [('row_marker_only',row_only),('event_marker_only',event_only)]:
    test(title,b,a1,['HISTORY_DIFFERS_FROM_FRESH_REFERENCE','PARTIAL_LOCAL_BINDING','LEASE_RECONCILIATION_REQUIRED'],external)
duplicate=change(after,lambda c:events(c,bound_kind,task,event,4))
test('two_bind_events_cannot_reconstitute_one_bail',duplicate,a1,
     ['HISTORY_DIFFERS_FROM_FRESH_REFERENCE','BINDING_EVENT_MISMATCH','LEASE_RECONCILIATION_REQUIRED'],external)
def stop(c):
    c.execute('UPDATE projects SET stopped=1 WHERE id=?',(p,))
    events(c,'STOP',None,{'project':p},4)
stopped=change(before,stop)
test('restored_project_stop_stricter_than_reference',stopped,a0,
     ['PRESERVE_RESTORED_STOP','HISTORY_DIFFERS_FROM_FRESH_REFERENCE'])
test('old_snapshot_omits_later_project_stop',before,anchor(stopped),
     ['HISTORY_DIFFERS_FROM_FRESH_REFERENCE','PRESERVE_FRESH_REFERENCE_STOP'])
def global_stop(c):
    c.execute('UPDATE control SET stopped=1 WHERE id=1')
    events(c,'STOP',None,{'project':None},4)
globally_stopped=change(before,global_stop)
test('project_stop_is_not_same_as_global_stop',stopped,anchor(globally_stopped),
     ['PRESERVE_RESTORED_STOP','HISTORY_DIFFERS_FROM_FRESH_REFERENCE','PRESERVE_FRESH_REFERENCE_STOP'])
test('old_snapshot_omits_later_global_stop',before,anchor(globally_stopped),
     ['HISTORY_DIFFERS_FROM_FRESH_REFERENCE','PRESERVE_FRESH_REFERENCE_STOP'])
out_of_scope=Anchor('isolated-B',task,a0.fresh_scope_sha256,None,False,False)
test('reference_from_other_project_cannot_recover_this_task',before,out_of_scope,['REFERENCE_SCOPE_MISMATCH'])
def stop_resume(c):
    stop(c)
    c.execute('UPDATE projects SET stopped=0 WHERE id=?',(p,))
    events(c,'RESUME',None,{'project':p},5)
cycle=change(before,stop_resume)
test('same_stop_bit_does_not_hide_stop_history',before,anchor(cycle),['HISTORY_DIFFERS_FROM_FRESH_REFERENCE'])
def other(c):
    c.execute("INSERT INTO projects(id,stopped) VALUES('isolated-B',1)")
    events(c,'STOP',None,{'project':'isolated-B'},4)
unrelated=change(before,other)
test('other_project_does_not_change_this_lineage',unrelated,a0,[],clear=True)
def close_without_d04(c):
    c.execute("UPDATE tasks SET status='DONE_VERIFIED', owner=NULL, lease_until=NULL,reason=NULL WHERE id=?",(task,))
    c.execute('INSERT INTO receipts(task_id,generation,evidence,created) VALUES(?,?,?,?)',
              (task,event['generation'],'{"fixture_only":true}',4))
stale_close=change(after,close_without_d04)
test('matching_unqualified_local_receipt_is_not_d04_completion',stale_close,anchor(stale_close),
     ['PARTIAL_LOCAL_BINDING','NO_ADMITTED_POSITIVE_D04_COMPLETION'])
test('external_citation_bytes_changed',after,a1,['EXPECTED_CITATION_CUSTODY_UNKNOWN','CITATION_NOT_EXACT',
                                                'LEASE_RECONCILIATION_REQUIRED'],external.replace(b'alpha',b'bravo',1))
assert h(before)==pref and h(after)==post
assert len(cases)==18 and all(not row['resume_authorized'] for _,row in cases)
check_inputs()
print('RESULT',packed({'cases':len(cases),'old_full_snapshot_integrity_ok':True,
  'old_scope_markers_absent':not capture_bytes(before)[1],
  'restoration_lineage_adapter_only':True,'legacy_r4_same_schema':False,'resume_authorized':False,
  'sqlite_snapshots_never_written_to_disk':True,'R09':'PARK','C2':'STOP/NON_EXECUTED'}).decode())
