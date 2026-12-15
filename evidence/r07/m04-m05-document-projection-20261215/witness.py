import hashlib, json, pathlib, subprocess, sys
from m04_slice import DocumentGrant, Refusal, document_result, pinned_document_from_bytes
D=pathlib.Path(__file__).parent

def git_blob(data): return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()

def file_blob(path): return git_blob((D/path).read_bytes())
pins={'m04_slice.py':'a10b49ef65c16c469ca3658c21c9e3e65fdfa5f6','m05/m05-consultation-core.ts':'cc7e45cc1426536651b113f5cff556bc5e5b1139','m05/m05-consultation-summary.ts':'409373b6d4938ac0d14f2ffa12786fe729c10807'}
for path,expected in pins.items(): assert file_blob(path)==expected,(path,file_blob(path),expected)
print('SOURCE_SLICE_PINS_PRE=3/3')
node_ver=subprocess.run(['node','--version'],capture_output=True,text=True,check=True).stdout.strip()
tsc_ver=subprocess.run(['tsc','--version'],capture_output=True,text=True,check=True).stdout.strip()
print(f'RUNTIME=Python {sys.version.split()[0]} {node_ver} {tsc_ver} PID={__import__("os").getpid()}')
# Reuse M03 status output from the already-published R07 M03→M05 lot; do not rerun M03.
status_bytes=(D/'m03-status.json').read_bytes()
status_sha=hashlib.sha256(status_bytes).hexdigest()
assert status_sha=='c9d3da1aa9a424d7d01203d3200ddfcae6d6fbf0bb04b7ed2a1db7b5402dca32'
status=json.loads(status_bytes)
assert status['source']=='PINNED_CLOSED_DEV' and status['fleet_sentinel']=='PRESENT_OBSERVED'
assert status['stop_barrier']=='UNKNOWN' and status['quiescence']=='UNKNOWN'
print(f'M03_STATUS_REUSE=PASS sha256={status_sha} source=PINNED_CLOSED_DEV fleet=PRESENT_OBSERVED barrier=UNKNOWN')

# A bounded synthetic byte source, pinned with a real Git blob identity.
raw=b'x'*16383+'€\n'.encode()+b'y'*36000+b'\nBLOCK_LATE\nPASS_FIXTURE\n'
path='fixture.md'; commit='a'*40; blob=git_blob(raw)
grant=DocumentGrant('jarvis',commit,((path,blob),))
def reader(g,p): return pinned_document_from_bytes(g,p,blob,raw)
args={'path':path,'commit':commit,'find_many':['BLOCK_LATE','PASS_FIXTURE','ABSENT']}
calls={'n':0}
def running(): calls['n']+=1; return True
projection=document_result(grant,args,reader,running)
assert calls['n']==6, calls
assert projection['commit']==commit and projection['path']==path and projection['source_blob']==blob
assert projection['source_sha256']==hashlib.sha256(raw).hexdigest()
assert projection['controller_coverage']=='COMPLETE_VERIFIED' and projection['model_coverage']=='EXCERPTS_ONLY'
assert projection['segment_count']>=3 and len(projection['searches'])==3
assert projection['searches'][0]['matching_lines']==1 and projection['searches'][1]['matching_lines']==1
assert projection['searches'][2]['matching_lines']==0
(D/'m04-projection.json').write_text(json.dumps(projection))
projection_bytes=(D/'m04-projection.json').read_bytes()
projection_sha=hashlib.sha256(projection_bytes).hexdigest()
print(f"M04_PROJECTION=PASS bytes={projection['source_bytes']} segments={projection['segment_count']} searches=3 calls={calls['n']} sha256={projection_sha}")

# STOP/revocation between find_many queries must fail closed with no partial result.
stop_calls={'n':0}
def stop_during_query():
    stop_calls['n']+=1
    return stop_calls['n']<4
try:
    document_result(grant,args,reader,stop_during_query)
    raise AssertionError('expected DOCUMENT_REVOKED')
except Refusal as exc:
    assert str(exc)=='DOCUMENT_REVOKED',str(exc)
