"""Independent consumer run only against a fresh private fixture. No socket/model/GitHub/Oracle."""
from pathlib import Path
import unittest, contextlib, sqlite3, json, sys
from unittest.mock import patch
import test_request_continuity as t
import chat
import learning
import skills_runtime as runtime
import workshop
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
        packets={}
        with chat.tx() as db:
            for data,view in ((a,aread),(b,bread)):
                self.assertEqual(len(view['receipt']['citations']),1,view['answer']); self.assertEqual(view['receipt']['citations'][0]['number'],1)
                packet=learning.verified_packet(db,1,data['tid']);packets[data['tid']]=packet
                claim=view['receipt']['decision_evidence']['claims'][0]
                self.assertEqual(packet['claims'][0]['text'],claim['text'])
                witness=packet['claims'][0]['witnesses'][0]
                self.assertEqual(witness['commit'],view['receipt']['mission_commit'])
                self.assertEqual((witness['line'],witness['start_byte'],witness['end_byte']),(claim['witnesses'][0]['line'],claim['witnesses'][0]['start_byte'],claim['witnesses'][0]['end_byte']))
                self.assertEqual(packet['project_truth'],'UNKNOWN')
        native=chat.history(a['cid'])
        with patch.object(chat,'history',return_value=native+[native[-1]]):
            with chat.tx() as db,self.assertRaises(learning.Unknown):learning.verified_packet(db,1,a['tid'])
        # Each targeted mutation is canonical and local; the original archive is restored immediately.
        for mutation in ('wrong_citation','unsourced_fact','unverified_model','wrong_model','wrong_model_sha','contradictory_facts'):
            with chat.tx() as db:
                original=db.execute('SELECT receipt FROM turns WHERE tid=?',(a['tid'],)).fetchone()[0]
                changed=json.loads(original)
                if mutation=='wrong_citation':changed['decision_evidence']['claims'][0]['witnesses'][0]['source_number']=2
                elif mutation=='unsourced_fact':changed['decision_evidence']['claims'][0]['text']='Fait non sourcé.'
                elif mutation=='contradictory_facts':changed['decision_evidence']['claims'].append(dict(text='Contrefait opposé.',witnesses=[dict(changed['decision_evidence']['claims'][0]['witnesses'][0])]))
                elif mutation=='unverified_model':changed.update(model=None,model_evidence='unverified')
                elif mutation=='wrong_model':changed['model']='autre-modele'
                else:changed['expected_model_sha256']='0'*64
                db.execute('UPDATE turns SET receipt=? WHERE tid=?',(t.pm.canonical(changed),a['tid']))
            with chat.tx() as db,self.assertRaises(learning.Unknown):learning.verified_packet(db,1,a['tid'])
            with chat.tx() as db:db.execute('UPDATE turns SET receipt=? WHERE tid=?',(original,a['tid']))
        # Consume the actual P0 packet through the workshop, without mocking its verifier.
        request=dict(target='bilan',id='e'*32,auto=False,learn_from=a['tid'])
        plan=dict(target='bilan',blocks=['acquis','reste','action','source'],verb='Vérifier')
        def propose(messages,response_schema=None):
            value=runtime.encode(plan) if response_schema else 'Exemple de référence.'
            return value,{'total_tokens':12},t.fixtures.P0MissionsTests._model_identity(self)
        chat.generate=propose
        with patch.object(chat,'ready',return_value=True):
            with chat.tx() as db:workshop.request(db,1,request)
            self.assertTrue(workshop.step(chat))
        with chat.tx() as db:
            original=db.execute('SELECT receipt FROM turns WHERE tid=?',(a['tid'],)).fetchone()[0];changed=json.loads(original)
            changed['decision_evidence']['claims'][0]['text']='Mutation avant promotion.'
            db.execute('UPDATE turns SET receipt=? WHERE tid=?',(t.pm.canonical(changed),a['tid']))
        with chat.tx() as db,self.assertRaises(workshop.Blocked):workshop.decide(db,1,dict(action='publish',id=request['id']))
        with chat.tx() as db:
            db.execute('UPDATE turns SET receipt=? WHERE tid=?',(original,a['tid']))
        with chat.tx() as db:workshop.decide(db,1,dict(action='publish',id=request['id']))
        with chat.tx() as db:
            self.assertEqual(workshop.get(db,1,request['id'])['status'],'live')
            changed=json.loads(original);changed['decision_evidence']['claims'][0]['witnesses'][0]['line']=99
            db.execute('UPDATE turns SET receipt=? WHERE tid=?',(t.pm.canonical(changed),a['tid']))
            self.assertIsNone(workshop.resolve(db,1,'/jalon M05',runtime.frozen_docs('M05')))
            db.execute('UPDATE turns SET receipt=? WHERE tid=?',(original,a['tid']))
            self.assertEqual(workshop.get(db,1,request['id'])['status'],'rolled_back')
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
            with chat.open_persistence(chat.profile_scope(home=dest/'hermes'),eager=True) as native,patch.object(chat,'STORE',native,create=True):
                for data in (a,b):self.assertEqual(learning.verified_packet(c,1,data['tid']),packets[data['tid']])
            for table in ('clients','tickets','project_reads'):
                self.assertEqual(c.execute('SELECT count(*) FROM '+table).fetchone()[0],0)
            self.assertTrue((dest/'STOP').exists()); self.assertEqual(c.execute('SELECT count(*) FROM turns WHERE status="done"').fetchone()[0],2)
        # A mutated restored claim remains UNKNOWN and cannot recreate a release.
        with contextlib.closing(sqlite3.connect(dest/'control.db')) as db:
            raw=db.execute('SELECT receipt FROM turns WHERE tid=?',(a['tid'],)).fetchone()[0];changed=json.loads(raw)
            changed['decision_evidence']['claims'][0]['text']='Altération après restauration.'
            db.execute('UPDATE turns SET receipt=? WHERE tid=?',(t.pm.canonical(changed),a['tid']));db.commit()
        with patch.object(chat,'HOME',dest),chat.open_persistence(chat.profile_scope(home=dest/'hermes'),eager=True) as native,patch.object(chat,'STORE',native,create=True):
            with chat.tx() as db,self.assertRaises(learning.Unknown):learning.verified_packet(db,1,a['tid'])
            with chat.tx() as db:self.assertEqual(db.execute('SELECT count(*) FROM releases').fetchone()[0],0)
        print(json.dumps({'sample':'2 independent project turns','outcome':'same stored receipts and native messages','citations_and_original_slices_recovered':2,'learning_packets_reverified':2,'targeted_mutations_unknown':8,'model_calls_before_restore':6,'model_calls_after_restore':len(calls),'restored_grants':0},sort_keys=True))

if __name__=='__main__':
    with contextlib.redirect_stderr(sys.stdout):
        unittest.main()
