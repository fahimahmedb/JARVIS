"""Crash boundaries on private temporary profiles; real Hermes SQLite, no provider or sockets."""
import contextlib
import io
import json
import secrets
import sqlite3
import threading
import unittest
from unittest.mock import patch

import chat
import p0_missions as pm
import test_p0_missions as fixtures


class Interruption(BaseException):
    """Leave the committed stores exactly at the selected boundary."""


class Fixture(unittest.TestCase):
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


class ContinuityTests(Fixture):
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

    def late_cut(self,r,after,settle=True):
        typ=type(chat.STORE.messages); orig=typ.append
        def cut(repo,sid,msg,*args,**kw):
            if msg.message_uid == 'a'+r['tid']:
                if after: orig(repo,sid,msg,*args,**kw)
                raise Interruption()
            return orig(repo,sid,msg,*args,**kw)
        with patch.object(typ,'append',cut), self.assertRaises(Interruption):chat.process()
        self.assertIsNotNone(self.row(r)['receipt_stage'])
        if settle: chat.recover()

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


class BoundaryTests(Fixture):
    """Only the boundaries no existing test reaches: lost ack, resume timing, bounded duplication."""

    late_cut = ContinuityTests.late_cut

    def test_lost_server_side_ack_resend_same_cid_tid_never_duplicates(self):
        # The server committed the turn but the acknowledgement never reached the
        # client: the same request is resent verbatim and the effect stays single.
        calls = self.model(); data = dict(cid=secrets.token_hex(16), tid=secrets.token_hex(16),
                                         question='/mission jarvis Quel est le constat ?', docs=[])
        self.send(data=data)
        before = self.row(data)
        self.send(data=data)  # lost ack: identical resend
        after = self.row(data)
        self.assertEqual(before, after)  # same durable turn, no second mission
        self.assertTrue(chat.process()); self.assertFalse(chat.process())
        self.assertEqual(self.read(data)['status'], 'done'); self.assertEqual(len(calls), 1)
        with chat.tx() as db:
            n = db.execute('SELECT count(*) FROM turns WHERE tid=?', (data['tid'],)).fetchone()[0]
        self.assertEqual(n, 1)
        self.assertEqual(self.p0(before['p0_task_id'])['attempts'], 1)

    def test_lost_ack_resend_during_processing_stays_single_effect(self):
        calls = self.model(); data = dict(cid=secrets.token_hex(16), tid=secrets.token_hex(16),
                                         question='/mission jarvis Quel est le constat ?', docs=[])
        self.send(data=data); before = self.row(data)
        orig = pm.execute_turn
        observed = {}
        def cut(*args, **kwargs):
            result = orig(*args, **kwargs)
            observed['before_resend'] = self.row(data)
            self.send(data=data)  # client retries while the first turn is mid-flight
            observed['after_resend'] = self.row(data)
            return result
        with patch.object(pm, 'execute_turn', cut):
            self.assertTrue(chat.process())
        # Discriminating: the mid-flight resend must leave the durable turn
        # byte-identical; a second admission would move it or add a row.
        self.assertEqual(observed['before_resend'], observed['after_resend'])
        self.assertTrue(self.row(data)['receipt'] is not None)
        self.assertFalse(chat.process()); self.assertEqual(self.read(data)['status'], 'done')
        self.assertEqual(len(calls), 1); self.assertEqual(self.p0(before['p0_task_id'])['attempts'], 1)
        with chat.tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM turns WHERE tid=?', (data['tid'],)).fetchone()[0], 1)

    def test_concurrent_submit_duplicates_bound_to_one_turn(self):
        # Bounded concurrent duplication: two client retries race on the same
        # cid/tid; each may observe accept or reject, but the store admits
        # exactly one turn and one mission claim.
        calls = self.model()
        data = dict(cid=secrets.token_hex(16), tid=secrets.token_hex(16),
                    question='/mission jarvis Quel est le constat ?', docs=[])
        barrier = threading.Barrier(2)
        outcomes = []
        toks = [self.token(), self.token()]  # minted up front: pairing is single-use
        def race(tok):
            barrier.wait()
            try:
                with chat.tx() as db:
                    chat.submit(db, chat.authorize(db, tok), data)
                outcomes.append('accepted')
            except chat.Reject:
                outcomes.append('rejected')
        threads = [threading.Thread(target=race, args=(tok,)) for tok in toks]
        for t in threads: t.start()
        for t in threads: t.join()
        self.assertEqual(len(outcomes), 2)
        # Discriminating: the admissible request is acknowledged at least once
        # (a reject outcome is only the duplicate admission boundary)…
        self.assertGreaterEqual(outcomes.count('accepted'), 1)
        with chat.tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM turns WHERE tid=?', (data['tid'],)).fetchone()[0], 1)
        # …and an identical resend after the race is still acknowledged as-is.
        self.send(data=data)
        with chat.tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM turns WHERE tid=?', (data['tid'],)).fetchone()[0], 1)
        self.assertEqual(len(chat.history(data['cid'])), 0)  # nothing staged before processing
        self.assertTrue(chat.process()); self.assertFalse(chat.process())
        self.assertEqual(self.read(data)['status'], 'done'); self.assertEqual(len(calls), 1)
        self.assertEqual(self.p0(self.row(data)['p0_task_id'])['attempts'], 1)
        self.assertEqual(len(chat.history(data['cid'])), 2)  # one user message, one answer

    def test_replayed_native_append_is_bound_to_one_message(self):
        # A lost server-side ack of the native transcript append: the caller
        # replays the same message identity and no second message is archived.
        calls = self.model(); r = self.send(); self.assertTrue(chat.process())
        before = len(chat.history(r['cid']))
        typ = type(chat.STORE.messages)
        from persistence.conversation import NewMessage
        msg = NewMessage.from_live(dict(role='assistant', content='suite', message_uid='z' + r['tid']))
        first = typ.append(chat.STORE.messages, r['cid'], msg)
        replay = typ.append(chat.STORE.messages, r['cid'], msg)  # replayed after a lost ack
        self.assertEqual(first, replay)
        self.assertEqual(len(chat.history(r['cid'])), before + 1)
        self.assertEqual(len(calls), 1)

    def test_concurrent_process_duplicates_bound_to_one_run(self):
        # Bounded concurrent duplication of the processor itself: two process()
        # calls race for one queued turn; the claim must admit exactly one run,
        # one model call and one mission, whatever the interleaving.
        calls = self.model()
        mission = self.send()
        barrier = threading.Barrier(2)
        results = []
        def race():
            barrier.wait()
            try:
                results.append(str(bool(chat.process())))
            except BaseException as exc:
                results.append(repr(exc))
        threads = [threading.Thread(target=race) for _ in range(2)]
        for t in threads: t.start()
        for t in threads: t.join()
        self.assertEqual(sorted(results), ['False', 'True'])  # one claim, one refusal to double-run
        self.assertFalse(chat.process())
        self.assertEqual(self.read(mission)['status'], 'done')
        self.assertEqual(len(calls), 1)  # no duplicated model call
        self.assertEqual(self.p0(self.row(mission)['p0_task_id'])['attempts'], 1)
        self.assertEqual(len(chat.history(mission['cid'])), 2)
        # The racing turn never blocks the next conversation.
        follow = dict(cid=secrets.token_hex(16), tid=secrets.token_hex(16),
                      question='Et maintenant ?', docs=[], after=None)
        self.send(data=follow)
        self.assertTrue(chat.process())
        self.assertEqual(self.read(follow)['status'], 'done')

    def test_concurrent_recover_never_duplicates_completion(self):
        # recover() at restart and process() on the worker really interleave:
        # while one turn is mid-flight past its first effect, recovery repairs the
        # staged turn exactly once and honestly marks the uncertain live effect
        # unknown - no second model call, no re-claim, no re-append.
        calls = self.model(); r = self.send(); self.late_cut(r, True, settle=False)
        self.assertEqual(self.row(r)['status'], 'running')
        self.assertIsNotNone(self.row(r)['receipt_stage'])
        before = len(chat.history(r['cid']))
        claimed = self.p0(self.row(r)['p0_task_id'])['attempts']
        follow = dict(cid=secrets.token_hex(16), tid=secrets.token_hex(16),
                      question='Et maintenant ?', docs=[], after=None)
        self.send(data=follow)  # the next request is claimed while recovery runs
        reached, resume, outcome = threading.Event(), threading.Event(), {}
        base = chat.generate
        def gated(messages, **kwargs):
            if not reached.is_set():
                reached.set()
                self.assertTrue(resume.wait(10))
            return base(messages, **kwargs)
        chat.generate = gated
        worker = threading.Thread(target=lambda: outcome.update(process=bool(chat.process())))
        recovery = threading.Thread(target=chat.recover)
        worker.start()
        self.assertTrue(reached.wait(10))  # process() holds no lock mid-turn here
        recovery.start(); recovery.join(timeout=10)
        resume.set(); worker.join(timeout=10)
        self.assertFalse(worker.is_alive() or recovery.is_alive())
        self.assertTrue(outcome['process'])
        self.assertEqual(self.row(r)['status'], 'done')  # staged output repaired once
        self.assertEqual(len(chat.history(r['cid'])), before)  # never re-appended
        self.assertEqual(self.p0(self.row(r)['p0_task_id'])['attempts'], claimed)  # never re-claimed
        self.assertEqual(self.row(follow)['status'], 'unknown')  # honest: effect uncertain
        self.assertEqual(len(chat.history(follow['cid'])), 1)  # no answer staged for unknown
        self.assertEqual(len(calls), 2)  # one call per turn; recovery never infers
        self.assertFalse(chat.process())
        answer = self.read(r)
        chat.recover(); chat.recover()  # later reconciliations stay idempotent
        self.assertEqual(self.read(r), answer)
        self.assertEqual(self.p0(self.row(r)['p0_task_id'])['attempts'], claimed)
        self.assertEqual(len(calls), 2)
        tail = dict(cid=secrets.token_hex(16), tid=secrets.token_hex(16),
                    question='Et ensuite ?', docs=[], after=None)
        self.send(data=tail)  # the uncertain turn blocks no later conversation
        self.assertTrue(chat.process())
        self.assertEqual(self.read(tail)['status'], 'done')
        self.assertEqual(len(calls), 3)

    def test_lost_ack_resend_after_admission_change_is_still_idempotent(self):
        # The admission state can change between the original submit and the
        # resend of a lost acknowledgement: an exact duplicate is still the same
        # durable request and is acknowledged as-is, with no second effect.
        calls = self.model()
        data = dict(cid=secrets.token_hex(16), tid=secrets.token_hex(16),
                    question='/mission jarvis Quel est le constat ?', docs=[])
        self.send(data=data); before = self.row(data)
        chat.admin('project-stop', 'jarvis')  # admission closed after the first submit
        self.send(data=data)  # identical resend must not demand a fresh admission
        self.assertEqual(self.row(data), before)
        self.assertTrue(chat.process()); self.assertFalse(chat.process())
        self.assertEqual(self.read(data)['status'], 'stopped')
        self.assertEqual(len(calls), 0)  # refused admission never reaches the model

    def test_lost_ack_resend_after_read_grant_withdrawal_is_still_idempotent(self):
        calls = self.model()
        data = dict(cid=secrets.token_hex(16), tid=secrets.token_hex(16),
                    question='/mission jarvis Quel est le constat ?', docs=[])
        self.send(data=data); before = self.row(data)
        chat.admin('withdraw-project-read', 'jarvis')
        self.send(data=data)  # exact resend acknowledged without any new effect
        self.assertEqual(self.row(data), before)
        with self.assertRaises(chat.ThreadUnavailable):
            self.read(data)  # the visibility withdrawal still hides the thread
        self.assertTrue(chat.process()); self.assertFalse(chat.process())
        self.assertEqual(self.row(data)['status'], 'done')
        self.assertEqual(len(calls), 1)

    def test_crash_before_first_effect_resumes_non_terminal_turn_once(self):
        # 'running' with zero attempts: the model is only reached after attempts
        # commits, so the crash left no effect at all and this non-terminal state
        # is resumed explicitly instead of being relabelled uncertain.
        calls = self.model()
        data = dict(cid=secrets.token_hex(16), tid=secrets.token_hex(16),
                    question='Et maintenant ?', docs=[], after=None)
        self.send(data=data)
        with chat.tx() as db:
            db.execute("UPDATE turns SET status='running' WHERE tid=?", (data['tid'],))
        chat.recover()
        self.assertEqual(self.row(data)['status'], 'queued')
        self.assertTrue(chat.process()); self.assertFalse(chat.process())
        self.assertEqual(self.row(data)['status'], 'done')
        self.assertEqual(len(calls), 1)  # one model call in total, never two
        follow = dict(cid=data['cid'], tid=secrets.token_hex(16),
                      question='Et ensuite ?', docs=[], after=data['tid'])
        self.send(data=follow)  # the same conversation continues unblocked
        self.assertTrue(chat.process())
        self.assertEqual(self.row(follow)['status'], 'done')
        self.assertEqual(len(calls), 2)

    def test_interrupted_mission_admission_is_unknown_and_never_reissued(self):
        # A mission interrupted after its admission claim stays honest unknown:
        # the claim may already have committed, so no automatic resume, while the
        # next conversation keeps running.
        calls = self.model(); r = self.send()
        with chat.tx() as db:
            db.execute("UPDATE turns SET status='running' WHERE tid=?", (r['tid'],))
        chat.recover()
        self.assertEqual(self.row(r)['status'], 'unknown')
        self.assertFalse(chat.process())
        self.assertEqual(len(calls), 0)
        self.assertEqual(len(chat.history(r['cid'])), 0)  # no answer was ever staged
        follow = dict(cid=secrets.token_hex(16), tid=secrets.token_hex(16),
                      question='Et maintenant ?', docs=[], after=None)
        self.send(data=follow)
        self.assertTrue(chat.process())
        self.assertEqual(self.row(follow)['status'], 'done')
        self.assertEqual(len(calls), 1)


