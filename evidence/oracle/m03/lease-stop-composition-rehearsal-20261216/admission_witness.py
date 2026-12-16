from __future__ import annotations
import hashlib, runpy, sqlite3, unittest
from pathlib import Path

# Reuse the exact previously executed source-slice harness (no test replay).
base = runpy.run_path(str(Path(__file__).with_name('witness.py')))
SLICES = {}
SLICES['digest'] = '''def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
'''
SLICES['validate_escalation'] = '''def validate_escalation(value):
    """Validate bounded, descriptive escalation metadata; it never grants authority."""
    if not isinstance(value, dict) or set(value) != {"request", "reason", "required_data"}:
        raise Refusal("INVALID_ESCALATION")
    request, reason, required_data = value["request"], value["reason"], value["required_data"]
    try:
        if (not isinstance(request, str) or not request.strip() or len(request.encode("utf-8")) > 512
            or not isinstance(reason, str) or not reason.strip() or len(reason.encode("utf-8")) > 512):
            raise Refusal("INVALID_ESCALATION")
        if not isinstance(required_data, list) or not 1 <= len(required_data) <= 8:
            raise Refusal("INVALID_ESCALATION")
        cleaned = []
        for item in required_data:
            if not isinstance(item, str) or not item.strip() or len(item.encode("utf-8")) > 256:
                raise Refusal("INVALID_ESCALATION")
            cleaned.append(item.strip())
        if len(set(cleaned)) != len(cleaned):
            raise Refusal("INVALID_ESCALATION")
    except UnicodeError as exc:
        raise Refusal("INVALID_ESCALATION") from exc
    return {"request": request.strip(), "reason": reason.strip(), "required_data": cleaned}
'''
SLICES['submit'] = '''    def submit(self, project, op, name, expected, source_sha, label="", priority=0, capability="local", *, origin=None, observed_event_count=None, escalation=None):
        if not SAFE_NAME.fullmatch(project) or not SAFE_NAME.fullmatch(name):
            raise Refusal("INVALID_ID_OR_INPUT")
        if op not in OPS or capability not in CAPS or type(priority) is not int:
            raise Refusal("OPERATION_OR_CAPABILITY_NOT_ALLOWLISTED")
        if not isinstance(source_sha, str) or not re.fullmatch(r"[a-f0-9]{64}", source_sha):
            raise Refusal("INVALID_SOURCE_HASH")
        if op == "sha256":
            if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
                raise Refusal("INVALID_EXPECTED_HASH")
        elif type(expected) is not int or expected < 0:
            raise Refusal("INVALID_EXPECTED_COUNT")
        # Same frozen input is one operation. Changing the expected answer or capability
        # does not create another independently creditable task.
        ident = digest(canonical([project, op, name, source_sha]).encode())
        if origin is not None:
            if (not isinstance(origin, dict) or set(origin)!={"kind","commit","manifest_blob","source_blob","source_name","source_sha"}
                    or origin["kind"]!="git-synthetic" or origin["source_sha"]!=source_sha
                    or any(not isinstance(origin[k],str) or not re.fullmatch(r"[a-f0-9]{40}",origin[k]) for k in ("commit","manifest_blob","source_blob"))
                    or not isinstance(origin["source_name"],str) or not SAFE_NAME.fullmatch(origin["source_name"])):
                raise Refusal("INVALID_GIT_ORIGIN")
            if type(observed_event_count) is not int or observed_event_count<0:
                raise Refusal("MISSING_ADMISSION_CAS")
        if escalation is not None:
            if origin is None:
                raise Refusal("ESCALATION_REQUIRES_CANONICAL_ORIGIN")
            escalation = validate_escalation(escalation)
        with self.tx():
            if origin is not None:
                if self.db.execute("SELECT count(*) FROM events").fetchone()[0]!=observed_event_count:
                    raise Refusal("STALE_QUEUE_SNAPSHOT")
                if self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]:
                    raise Refusal("GLOBAL_STOP")
                p=self.db.execute("SELECT stopped FROM projects WHERE id=?",(project,)).fetchone()
                if p and p["stopped"]:
                    raise Refusal("PROJECT_STOP")
            self.db.execute("INSERT OR IGNORE INTO projects(id) VALUES(?)", (project,))
            cursor = self.db.execute(
                "INSERT OR IGNORE INTO tasks(id,project,op,input,source_sha,expected,label,priority,capability,status) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (ident, project, op, name, source_sha, canonical(expected), label, priority, capability, "PENDING"))
            if not cursor.rowcount:
                existing = self.db.execute("SELECT expected,capability FROM tasks WHERE id=?", (ident,)).fetchone()
                if existing["expected"] != canonical(expected) or existing["capability"] != capability:
                    raise Refusal("CONFLICTING_ADMISSION")
                if origin is not None:
                    old=self.provenance(ident)
                    if old is None or any(old.get(k)!=origin[k] for k in ("kind","source_name","source_sha","source_blob")):
                        raise Refusal("ORIGIN_NOT_BOUND")
                return {"status": "NO_CHANGE_REQUIRED", "task_id": ident}
            self.event("SUBMITTED", ident, **({"origin":origin,"origin_sha256":digest(canonical(origin).encode())} if origin is not None else {}))
            if escalation is not None:
                self.event("ESCALATION_REQUESTED", ident, alternative_task_id=ident, **escalation)
        return {"status": "PENDING", "task_id": ident}
'''
SLICES['provenance'] = '''    def provenance(self, task_id):
        rows=self.db.execute("SELECT detail FROM events WHERE task_id=? AND kind='SUBMITTED'",(task_id,)).fetchall()
        if len(rows)!=1:
            raise Refusal("ADMISSION_EVENT_INVARIANT_FAILURE")
        try:
            detail=json.loads(rows[0]["detail"])
            if detail=={}:
                return None
            if (not isinstance(detail,dict) or set(detail)!={"origin","origin_sha256"}
                    or not isinstance(detail["origin"],dict)
                    or digest(canonical(detail["origin"]).encode())!=detail["origin_sha256"]):
                raise Refusal("ORIGIN_EVIDENCE_INVARIANT_FAILURE")
            return detail["origin"]
        except (ValueError,TypeError,KeyError) as exc:
            raise Refusal("ORIGIN_EVIDENCE_INVARIANT_FAILURE") from exc
'''
EXPECTED = {'digest':(76,'1e3cf7d1'),'validate_escalation':(1263,'06b4150d'),'submit':(3946,'ee5db988'),'provenance':(830,'c91f6acc')}
for k,s in SLICES.items():
    assert (len(s),base['fnv'](s))==EXPECTED[k], (k,len(s),base['fnv'](s))
    print('PR99_SOURCE_SLICE',k,len(s),base['fnv'](s),hashlib.sha256(s.encode()).hexdigest(),flush=True)
