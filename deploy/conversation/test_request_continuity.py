"""Crash boundaries on private temporary profiles; real Hermes SQLite, no provider or sockets."""
import contextlib
import io
import json
import secrets
import sqlite3
import unittest
from unittest.mock import patch

import chat
import p0_missions as pm
import test_p0_missions as fixtures


class Interruption(BaseException):
    """Leave the committed stores exactly at the selected boundary."""


class ContinuityTests(unittest.TestCase):
    setUp = fixtures.P0MissionsTests.setUp
    _cleanup_chat = fixtures.P0MissionsTests._cleanup_chat

    def token(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            chat.admin('pair')
        with chat.tx() as db:
            return chat.login(db, buf.getvalue().strip())

    def send(self, project='jarvis', data=None):
        data = data or dict(cid=secrets.token_hex(16), tid=secrets.token_hex(16),
                            question=f'/mission {project} Quel est le constat ?', docs=[])
        tok = self.token()
        with chat.tx() as db:
            chat.submit(db, chat.authorize(db, tok), data)
            # Close A: remove its client session only, leave the durable turn untouched.
            db.execute('DELETE FROM clients WHERE hash=?',(chat.sha(tok),))
        return data

    def row(self, data):
        with chat.tx() as db:
            return dict(db.execute('SELECT * FROM turns WHERE tid=?',(data['tid'],)).fetchone())

    def p0(self, task):
        with pm.open_store(self.home) as store:
            return dict(store.db.execute('SELECT * FROM tasks WHERE id=?',(task,)).fetchone())

    def model(self):
        calls = []
        def answer(messages,**kwargs):
            calls.append(1)
            return fixtures._step_json('abstain',reason='Aucune pièce décisive'), {}, fixtures.P0MissionsTests._model_identity(self)
        chat.generate = answer
        return calls

    def read(self, data):
        token = self.token()  # independent currently authorized identity on B
        with chat.tx() as db:
            return chat.display(db,chat.authorize(db,token), data['cid'])['turns'][0]

    def test_revision_and_original_three_store_receipt_survive_head_movement(self):
        calls=self.model(); request=self.send(); before=self.row(request)
        self.assertEqual(before['mission_commit'],self.commit_a)
        (self.repo_a/'NEW.txt').write_text('nouvel état')
        fixtures._git(self.repo_a,'add','NEW.txt');fixtures._git(self.repo_a,'commit','-qm','Nouveau HEAD')
        self.assertNotEqual(fixtures._git(self.repo_a,'rev-parse','HEAD'),self.commit_a)
        self.assertTrue(chat.process()); self.assertFalse(chat.process()); self.assertEqual(len(calls),1)
        original=self.read(request); chat.recover(); self.send(data=request)
        self.assertFalse(chat.process()); self.assertEqual(self.read(request),original)
        self.assertEqual(original['receipt']['mission_commit'],before['mission_commit'])
        self.assertEqual(original['receipt']['p0_task_id'],before['p0_task_id'])
        self.assertEqual(self.p0(before['p0_task_id'])['attempts'],1); self.assertEqual(len(calls),1)

    def test_restart_after_native_submit_before_claim_resumes_same_unstarted_task(self):
        calls=self.model(); r=self.send(); task=self.row(r)['p0_task_id']
        with patch.object(pm.Store,'claim',side_effect=Interruption), self.assertRaises(Interruption):
            chat.process()
        self.assertEqual(self.row(r)['status'],'queued'); self.assertEqual(self.p0(task)['attempts'],0)
        chat.recover()
        with patch.object(pm.Store,'submit',side_effect=AssertionError('no resubmit')):
            self.assertTrue(chat.process())
        self.assertEqual(self.row(r)['status'],'done'); self.assertEqual(len(calls),1)

    def test_restart_after_claim_before_control_commit_never_reissues(self):
        calls=self.model(); r=self.send(); task=self.row(r)['p0_task_id']; orig=pm.Store.claim
        def cut(store,*args,**kwargs):
            self.assertEqual(orig(store,*args,**kwargs)['id'],task); raise Interruption()
        with patch.object(pm.Store,'claim',cut), self.assertRaises(Interruption):chat.process()
        self.assertEqual(self.row(r)['status'],'queued');self.assertEqual(self.p0(task)['status'],'LEASED')
        chat.recover();self.assertTrue(chat.process());self.assertFalse(chat.process())
        self.assertEqual(self.row(r)['status'],'unknown');self.assertEqual(self.p0(task)['status'],'BLOCK');self.assertFalse(calls)

    def test_crash_after_terminal_p0_before_staging_preserves_unknown_and_next_turn(self):
        calls=self.model(); r=self.send(); task=self.row(r)['p0_task_id']; orig=pm.execute_turn
        def cut(*args,**kwargs):
            orig(*args,**kwargs);raise Interruption()
        with patch.object(pm,'execute_turn',cut), self.assertRaises(Interruption):chat.process()
        self.assertEqual(self.p0(task)['status'],'DONE_VERIFIED');chat.recover()
        self.assertEqual(self.read(r)['status'],'unknown');self.send(data=r);self.assertFalse(chat.process())
        q=self.send();self.assertTrue(chat.process());self.assertEqual(self.read(q)['status'],'done');self.assertEqual(len(calls),2)

    def late_cut(self,r,after):
        typ=type(chat.STORE.messages); orig=typ.append
        def cut(repo,sid,msg,*args,**kw):
            if msg.message_uid == 'a'+r['tid']:
                if after: orig(repo,sid,msg,*args,**kw)
                raise Interruption()
            return orig(repo,sid,msg,*args,**kw)
        with patch.object(typ,'append',cut), self.assertRaises(Interruption):chat.process()
        self.assertIsNotNone(self.row(r)['receipt_stage']);chat.recover()

    def test_archived_native_answer_repairs_control_without_provider_or_append(self):
        calls=self.model(); r=self.send();self.late_cut(r,True)
        self.assertEqual(self.row(r)['status'],'done'); answer=self.read(r)
        chat.recover();self.assertFalse(chat.process());self.assertEqual(self.read(r),answer)
        self.assertEqual(len(calls),1);self.assertEqual(len(chat.history(r['cid'])),2)

    def test_staged_metadata_without_native_answer_remains_unknown(self):
        calls=self.model();r=self.send();self.late_cut(r,False)
        self.assertEqual(self.read(r)['status'],'unknown');self.assertFalse(chat.process())
        self.assertEqual(len(calls),1);self.assertEqual(len(chat.history(r['cid'])),1)

    def test_fair_pending_wait_does_not_consume_or_freeze_independent_work(self):
        calls=self.model();a=self.send();b=self.send('pilot-b')
        with pm.open_store(self.home) as store:
            _,fixtures_dir=pm.store_paths(self.home);h=pm._write_fixture_immutable(fixtures_dir,'foreign.txt',b'pending')
            foreign=store.submit('jarvis','sha256','foreign.txt',h,h,label='foreign',priority=100)['task_id']
        self.assertTrue(chat.process());self.assertEqual(self.read(b)['status'],'done')
        self.assertEqual(self.row(a)['status'],'queued');self.assertEqual(self.p0(foreign)['attempts'],0)
        self.assertFalse(chat.process());self.assertFalse(chat.history(a['cid']));self.assertEqual(len(calls),1)
        # The legitimate owner handles its own work; candidate never consumes it.
        with pm.open_store(self.home) as store:
            lease=store.claim(owner='fixture-owner',allowed_projects=('jarvis',),_required_task_id=foreign)
            store.finish(lease,pm.observe(store.fixtures,'sha256','foreign.txt'))
        self.assertTrue(chat.process());self.assertEqual(self.read(a)['status'],'done');self.assertEqual(len(calls),2)

    def test_completed_view_detects_missing_p0_evidence_without_writing_any_receipt(self):
        calls=self.model();r=self.send();chat.process();self.assertEqual(self.read(r)['status'],'done')
        path,_=pm.store_paths(self.home)
        with contextlib.closing(sqlite3.connect(path)) as db:
            db.execute('DELETE FROM receipts'); db.commit()
        with self.assertRaises(chat.Reject):self.read(r)
        self.assertFalse(chat.process());self.assertEqual(len(calls),1)
        with contextlib.closing(sqlite3.connect(path)) as db:self.assertEqual(db.execute('SELECT count(*) FROM receipts').fetchone()[0],0)

    def test_completed_view_refuses_incomplete_citation_ledger(self):
        calls=self.model();r=self.send();chat.process();self.assertEqual(self.read(r)['status'],'done')
        with chat.tx() as db:
            record=json.loads(db.execute('SELECT receipt FROM turns WHERE tid=?',(r['tid'],)).fetchone()[0])
            record.pop('citations');db.execute('UPDATE turns SET receipt=? WHERE tid=?',(pm.canonical(record),r['tid']))
        with self.assertRaises(chat.Reject):self.read(r)
        self.assertFalse(chat.process());self.assertEqual(len(calls),1)

    def test_archived_evidence_from_git_is_read_without_reopening_project(self):
        calls=[]
        def answer(messages,**kwargs):
            calls.append(1)
            if len(calls)==1:
                value=fixtures._step_json('read',path='MANDAT.md',start_line=1,max_lines=1)
            else:
                value=fixtures._step_json('abstain',reason='Source insuffisante')
            return value,{},fixtures.P0MissionsTests._model_identity(self)
        chat.generate=answer;r=self.send();self.assertTrue(chat.process());record=self.read(r)
        self.assertEqual(len(record['receipt']['verified_sources']),1)
        with patch.object(pm.ReadOnlyGitProject,'__init__',side_effect=AssertionError('no live Git to read archive')):
            self.assertEqual(self.read(r),record)
        self.assertFalse(chat.process());self.assertEqual(len(calls),2)
