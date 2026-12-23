"""Independent consumer run only against a fresh private fixture. No socket/model/GitHub/Oracle."""
from pathlib import Path
import unittest, contextlib, sqlite3, json
from unittest.mock import patch
import test_request_continuity as t
import chat
import qualification_restore as restoration

class RestoredContinuity(unittest.TestCase):
    setUp = t.ContinuityTests.setUp
    _cleanup_chat = t.ContinuityTests._cleanup_chat
    send = t.ContinuityTests.send
    token = t.ContinuityTests.token
    model = t.ContinuityTests.model
    row = t.ContinuityTests.row
    p0 = t.ContinuityTests.p0
    read = t.ContinuityTests.read

    def test_quiescent_rehearsal_preserves_original_receipts_and_no_project_rights(self):
        calls=[]
        def extract(messages,**kwargs):
            i=len(calls); calls.append(i)
            pid=i//3; step=i%3
            if step==0:
                value=t.fixtures._step_json('read',path=('MANDAT.md','STATE.md')[pid],start_line=1,max_lines=3)
            elif step==1:
                value=t.fixtures._step_json('finalize',reason='Source originale lue')
            else:
                claim=('Budget additionnel : 0 EUR.','Projet B actif en lecture seule.')[pid]
                value=json.dumps(dict(observed_facts=[dict(claim=claim,citations=[1])],unknowns=[],risks=[],recommendation='Conserver le fait cité [1].'))
            return value,{},t.fixtures.P0MissionsTests._model_identity(self)
        chat.generate=extract;a=self.send('jarvis');b=self.send('pilot-b')
        self.assertTrue(chat.process());self.assertTrue(chat.process());self.assertFalse(chat.process())
        aread,bread=self.read(a),self.read(b)
        for view in (aread,bread):
            self.assertEqual(len(view['receipt']['citations']),1,view['answer']); self.assertEqual(view['receipt']['citations'][0]['number'],1)
        chat.admin('withdraw-project-read','pilot-b')
        token=self.token()
        with chat.tx() as db, self.assertRaises(chat.Reject):chat.display(db,chat.authorize(db,token),b['cid'])
        # Release only this fixture's persistence/root; no existing instance is read or touched.
        self.store_cm.__exit__(None,None,None); self.store_cm=contextlib.nullcontext()
        dest=self.root/'rehearsal'
        self.assertFalse(dest.exists())
        print("HERMES_COLD_TOP="+repr(sorted((p.name,p.is_dir()) for p in (self.home/"hermes").iterdir())))
        print("HERMES_COLD_CACHE="+repr(sorted((str(p.relative_to(self.home/"hermes")),p.is_dir()) for p in (self.home/"hermes"/"cache").rglob("*"))))
        result=restoration.rehearse(self.home,dest)
        self.assertEqual(len(calls),6);self.assertEqual(json.loads((dest/'projects.json').read_text()),json.loads((self.home/'projects.json').read_text()))
        with contextlib.ExitStack() as st, patch.object(chat,'HOME',dest):
            c=st.enter_context(contextlib.closing(sqlite3.connect((dest/'control.db').as_uri()+'?mode=ro',uri=True))); c.row_factory=sqlite3.Row
            h=st.enter_context(contextlib.closing(sqlite3.connect((dest/'hermes/state.db').as_uri()+'?mode=ro',uri=True)));h.row_factory=sqlite3.Row
            for data,view in ((a,aread),(b,bread)):
                r=c.execute('SELECT * FROM turns WHERE tid=?',(data['tid'],)).fetchone(); receipt=json.loads(r['receipt'])
                self.assertEqual(view['receipt'],receipt)
                msgs=h.execute('SELECT * FROM messages WHERE session_id=? AND active=1 AND compacted=0 ORDER BY id',(data['cid'],)).fetchall(); self.assertEqual(len(msgs),2)
                # Native SQLite stores JSON scalar strings directly (structured values use a prefix).
                chat.verify_turn_continuity(r,receipt,dict(msgs[0]),dict(msgs[1]));self.assertEqual(msgs[1]['content'],view['answer'])
            for table in ('clients','tickets','project_reads'):
                self.assertEqual(c.execute('SELECT count(*) FROM '+table).fetchone()[0],0)
            self.assertTrue((dest/'STOP').exists()); self.assertEqual(c.execute('SELECT count(*) FROM turns WHERE status="done"').fetchone()[0],2)
        print(json.dumps({'sample':'2 independent project turns','outcome':'same stored receipts and native messages','citations_and_original_slices_recovered':2,'model_calls_before_restore':6,'model_calls_after_restore':len(calls),'restored_grants':0},sort_keys=True))

if __name__=='__main__':unittest.main()