exec(SLICES['digest']+SLICES['validate_escalation']+'class CombinedStore(CandidateStore):\n'+SLICES['submit']+SLICES['provenance'],base)
Store=base['CombinedStore']; Refusal=base['Refusal']; fixture=base['fixture']; get=base['get']
ESC={'request':'synthetic request A','reason':'outside fixture envelope','required_data':['owner decision']}
def count(s,kind=None):
    return s.db.execute('SELECT COUNT(*) FROM events' if kind is None else 'SELECT COUNT(*) FROM events WHERE kind=?',() if kind is None else (kind,)).fetchone()[0]
def origin(name,sha):
    return {'kind':'git-synthetic','commit':'a'*40,'manifest_blob':'b'*40,'source_blob':'c'*40,'source_name':name,'source_sha':sha}
def admit(s,p='p',name='b.txt',sha='a'*64,observed=None,esc=ESC):
    return s.submit(p,'line_count',name,1,sha,origin=origin(name,sha),observed_event_count=count(s) if observed is None else observed,escalation=esc)

class AdmissionCompositionTests(unittest.TestCase):
    def make(self):
        s=fixture(Store);self.addCleanup(s.db.close);return s
    def quarantine(self,s):
        a=admit(s);self.assertEqual(a['status'],'PENDING');lease=s.claim('worker',seconds=60,allowed_projects=('p',));scope=s.scope_for_lease(lease,'p');self.assertTrue(scope.is_running());s.stop('p');s.stop('p',value=False);self.assertFalse(scope.is_running());return a['task_id'],scope
    def test_exact_duplicate_after_resume_is_no_change(self):
        s=self.make();a,scope=self.quarantine(s);before=count(s);again=admit(s);self.assertEqual(again,{'status':'NO_CHANGE_REQUIRED','task_id':a});self.assertEqual(count(s),before);self.assertEqual(count(s,'ESCALATION_REQUESTED'),1);self.assertEqual(get(s,a)['status'],'BLOCK');self.assertFalse(scope.is_running());self.assertIsNone(s.claim('retry'))
    def test_distinct_canonical_input_after_resume(self):
        s=self.make();a,scope=self.quarantine(s);fresh=admit(s,name='fresh.txt',sha='b'*64);self.assertEqual(fresh['status'],'PENDING');self.assertNotEqual(fresh['task_id'],a);new=s.claim('new',seconds=60);self.assertEqual(new['id'],fresh['task_id']);self.assertTrue(s.scope_for_lease(new,'p').is_running());self.assertFalse(scope.is_running());self.assertEqual(get(s,a)['status'],'BLOCK');self.assertEqual(count(s,'ESCALATION_REQUESTED'),2)
    def test_cas_snapshot_pre_stop_resume_rejected(self):
        s=self.make();before=count(s);s.stop('p');s.stop('p',value=False);post=count(s)
        with self.assertRaisesRegex(Refusal,'STALE_QUEUE_SNAPSHOT'):admit(s,observed=before)
        self.assertEqual(count(s),post);self.assertEqual(s.db.execute('SELECT COUNT(*) FROM tasks').fetchone()[0],0)
    def test_project_stop_refuses_current_snapshot_only_for_target(self):
        s=self.make();s.stop('p');before=count(s)
        with self.assertRaisesRegex(Refusal,'PROJECT_STOP'):admit(s)
        self.assertEqual(count(s),before);b=admit(s,'q');self.assertEqual(b['status'],'PENDING');self.assertEqual(s.claim('new')['id'],b['task_id'])
    def test_global_stop_refuses_current_snapshot(self):
        s=self.make();s.stop();before=count(s)
        with self.assertRaisesRegex(Refusal,'GLOBAL_STOP'):admit(s,'q')
        self.assertEqual(count(s),before);self.assertEqual(s.db.execute('SELECT COUNT(*) FROM tasks').fetchone()[0],0)
    def test_escalation_event_failure_preserves_quarantine(self):
        s=self.make();a,scope=self.quarantine(s);before=count(s);s.db.execute("CREATE TRIGGER reject_escalation BEFORE INSERT ON events WHEN NEW.kind='ESCALATION_REQUESTED' BEGIN SELECT RAISE(ABORT,'fixture event failure'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError,'fixture event failure'):admit(s,name='fresh.txt',sha='b'*64)
        self.assertEqual(count(s),before);self.assertEqual(s.db.execute('SELECT COUNT(*) FROM tasks').fetchone()[0],1);self.assertEqual(get(s,a)['status'],'BLOCK');self.assertFalse(scope.is_running());self.assertEqual(s.db.execute('PRAGMA integrity_check').fetchone()[0],'ok');self.assertEqual(s.db.execute('PRAGMA foreign_key_check').fetchall(),[])

if __name__=='__main__':
    unittest.main(verbosity=2)