print('M04_STOP_DURING_QUERY=PASS DOCUMENT_REVOKED no_partial_projection')

# A reader returning a document pinned to a different commit is rejected.
other=DocumentGrant('jarvis','b'*40,((path,blob),))
def wrong_reader(g,p): return pinned_document_from_bytes(other,p,blob,raw)
try:
    document_result(grant,args,wrong_reader,running)
    raise AssertionError('expected DOCUMENT_IDENTITY')
except Refusal as exc:
    assert str(exc)=='DOCUMENT_IDENTITY',str(exc)
print('M04_WRONG_READER_IDENTITY=PASS DOCUMENT_IDENTITY')

# Duplicate query and mismatched commit are rejected before invoking the reader.
for bad in [dict(args,find_many=['BLOCK_LATE','BLOCK_LATE']),dict(args,commit='b'*40)]:
    try:
        document_result(grant,bad,reader,running)
        raise AssertionError('expected request refusal')
    except Refusal as exc:
        assert str(exc) in {'DOCUMENT_REQUEST_INVALID','DOCUMENT_REQUEST_SCOPE'}
print('M04_INVALID_REQUESTS=PASS duplicate_query_and_commit_scope_refused')

# Execute the actual M05 consumer functions against the M04-produced projection.
cmd=['tsc','--strict','--target','es2022','--lib','es2022,dom','--module','commonjs','--moduleResolution','node','--outDir',str(D/'out'),str(D/'m05/m05-consultation-core.ts'),str(D/'m05/m05-consultation-summary.ts')]
r=subprocess.run(cmd,capture_output=True,text=True); assert r.returncode==0,(r.stdout,r.stderr)
node='''const assert=require("node:assert/strict"); const fs=require("node:fs"); const crypto=require("node:crypto"); const {parseConsultation}=require(process.argv[2]); const {summarizeProjection,canDiscloseProjection}=require(process.argv[3]); const status=JSON.parse(fs.readFileSync(process.argv[4],"utf8")); const document=JSON.parse(fs.readFileSync(process.argv[5],"utf8")); const snapshot={scope:status.scope,status,document,document_sha256:crypto.createHash("sha256").update(JSON.stringify(document)).digest("hex"),environment:"SYNTHETIC_DEV_ONLY",execution:"UNKNOWN",verified_completion:"UNKNOWN"}; const parsed=parseConsultation(snapshot); assert(parsed); assert.equal(parsed.status.stop_barrier,"UNKNOWN"); assert.equal(parsed.status.fleet_sentinel,"PRESENT_OBSERVED"); const summary=summarizeProjection(document); assert.equal(summary.kind,"reported"); assert.equal(summary.modelCoverage,"EXCERPTS_ONLY"); assert.equal(summary.modelReceipt,"UNKNOWN"); assert.equal(summary.ownerReading,"UNKNOWN"); assert.equal(summary.businessVerdict,"UNKNOWN"); assert.equal(canDiscloseProjection(document),true); assert.deepEqual(summary.searches.map(s=>s.query),["BLOCK_LATE","PASS_FIXTURE","ABSENT"]); console.log("M05_ACTUAL_M04_OUTPUT=PASS parseConsultation=ready projection=reported rawDisclosure=eligible modelReceipt=UNKNOWN ownerReading=UNKNOWN businessVerdict=UNKNOWN");'''
(D/'compose.cjs').write_text(node)
r=subprocess.run(['node',str(D/'compose.cjs'),str(D/'out/m05-consultation-core.js'),str(D/'out/m05-consultation-summary.js'),str(D/'m03-status.json'),str(D/'m04-projection.json')],capture_output=True,text=True)
assert r.returncode==0,(r.stdout,r.stderr)
print(r.stdout,end='')
for path,expected in pins.items(): assert file_blob(path)==expected,(path,file_blob(path),expected)
print('SOURCE_SLICE_PINS_POST=3/3')
print('RESULT=PASS_SCOPE_R07_M04_M05_DOCUMENT_PROJECTION_DEV_ONLY')
