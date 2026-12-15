import contextlib
import json
from pathlib import Path
import sqlite3
import shutil
import subprocess
import sys
import tempfile
import unittest
from native_excerpt import _snapshot_db, _scrub_local_state
from restore_preflight import inspect

FIXTURE_BOARD = 'target-board'

SCHEMA = '''
CREATE TABLE tasks(id TEXT PRIMARY KEY,title TEXT,body TEXT,assignee TEXT,status TEXT,
 priority INTEGER,result TEXT,idempotency_key TEXT,workspace_kind TEXT,
 claim_lock TEXT,claim_expires INTEGER,current_run_id INTEGER,worker_pid INTEGER,
 last_heartbeat_at INTEGER,session_id TEXT,project_id TEXT,
 consecutive_failures INTEGER,last_failure_error TEXT,
 completion_contract TEXT,max_runtime_seconds INTEGER,max_retries INTEGER,
 goal_mode INTEGER,goal_max_turns INTEGER,model_override TEXT,provider_override TEXT,
 reasoning_effort TEXT,skills TEXT,block_kind TEXT,block_recurrences INTEGER,
 scheduled_until INTEGER,tenant TEXT,workspace_path TEXT,branch_name TEXT,
 workflow_template_id TEXT,current_step_key TEXT,
 created_by TEXT,created_at INTEGER NOT NULL DEFAULT 1,started_at INTEGER,
 completed_at INTEGER,worker_started_at INTEGER);
CREATE TABLE task_runs(id INTEGER PRIMARY KEY,task_id TEXT,status TEXT,outcome TEXT,
 summary TEXT,metadata TEXT,error TEXT,claim_lock TEXT,worker_pid INTEGER,
 profile TEXT,step_key TEXT,max_runtime_seconds INTEGER,claim_expires INTEGER,
 worker_started_at INTEGER,started_at INTEGER NOT NULL DEFAULT 1,
 ended_at INTEGER,last_heartbeat_at INTEGER);
CREATE TABLE task_links(parent_id TEXT,child_id TEXT);
CREATE TABLE task_events(id INTEGER PRIMARY KEY,task_id TEXT,run_id INTEGER,kind TEXT,payload TEXT,created_at INTEGER);
CREATE TABLE task_comments(id INTEGER PRIMARY KEY,task_id TEXT,author TEXT,body TEXT,created_at INTEGER);
CREATE TABLE IF NOT EXISTS task_attachments (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id      TEXT NOT NULL,
    filename     TEXT NOT NULL,
    stored_path  TEXT NOT NULL,
    content_type TEXT,
    size         INTEGER NOT NULL DEFAULT 0,
    uploaded_by  TEXT,
    created_at   INTEGER NOT NULL
);
CREATE TABLE kanban_notify_subs(task_id TEXT,chat_id TEXT);
'''

