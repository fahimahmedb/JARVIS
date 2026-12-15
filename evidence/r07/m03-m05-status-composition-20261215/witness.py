import hashlib, json, os, pathlib, sqlite3, subprocess, sys, time
D=pathlib.Path(__file__).parent

def git_blob(path):
    b=path.read_bytes()
    return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
pins={
 'src/m03_read_status_dev.py':'daf30ea7c869e448ed07d2ea412f4c8c019427e4',
 'm05/m05-consultation-core.ts':'cc7e45cc1426536651b113f5cff556bc5e5b1139',
 'm05/m05-consultation-summary.ts':'409373b6d4938ac0d14f2ffa12786fe729c10807',
 'm05/fixture.json':'979100eaf07db4b9183ea510e83e01c0e26cbf1e',
}
for p,sha in pins.items():
    assert git_blob(D/p)==sha,(p,git_blob(D/p),sha)
print('PINS_PRE=4/4')
node_ver=subprocess.run(['node','--version'],capture_output=True,text=True,check=True).stdout.strip()
tsc_ver=subprocess.run(['tsc','--version'],capture_output=True,text=True,check=True).stdout.strip()
print(f'RUNTIME=Python {sys.version.split()[0]} SQLite {sqlite3.sqlite_version} {node_ver} {tsc_ver} PID={os.getpid()} M03_UID=65534')
root=D/'sealed-board'; root.mkdir(mode=0o755)
(root/'fleet').mkdir(mode=0o755); (root/'profile').mkdir(mode=0o755)
db=root/'board.db'
with sqlite3.connect(db) as c:
    c.execute('CREATE TABLE tasks(id TEXT PRIMARY KEY,status TEXT,priority INTEGER,block_kind TEXT,current_run_id INTEGER,project_id TEXT,tenant TEXT)')
    c.executemany('INSERT INTO tasks VALUES(?,?,?,?,?,?,?)',[
      ('a','done',1,None,None,'p1','t1'),('b','running',2,None,7,'p1','t1'),
      ('foreign','done',0,None,None,'p2','t1'),('tenant','done',0,None,None,'p1','t2')])
db.chmod(0o444)
st=db.stat(); source_sha=hashlib.sha256(db.read_bytes()).hexdigest()
grant={'scope':['owned','p1','t1'],'root':str(root),'source_sha256':source_sha,
       'captured_at':int(time.time()),'device':st.st_dev,'inode':st.st_ino}
child='''import json,os,sys,pathlib; sys.path.insert(0,sys.argv[1]); from m03_read_status_dev import ReadGrant,read_status; a,s=json.loads(sys.argv[2]); a["root"]=pathlib.Path(a["root"]); a["scope"]=tuple(a["scope"]); assert os.geteuid()==65534; print(json.dumps(read_status(ReadGrant(**a),tuple(s))))'''
def observe(scope):
    payload=json.dumps([grant,scope])
    p=subprocess.run([sys.executable,'-I','-B','-c',child,str(D/'src'),payload],
        user=65534,group=65534,extra_groups=[],capture_output=True,text=True,check=True)
    return json.loads(p.stdout)
