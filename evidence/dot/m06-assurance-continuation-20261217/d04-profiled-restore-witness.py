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

pins=dict([["historical-r4.py","2be496dd413c677ced6d882f6deb60034e359b8e"],["base-core.py","b9b480dbcf5847aefcf73803223a67473f65b57d"],["fence.patch","7ffaeccea0196a6cbf5f758a79c28c7f6f6e0874"],["two-markers.patch","957880d5ba0cbde6b8ff9d1475cdc802cad401ef"],["two-markers-postimages.json","fcf553cd1cb54489e0927b12e608686419f962ff"],["two-markers-terminal.log","801f9c249cf9bda991c20afa00ae79c98ea2725f"],["m03-vector.json","e805e5053e23449496055b76e8de6807c90b38ff"],["m06-citation.json","a6067e01cdc4959e4afbf6f784b1040941d05fd7"],["m06-cross.json","3d294dd0710a310ec2a26dbb4f314a80b453626e"],["archived-profiled-compatibility.json","3dc109c60b23243b169597583009a7438f082003"],["archived-profiled-handoff.json","cfe0d168d7906445c84f1992b338e2624d3d45fb"],["m06-profiled-citation.json","afa78a118512a0292fd1053af5004e9e2416ab28"]])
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

def appraise(candidate,reference,*,external=None,expected_bind,expected_citation):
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
        if type(external) is not bytes or h(external)!=h(expected_citation):
            reasons.append('CITATION_NOT_EXACT')
        elif not (marker or marks):
            # External issue-bundle evidence is not a new local execution receipt.
            reasons.append('EXTERNAL_BINDING_PROOF_MISSING_IN_RESTORED_HISTORY')
    if bool(marks)!=marker:reasons.append('PARTIAL_LOCAL_BINDING')
    if marks and marks!=[packed(expected_bind)]:reasons.append('BINDING_EVENT_MISMATCH')
    if marks==[packed(expected_bind)] and t['status']=='LEASED' and (t['generation'],t['owner'])!=(
             expected_bind['generation'],expected_bind['owner']):
        reasons.append('BINDING_IS_NOT_CURRENT_LEASE')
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

assert sys.argv[1:]==[]
published=load(inputs['archived-profiled-compatibility.json'])
handoff=load(inputs['archived-profiled-handoff.json'])
advice=load(inputs['m06-profiled-citation.json'])
prof=h(inputs['archived-profiled-compatibility.json'])
assert prof==handoff['profile_sha256']==advice['profile_sha256']
assert advice['current_live_fence']=='NOT_OBSERVED' and advice['task_finish']=='NOT_EXECUTED'
assert advice['authority_granted'] is False
assert advice['profiled_handoff_blob']==blob(inputs['archived-profiled-handoff.json'])
assert advice['profiled_handoff_sha256']==h(inputs['archived-profiled-handoff.json'])
assert advice['fence_sha256']==proof['fence_sha256']==event['fence_sha256']
assert advice['subject_commit']==proof['subject_commit']==env['commit']
assert advice['generation']==proof['generation']==event['generation']
assert advice['request_digest']==proof['request_digest']==env['request_digest']
assert advice['envelope_sha256']==proof['envelope_sha256']==event['envelope_sha256']
qplan={'status':'QUERY_PLAN_COMPATIBLE_ONLY','profile_sha256':prof,'request_digest':env['request_digest'],
       'envelope_sha256':event['envelope_sha256'],'project':p,'task_id':task,'commit':env['commit'],
       'objective_version':env['objective_version'],'sources':env['sources'],'authority_granted':False}
ordered=[];search=[];counts=[]
for declared,observed in zip(env['sources'],handoff['sources'],strict=True):
    assert (declared['path'],declared['blob_oid'])==(observed['path'],observed['blob'])
    assert len(declared['queries'])<=published['max_queries_per_source']
    cnt=observed['pages'];assert type(cnt) is int and cnt>0
    look=bool(declared['queries'])
    counts.append({'path':declared['path'],'blob_oid':declared['blob_oid'],'pages':cnt,
                   'search_observations':int(look),'search_status':'PLANNED' if look else 'NOT_REQUESTED'})
    ordered.extend({'path':declared['path'],'index':i} for i in range(cnt))
    if look:search.append({'path':declared['path'],'find_many':declared['queries']})
ordered+=search
assert ordered==handoff['observations'] and len(ordered)==handoff['observed_read_count']==8
assert h(packed(ordered))==advice['observations_sha256']
expected_compatibility={'status':'FIXTURE_PLAN_WITHIN_M04_BUDGET_NOT_ADMITTED','plan_sha256':h(packed(qplan)),
                        'profile_sha256':prof,'counts_by_path':counts,'observations':len(ordered),
                        'limit':published['max_observations'],'authority_granted':False,
                        'task_finish':'NOT_EXECUTED','envelope_sha256':event['envelope_sha256']}