class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=str(Path(tempfile.gettempdir()).resolve()))
        self.addCleanup(self.tmp.cleanup)
        self.src = Path(self.tmp.name) / 'source.db'
        self.dst = Path(self.tmp.name) / 'restored.db'
        self.src_files = Path(self.tmp.name) / "source-files"
        self.dst_files = Path(self.tmp.name) / "restored-files"
        (self.src_files / "done").mkdir(parents=True)
        (self.src_files / "done" / "proof.txt").write_bytes(b"proof-A-0001")
        self.db = sqlite3.connect(self.src)
        self.addCleanup(self.db.close)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript(SCHEMA)
        self.add_task('done', 'done', result='receipt')
        self.add_task('new', 'ready')
        self.add_task('blocked', 'blocked')
        self.add_task('dependent', 'todo')
        self.db.execute("INSERT INTO task_links VALUES('new','dependent')")
        self.db.execute("INSERT INTO task_events VALUES(1,'done',1,'completed','receipt',1)")
        self.db.execute("INSERT INTO task_comments VALUES(1,'done','fixture','proof',1)")
        self.db.execute("INSERT INTO task_attachments(id,task_id,filename,size,stored_path,content_type,uploaded_by,created_at) VALUES(1,'done','proof.txt',12,?,?,?,?)", (str(self.src_files / "done" / "proof.txt"),"text/plain","fixture",1))
        self.db.execute("INSERT INTO kanban_notify_subs VALUES('done','synthetic')")
        self.db.execute("INSERT INTO task_runs(id,task_id,status,outcome,summary) VALUES(1,'done','done','completed','receipt')")
        self.db.commit()

    def add_task(self, id, status, kind='scratch', result=None):
        self.db.execute('INSERT INTO tasks(id,title,status,workspace_kind,result) VALUES(?,?,?,?,?)', (id,id,status,kind,result))

    def transfer(self):
        self.db.commit()
        _snapshot_db(self.src, self.dst)
        with contextlib.closing(sqlite3.connect(self.dst)) as target, target:
            _scrub_local_state(target)
            shutil.copytree(self.src_files, self.dst_files)
            target.execute("UPDATE task_attachments SET stored_path=? WHERE id=1", (str(self.dst_files / "done" / "proof.txt"),))
            target.execute("UPDATE tasks SET workspace_path=NULL,branch_name=NULL")
            before_park = dict(target.execute("SELECT id,status FROM tasks"))
            # Fixture for the downstream native relocation status rule;
            # not a call to the full Hermes importer.
            target.execute("UPDATE tasks SET status='triage' WHERE workspace_kind IN ('dir','worktree') AND status IN ('ready','running','todo','scheduled')")
            target.executemany("INSERT INTO task_events(task_id,kind,payload,created_at) VALUES(?,'imported',?,2)",
                               [(id,json.dumps({'board':FIXTURE_BOARD,'parked':status != before_park[id]}))
                                for id,status in target.execute("SELECT id,status FROM tasks")])

    def check(self):
        return inspect(self.src, self.dst, self.src_files, self.dst_files, expected_board=FIXTURE_BOARD)

    def mutate_target(self, sql):
        with contextlib.closing(sqlite3.connect(self.dst)) as target, target:
            target.execute(sql)

    def test_wal_snapshot_clean_and_read_only(self):
        self.transfer()
        before = (self.src.read_bytes(), self.dst.read_bytes())
        result = self.check()
        self.assertEqual(result['verdict'],'CLEAR_COMPARISON_ONLY',result)
        self.assertFalse(result['resume_authorized'])
        self.assertEqual(result['tasks'],4)
        self.assertEqual(before,(self.src.read_bytes(),self.dst.read_bytes()))
        self.assertEqual(self.db.execute('SELECT count(*) FROM kanban_notify_subs').fetchone()[0],1)

    def test_running_becomes_ready_but_blocked_for_reconciliation(self):
        self.db.execute("UPDATE tasks SET status='running', claim_lock='fixture',current_run_id=2,worker_pid=12 WHERE id='new'")
        self.db.execute("INSERT INTO task_runs(id,task_id,status,claim_lock,worker_pid) VALUES(2,'new','running','fixture',12)")
        self.transfer()
        with contextlib.closing(sqlite3.connect(self.dst)) as target:
            self.assertEqual(target.execute("SELECT status,claim_lock,current_run_id FROM tasks WHERE id='new'").fetchone(),('ready',None,None))
            self.assertEqual(target.execute('SELECT status,outcome FROM task_runs WHERE id=2').fetchone(),('released','reclaimed'))
        result = self.check()
        self.assertEqual(result['verdict'],'BLOCK')
        self.assertEqual(result['reconcile_task_ids'],['new'])
        self.assertEqual(result['issues'],[])
        self.assertEqual(self.db.execute("SELECT status FROM tasks WHERE id='new'").fetchone()[0],'running')

    def test_prior_failed_effect_not_automatically_replayed(self):
        self.db.execute("INSERT INTO task_runs(id,task_id,status,outcome) VALUES(2,'new','failed','gave_up')")
        self.transfer()
        self.assertEqual(self.check()['reconcile_task_ids'],['new'])

    def test_scheduled_dir_and_review_dir(self):
        self.add_task('scheduled','scheduled','dir')
        self.add_task('review','review','dir')
        self.transfer()
        result = self.check()
        self.assertEqual(result['verdict'],'CLEAR_COMPARISON_ONLY',result)

    def test_reject_stale_claim_and_notification(self):
        self.transfer()
        self.mutate_target("UPDATE tasks SET current_run_id=99 WHERE id='new'")
        self.mutate_target("INSERT INTO kanban_notify_subs VALUES('new','synthetic')")
        result = self.check()
        self.assertIn('TARGET_CLAIM:new',result['issues'])
        self.assertIn('TARGET_NOTIFICATION_SUBSCRIPTION',result['issues'])

    def test_missing_receipt_dependency_attachment_or_run(self):
        self.transfer()
        self.mutate_target("UPDATE tasks SET result=NULL WHERE id='done'")
        self.mutate_target('DELETE FROM task_links')
        self.mutate_target('DELETE FROM task_attachments')
        self.mutate_target('DELETE FROM task_runs')
        result = self.check()
        self.assertEqual(set(result['issues']),{'TASK_CHANGED:done','TASK_LINKS_CHANGED','TASK_ATTACHMENTS_CHANGED','RUN_HISTORY_CHANGED'})

    def test_source_ready_with_stale_claim_but_no_run(self):
        self.db.execute("UPDATE tasks SET claim_lock='unknown' WHERE id='new'")
        self.transfer()
        self.assertEqual(self.check()['reconcile_task_ids'],['new'])

    def test_same_size_attachment_change_detected(self):
        self.transfer()
        (self.dst_files / "done" / "proof.txt").write_bytes(b"proof-B-0001")
        result = self.check()
        self.assertIn("ATTACHMENT_BYTES_CHANGED:1", result["issues"])
        self.assertEqual(result["verdict"], "BLOCK")

    def test_attachment_roots_required(self):
        self.transfer()
        self.assertIn("ATTACHMENT_BYTES_UNVERIFIED", inspect(self.src, self.dst, expected_board=FIXTURE_BOARD)["issues"])

    def test_attachment_path_outside_root_refused(self):
        self.transfer()
        outside = Path(self.tmp.name) / "outside.txt"
        outside.write_bytes(b"proof-A-0001")
        with contextlib.closing(sqlite3.connect(self.dst)) as target, target:
            target.execute("UPDATE task_attachments SET stored_path=? WHERE id=1", (str(outside),))
        self.assertIn("ATTACHMENT_PATH_OR_FILE_INVALID:1", self.check()["issues"])

    def test_attachment_symlink_refused(self):
        self.transfer()
        target = self.dst_files / "done" / "proof.txt"
        target.unlink()
        target.symlink_to(self.src_files / "done" / "proof.txt")
        self.assertIn("ATTACHMENT_PATH_OR_FILE_INVALID:1", self.check()["issues"])

    def test_cli_exit_codes_and_no_resume(self):
        self.transfer()
        command = [sys.executable, "-B", "restore_preflight.py", str(self.src), str(self.dst),
                   "--source-attachments", str(self.src_files), "--restored-attachments", str(self.dst_files), "--expected-board", FIXTURE_BOARD]
        result = subprocess.run(command, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('"resume_authorized": false', result.stdout)
        (self.dst_files / "done" / "proof.txt").write_bytes(b"proof-B-0001")
        result = subprocess.run(command, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("ATTACHMENT_BYTES_CHANGED:1", result.stdout)

    def test_same_missing_and_corrupt_file_fail_closed(self):
        self.assertEqual(inspect(self.src,self.src, expected_board=FIXTURE_BOARD)['verdict'],'BLOCK')
        self.assertEqual(self.check()['verdict'],'BLOCK')
        self.assertFalse(self.dst.exists())
        self.dst.write_bytes(b'not sqlite')
        self.assertEqual(self.check()['verdict'],'BLOCK')

    def test_completion_contract_and_budget_cannot_silently_change(self):
        self.db.execute("UPDATE tasks SET completion_contract='owner/repo',max_retries=1,max_runtime_seconds=30,goal_max_turns=2,provider_override='local' WHERE id='new'")
        self.transfer()
        self.mutate_target("UPDATE tasks SET completion_contract='local-only',max_retries=99,max_runtime_seconds=999,goal_max_turns=99,provider_override='remote' WHERE id='new'")
        self.assertIn('TASK_CHANGED:new', self.check()['issues'])

    def test_stale_worktree_path_cannot_survive_import(self):
        self.db.execute("UPDATE tasks SET workspace_kind='worktree',workspace_path='/synthetic/old',branch_name='old' WHERE id='new'")
        self.transfer()
        self.assertEqual(self.check()['verdict'], 'CLEAR_COMPARISON_ONLY')
        self.mutate_target("UPDATE tasks SET workspace_path='/synthetic/old',branch_name='old' WHERE id='new'")
        self.assertIn('TARGET_WORKSPACE:new', self.check()['issues'])

    def test_completion_event_history_cannot_disappear(self):
        self.transfer()
        self.mutate_target("DELETE FROM task_events WHERE id=1")
        self.assertIn('TASK_EVENT_HISTORY_CHANGED', self.check()['issues'])

    def test_native_failure_counter_reset_requires_reconciliation(self):
        self.db.execute("UPDATE tasks SET consecutive_failures=1 WHERE id='new'")
        self.transfer()
        report = self.check()
        self.assertEqual(report['verdict'], 'BLOCK')
        self.assertIn('new', report['reconcile_task_ids'])


    def test_imported_task_local_state_must_be_scrubbed(self):
        self.transfer()
        for field, value, clean in (
            ("session_id", "fixture-session", None),
            ("project_id", "fixture-project", None),
            ("last_heartbeat_at", 42, None),
            ("consecutive_failures", 1, 0),
            ("last_failure_error", "fixture-error", None),
            ("consecutive_failures", None, 0),
        ):
            with self.subTest(field=field, value=value):
                with contextlib.closing(sqlite3.connect(self.dst)) as target, target:
                    target.execute(f"UPDATE tasks SET {field}=? WHERE id='new'", (value,))
                before = (self.src.read_bytes(), self.dst.read_bytes())
                report = self.check()
                self.assertEqual(report["verdict"], "BLOCK", report)
                self.assertIn("TARGET_LOCAL_STATE:new:" + field, report["issues"])
                self.assertFalse(report["resume_authorized"])
                self.assertEqual(before, (self.src.read_bytes(), self.dst.read_bytes()))
                with contextlib.closing(sqlite3.connect(self.dst)) as target, target:
                    target.execute(f"UPDATE tasks SET {field}=? WHERE id='new'", (clean,))
                report = self.check()
                self.assertEqual(report["verdict"], "CLEAR_COMPARISON_ONLY", report)
                self.assertFalse(report["resume_authorized"])


    def test_completed_run_lineage_must_be_preserved(self):
        self.db.execute("UPDATE task_runs SET profile='fixture-profile',step_key='step-1',"
                        "max_runtime_seconds=60,claim_expires=300,worker_started_at=120,"
                        "started_at=100,ended_at=140,last_heartbeat_at=130 WHERE id=1")
        self.transfer()
        self.assertEqual(self.check()['verdict'], 'CLEAR_COMPARISON_ONLY')
        for field, altered, expected in (
            ('profile', 'other-profile', 'fixture-profile'), ('step_key', 'step-2', 'step-1'),
            ('max_runtime_seconds', 600, 60), ('claim_expires', 301, 300),
            ('worker_started_at', 121, 120), ('started_at', 101, 100),
            ('ended_at', 141, 140), ('last_heartbeat_at', 131, 130),
        ):
            with self.subTest(field=field):
                with contextlib.closing(sqlite3.connect(self.dst)) as target, target:
                    target.execute(f"UPDATE task_runs SET {field}=? WHERE id=1", (altered,))
                report = self.check()
                self.assertEqual(report['verdict'], 'BLOCK', report)
                self.assertIn('RUN_HISTORY_CHANGED', report['issues'])
                self.assertFalse(report['resume_authorized'])
                with contextlib.closing(sqlite3.connect(self.dst)) as target, target:
                    target.execute(f"UPDATE task_runs SET {field}=? WHERE id=1", (expected,))
                self.assertEqual(self.check()['verdict'], 'CLEAR_COMPARISON_ONLY')

    def test_interrupted_run_scrub_end_and_heartbeat(self):
        self.db.execute("INSERT INTO task_runs(id,task_id,status,started_at,last_heartbeat_at) "
                        "VALUES(2,'new','running',100,110)")
        self.transfer()
        self.assertEqual(self.check()['issues'], [])
        self.assertEqual(self.check()['reconcile_task_ids'], ['new'])
        with contextlib.closing(sqlite3.connect(self.dst)) as target:
            end = target.execute('SELECT ended_at FROM task_runs WHERE id=2').fetchone()[0]
        for altered in ('NULL', '99', "'invalid'"):
            with self.subTest(ended_at=altered):
                self.mutate_target(f'UPDATE task_runs SET ended_at={altered} WHERE id=2')
                self.assertIn('RUN_EXPORT_END_INVALID:2', self.check()['issues'])
        with contextlib.closing(sqlite3.connect(self.dst)) as target, target:
            target.execute('UPDATE task_runs SET ended_at=?,last_heartbeat_at=110 WHERE id=2', (end,))
        report = self.check()
        self.assertIn('RUN_HISTORY_CHANGED', report['issues'])
        self.assertFalse(report['resume_authorized'])


    def test_imported_workflow_and_current_step_must_match_source(self):
        self.db.execute("UPDATE tasks SET workflow_template_id='wf',current_step_key='s2' WHERE id='done'")
        self.transfer()
        self.assertEqual(self.check()['verdict'], 'CLEAR_COMPARISON_ONLY')
        for task, field, altered, expected in (
            ('done', 'workflow_template_id', 'other', 'wf'),
            ('done', 'workflow_template_id', None, 'wf'),
            ('done', 'current_step_key', 'wrong', 's2'),
            ('done', 'current_step_key', None, 's2'),
            ('new', 'workflow_template_id', 'invented', None),
            ('new', 'current_step_key', 'invented', None),
        ):
            with self.subTest(task=task, field=field, altered=altered):
                with contextlib.closing(sqlite3.connect(self.dst)) as target, target:
                    target.execute(f"UPDATE tasks SET {field}=? WHERE id=?", (altered, task))
                report = self.check()
                self.assertEqual(report['verdict'], 'BLOCK', report)
                self.assertIn('TASK_CHANGED:' + task, report['issues'])
                self.assertFalse(report['resume_authorized'])
                with contextlib.closing(sqlite3.connect(self.dst)) as target, target:
                    target.execute(f"UPDATE tasks SET {field}=? WHERE id=?", (expected, task))
                self.assertEqual(self.check()['verdict'], 'CLEAR_COMPARISON_ONLY')


if __name__ == '__main__':
    unittest.main(verbosity=2)