nominal=observe(grant['scope'])
assert nominal['source']=='PINNED_CLOSED_DEV'
assert nominal['fleet_sentinel']=='ABSENT_OBSERVED' and nominal['profile_sentinel']=='ABSENT_OBSERVED'
assert nominal['execution']=='UNKNOWN' and nominal['stop_barrier']=='UNKNOWN' and nominal['quiescence']=='UNKNOWN' and nominal['verified_completion']=='UNKNOWN'
assert [r[0] for r in nominal['raw_tasks']]==['a','b']
print('M03_NOMINAL=PASS source=PINNED_CLOSED_DEV tasks=2 execution=UNKNOWN completion=UNKNOWN')
(root/'fleet'/'ESTOP').write_text('present'); (root/'fleet'/'ESTOP').chmod(0o444)
stopped=observe(grant['scope'])
assert stopped['source']=='PINNED_CLOSED_DEV' and stopped['fleet_sentinel']=='PRESENT_OBSERVED'
assert stopped['stop_barrier']=='UNKNOWN' and stopped['quiescence']=='UNKNOWN' and stopped['execution']=='UNKNOWN' and stopped['verified_completion']=='UNKNOWN'
print('M03_STOP_SENTINEL=PASS fleet=PRESENT_OBSERVED barrier=UNKNOWN quiescence=UNKNOWN')
wrong=observe(['other','p1','t1'])
assert wrong['source']=='UNAVAILABLE'
print('M03_FOREIGN_SCOPE=PASS source=UNAVAILABLE')
# Preserve source fixture immutability and exact identity after both reads.
assert git_blob(D/'src/m03_read_status_dev.py')==pins['src/m03_read_status_dev.py']
assert hashlib.sha256(db.read_bytes()).hexdigest()==source_sha and db.stat().st_ino==st.st_ino
assert not any(os.path.lexists(str(db)+suffix) for suffix in ('-wal','-shm','-journal'))
print('M03_SOURCE_POST=PASS inode+sha256+no-sidecars')
# Compile the exact M05 TypeScript modules and run the actual exported consumer functions.
cmd=['tsc','--strict','--target','es2022','--lib','es2022,dom','--module','commonjs','--moduleResolution','node','--outDir',str(D/'out'),str(D/'m05/m05-consultation-core.ts'),str(D/'m05/m05-consultation-summary.ts')]
r=subprocess.run(cmd,capture_output=True,text=True)
assert r.returncode==0,(r.stdout,r.stderr)
print('M05_TSC_STRICT=PASS')
node='''const assert=require("node:assert/strict"); const fs=require("node:fs"); const crypto=require("node:crypto"); const {parseConsultation}=require(process.argv[2]); const {summarizeProjection,canDiscloseProjection}=require(process.argv[3]); const status=JSON.parse(fs.readFileSync(process.argv[4],"utf8")); const doc=JSON.parse(fs.readFileSync(process.argv[5],"utf8")); const make=s=>({scope:s.scope,status:s,document:doc,document_sha256:crypto.createHash("sha256").update(JSON.stringify(doc)).digest("hex"),environment:"SYNTHETIC_DEV_ONLY",execution:"UNKNOWN",verified_completion:"UNKNOWN"}); const snap=make(status); const parsed=parseConsultation(snap); assert(parsed); assert.equal(parsed.status.fleet_sentinel,"PRESENT_OBSERVED"); assert.equal(parsed.status.stop_barrier,"UNKNOWN"); assert.equal(parsed.status.quiescence,"UNKNOWN"); assert.equal(parsed.status.execution,"UNKNOWN"); assert.equal(parsed.status.verified_completion,"UNKNOWN"); assert.deepEqual(parsed.status.raw_tasks.map(r=>r[1]),["done","running"]); const summary=summarizeProjection(doc); assert.equal(summary.kind,"reported"); assert.equal(summary.modelReceipt,"UNKNOWN"); assert.equal(summary.ownerReading,"UNKNOWN"); assert.equal(summary.businessVerdict,"UNKNOWN"); assert.equal(canDiscloseProjection(doc),true); console.log("M05_CONSUMER=PASS parseConsultation=ready projection=reported rawDisclosure=eligible modelReceipt=UNKNOWN ownerReading=UNKNOWN businessVerdict=UNKNOWN"); const badScope={...snap,scope:["other","p1","t1"]}; assert.equal(parseConsultation(badScope),null); console.log("M05_SCOPE_MISMATCH=PASS rejected"); const unavailable={...snap,status:{source:"UNAVAILABLE",execution:"UNKNOWN",stop_barrier:"UNKNOWN",quiescence:"UNKNOWN"}}; assert.equal(parseConsultation(unavailable),null); console.log("M05_M03_UNAVAILABLE=PASS no_ready_view"); const badStop={...snap,status:{...status,stop_barrier:"PRESENT_OBSERVED"}}; assert.equal(parseConsultation(badStop),null); console.log("M05_FALSE_STOP_BARRIER=PASS rejected"); const extended={...doc,evaluator_capture:"SYNTHETIC_SECRET_SENTINEL"}; assert.equal(summarizeProjection(extended).kind,"reported"); assert.equal(canDiscloseProjection(extended),false); console.log("M05_UNKNOWN_EXTENSION=PASS summary_only raw_detail_hidden"); const forged={...snap,document_sha256:"f".repeat(64)}; assert(parseConsultation(forged)); console.log("M05_ADVERTISED_DIGEST=SHAPE_ONLY forged_hex_accepted_not_authentication");'''
statusfile=D/'status.json'; statusfile.write_text(json.dumps(stopped))
nodefile=D/'compose.cjs'; nodefile.write_text(node)
r=subprocess.run(['node',str(nodefile),str(D/'out/m05-consultation-core.js'),str(D/'out/m05-consultation-summary.js'),str(statusfile),str(D/'m05/fixture.json')],capture_output=True,text=True)
assert r.returncode==0,(r.stdout,r.stderr)
print(r.stdout,end='')
for p,sha in pins.items(): assert git_blob(D/p)==sha,(p,git_blob(D/p),sha)
print('PINS_POST=4/4')
print('RESULT=PASS_SCOPE_R07_M03_M05_STATUS_CONSUMER_DEV_ONLY')