compath=h(packed(expected_compatibility))
profiled_fence=h(packed({'fence_sha256':event['fence_sha256'],'compatibility_sha256':compath}))
assert compath==advice['compatibility_sha256']==handoff['compatibility_sha256']
assert profiled_fence==advice['profiled_fence_sha256']==handoff['profiled_fence_sha256']
assert [x['citation_sha256'] for x in advice['paths']]==[x['citation_sha256'] for x in proof['paths']]
profile_event=event|{'compatibility':expected_compatibility,'compatibility_sha256':compath,'profiled_fence_sha256':profiled_fence}
def change_bind(c,value):
    updated=c.execute('UPDATE events SET detail=? WHERE task_id=? AND kind=?',(packed(value).decode(),task,bound_kind))
    assert updated.rowcount==1
before,unprofiled=snapshots()
current=change(unprofiled,lambda c:change_bind(c,profile_event))
erroneous=change(unprofiled,lambda c:change_bind(c,profile_event|{'compatibility_sha256':'0'*64}))
full,_=capture_bytes(current)
old,_=capture_bytes(unprofiled)
assert full['task']==old['task'] and len(full['events'])==len(old['events'])
assert full['events'][:-1]==old['events'][:-1] and full['events'][-1]['kind']==old['events'][-1]['kind']==bound_kind
assert h(packed(full))!=h(packed(old)) and current!=unprofiled
right=inputs['m06-profiled-citation.json']
left=inputs['m06-citation.json']
fresh=Anchor(p,task,h(packed(full)),h(right),False,False)
print('PYTHON',sys.version.split()[0],'SQLITE',sqlite3.sqlite_version,'PINS',len(pins),'LEGACY_AND_PROFILED_SAME_ROOT_LEASE',flush=True)
cases=0
def test(name,snap,ref,witness,f):
    global cases
    r=appraise(snap,ref,external=witness,expected_bind=profile_event,expected_citation=right)
    assert r['verdict']=='BLOCK' and r['resume_authorized'] is False and r['findings']==f,(name,r,f)
    cases+=1
    print('CASE',name,packed(r).decode(),flush=True)
test('intact_legacy_two_markers_not_current_profile',unprofiled,fresh,right,
     ['HISTORY_DIFFERS_FROM_FRESH_REFERENCE','BINDING_EVENT_MISMATCH','LEASE_RECONCILIATION_REQUIRED'])
test('before_either_mark_with_new_profile_archived',before,fresh,right,
     ['HISTORY_DIFFERS_FROM_FRESH_REFERENCE','EXTERNAL_BINDING_PROOF_MISSING_IN_RESTORED_HISTORY'])
test('exact_profiled_archive_still_holds_lease',current,fresh,right,
     ['LEASE_RECONCILIATION_REQUIRED'])
test('same_citation_text_with_old_nonprofiled_receipt',current,fresh,left,
     ['EXPECTED_CITATION_CUSTODY_UNKNOWN','CITATION_NOT_EXACT','LEASE_RECONCILIATION_REQUIRED'])
test('no_fresh_reference_even_with_profiled_archives',current,None,right,
     ['INDEPENDENT_FRESH_LINEAGE_NOT_OBSERVED','LEASE_RECONCILIATION_REQUIRED'])
test('profile_compatibility_record_differs',erroneous,fresh,right,
     ['HISTORY_DIFFERS_FROM_FRESH_REFERENCE','BINDING_EVENT_MISMATCH','LEASE_RECONCILIATION_REQUIRED'])
other_gen=change(current,lambda c:c.execute('UPDATE tasks SET generation=generation+1 WHERE id=?',(task,)))
test('matching_old_profile_is_not_a_new_lease',other_gen,fresh,right,
     ['HISTORY_DIFFERS_FROM_FRESH_REFERENCE','BINDING_IS_NOT_CURRENT_LEASE','LEASE_RECONCILIATION_REQUIRED'])
check_inputs()
assert cases==7
print('RESULT',packed({'cases':cases,'profiled_fence_sha256':profiled_fence,'compatibility_sha256':compath,
      'both_sqlite_copies_integrity_ok':True,'same_task_row_legacy_and_profiled':True,
      'review_text_digests_identical':True,'live_fence_observed':False,'resume_authorized':False,
      'task_finish':'NOT_EXECUTED'}).decode(),flush=True)