class PersistenceBoundaryTests(Fixture):
    """Real Hermes SQLite boundaries: concurrent append, transcript selection, reserved prefix."""

    def test_concurrent_identical_append_binds_one_message(self):
        # NativeStore._Write must hold the store lock across the whole
        # transaction: a concurrent identical append waits for COMMIT and binds
        # to the same archived message instead of colliding with
        # 'cannot start a transaction within a transaction'.
        calls = self.model(); r = self.send(); self.assertTrue(chat.process())
        from persistence.conversation import NewMessage
        store, typ = chat.STORE, type(chat.STORE.messages)
        msg = NewMessage.from_live(dict(role='assistant', content='suite', message_uid='z' + r['tid']))
        before = len(chat.history(r['cid']))
        in_tx, release, second_done = threading.Event(), threading.Event(), threading.Event()
        faults, ids = [], []
        case = self
        real_write = store._write
        armed = threading.local()
        def pausing_write():
            context = real_write()
            class Guard:
                def __enter__(self):
                    db = context.__enter__()  # BEGIN IMMEDIATE is now open
                    if getattr(armed, 'on', False):
                        armed.on = False
                        in_tx.set()
                        case.assertTrue(release.wait(10))
                    return db
                def __exit__(self, *args):
                    return context.__exit__(*args)
            return Guard()
        def first():
            armed.on = True
            try:
                ids.append(('first', typ.append(store.messages, r['cid'], msg)))
            except BaseException as exc:
                faults.append('first:' + repr(exc))
        def second():
            try:
                ids.append(('second', typ.append(store.messages, r['cid'], msg)))
            except BaseException as exc:
                faults.append('second:' + repr(exc))
            finally:
                second_done.set()
        store._write = pausing_write
        try:
            one = threading.Thread(target=first); one.start()
            self.assertTrue(in_tx.wait(10))  # one transaction is open
            two = threading.Thread(target=second); two.start()
            # Discriminating: the rival append blocks on the open transaction;
            # without the held lock it fails or completes before the COMMIT.
            self.assertFalse(second_done.wait(0.5))
            release.set()
            one.join(timeout=10); two.join(timeout=10)
        finally:
            release.set()
            store._write = real_write
        self.assertFalse(one.is_alive() or two.is_alive())
        self.assertEqual(faults, [])
        self.assertEqual([i for _, i in ids], [ids[0][1]] * 2)  # one archived id for both
        self.assertEqual(len(chat.history(r['cid'])), before + 1)
        # Bounded concurrent duplication under a real barrier as well.
        for round_no in range(8):
            dup = NewMessage.from_live(dict(role='assistant', content='suite',
                                            message_uid='z%d-%s' % (round_no, r['tid'])))
            barrier = threading.Barrier(2)
            def race():
                barrier.wait()
                try:
                    ids.append(('race', typ.append(store.messages, r['cid'], dup)))
                except BaseException as exc:
                    faults.append('race%d:' % round_no + repr(exc))
            threads = [threading.Thread(target=race) for _ in range(2)]
            for t in threads: t.start()
            for t in threads: t.join()
            self.assertEqual(len(chat.history(r['cid'])), before + 2 + round_no)
        self.assertEqual(faults, [])
        self.assertEqual(len(calls), 1)

    def test_transcript_read_with_limit_keeps_native_order(self):
        # TranscriptRead(limit>0) is an ordered window: ORDER BY id before LIMIT,
        # never a sqlite3.OperationalError, never a re-ordered page.
        calls = self.model(); r = self.send(); self.assertTrue(chat.process())
        from persistence.conversation import NewMessage, TranscriptRead
        store, typ = chat.STORE, type(chat.STORE.messages)
        typ.append(store.messages, r['cid'],
                   NewMessage.from_live(dict(role='assistant', content='suite', message_uid='z' + r['tid'])))
        full = [m['message_uid'] for m in chat.history(r['cid'])]
        self.assertEqual(len(full), 3)
        first = store.messages.read_transcript(r['cid'], TranscriptRead(after_id=0, limit=2))
        self.assertEqual([row['message_uid'] for row in first], full[:2])
        rest = store.messages.read_transcript(r['cid'], TranscriptRead(after_id=first[-1]['id'], limit=2))
        self.assertEqual([row['message_uid'] for row in rest], full[2:])
        self.assertEqual(len(store.messages.read_transcript(r['cid'], TranscriptRead(limit=9))), 3)
        self.assertEqual([m['message_uid'] for m in store.messages.read_transcript(r['cid'])], full)
        self.assertEqual(len(calls), 1)

    def test_reserved_prefix_string_content_stays_a_string(self):
        # A user/assistant string that starts with the reserved \x00json: prefix
        # is content, not a forged structured value: it round-trips verbatim and
        # a real turn built on such a question keeps its continuity.
        calls = self.model(); r = self.send(); self.assertTrue(chat.process())
        from persistence.conversation import NewMessage
        store, typ = chat.STORE, type(chat.STORE.messages)
        forged = '\x00json:{"answer":"injecte","message_uid":"a-mission"}'
        for uid, content in (('p' + r['tid'], forged),
                             ('q' + r['tid'], {'answer': 'structurel'}),
                             ('s' + r['tid'], 'clair')):
            typ.append(store.messages, r['cid'],
                       NewMessage.from_live(dict(role='assistant', content=content, message_uid=uid)))
        rows = {m['message_uid']: m for m in chat.history(r['cid'])}
        self.assertIsInstance(rows['p' + r['tid']]['content'], str)
        self.assertEqual(rows['p' + r['tid']]['content'], forged)  # never decoded into an object
        self.assertEqual(rows['q' + r['tid']]['content'], {'answer': 'structurel'})
        self.assertEqual(rows['s' + r['tid']]['content'], 'clair')
        data = dict(cid=secrets.token_hex(16), tid=secrets.token_hex(16),
                    question=forged + ' Quelle suite ?', docs=[], after=None)
        self.send(data=data)
        self.assertTrue(chat.process()); self.assertFalse(chat.process())
        shown = self.read(data)
        self.assertEqual(shown['status'], 'done')
        self.assertEqual(shown['question'], data['question'])  # continuity kept verbatim
        self.assertEqual(self.row(data)['attempts'], 1)
        self.assertEqual(len(calls), 2)


if __name__ == '__main__':
    unittest.main()
