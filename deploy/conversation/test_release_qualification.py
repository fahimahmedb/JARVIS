"""Contract tests for the qualification reporter, independent of any model or live machine."""
import contextlib, copy, hashlib, io, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import qualify_oracle_agentic as q
from release_checks import verify_app

class QualificationTests(unittest.TestCase):
    def setUp(self):
        self.commit='a'*40
        self.fact='| M05 | Safari | état |'
        self.ref={self.fact:{'path':'doc.md','line':3,'blob_oid':'c'*40,'start_byte':5,'end_byte':30}}
        self.row={'status':'done','answer':self.fact,'receipt':{
            'mission_project':'jarvis','mission_commit':self.commit,'attempts':1,'model_calls':2,
            'model':q.MODEL,'model_evidence':q.IDENTITY,'p0_status':'DONE_VERIFIED','p0_receipt_sha256':'b'*64,
            'p0_task_id':'m-test','answer_sha256':hashlib.sha256(self.fact.encode()).hexdigest(),
            'decision_evidence':{'version':1,'recommendation_status':'WITHHELD','claims':[{'text':self.fact,'witnesses':[{'source_number':1,'line':3,'start_byte':5,'end_byte':30}]}]},
            'verified_sources':[{'number':1,'commit':self.commit,'path':'doc.md','blob_oid':'c'*40}],
            'citations':[{'number':1}],'verifier_verdict':'SOURCE_EXCERPTS_MATCHED','verifier_issues':[]}}
        self.calls=[(q.MODEL,q.IDENTITY)]*2
    def verdict(self,row=None,calls=None):
        return q.judge('m05_status',self.row if row is None else row,self.calls if calls is None else calls,True,self.commit,self.ref)
    def test_exact_fact_and_two_observed_calls(self):
        self.assertTrue(self.verdict()['passed'])
    def test_one_unseen_call_or_empty_observation_blocks(self):
        for calls in ([],self.calls[:1],[(None,'unverified'),self.calls[1]]):
            with self.subTest(calls=calls),self.assertRaises(ValueError):self.verdict(calls=calls)
    def test_missing_result_wrong_anchor_and_unknown_not_positive(self):
        for key,value in [('p0_receipt_sha256',None),('mission_commit','d'*40),('attempts',2),('verifier_verdict','ABSTAIN_INSUFFICIENT_EVIDENCE'),('citations',[])]:
            row=copy.deepcopy(self.row);row['receipt'][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.verdict(row)
        row=copy.deepcopy(self.row);row['receipt']['decision_evidence']['claims'][0]['witnesses'][0]['line']=5
        with self.assertRaises(ValueError):self.verdict(row)
        row=copy.deepcopy(self.row);row['receipt']['decision_evidence']['claims'][0]['text']='autre'
        with self.assertRaises(ValueError):self.verdict(row)
    def test_all_required_ids_once(self):
        rows=[{'id':i,'passed':True} for i in q.IDS];self.assertTrue(q.live_verdict(rows))
        for bad in ([],rows[:2],rows+[rows[0]],list(reversed(rows)),[rows[0]]*3,rows[:2]+[dict(rows[2],passed=False)]):
            self.assertFalse(q.live_verdict(bad))
    def test_abstention_requires_the_observed_user_result(self):
        r=self.row['receipt'];r.update(verifier_verdict='ABSTAIN_INSUFFICIENT_EVIDENCE',citations=[])
        r['decision_evidence']['claims']=[]
        self.row['answer']='Abstention : les extraits consultés ne suffisent pas pour répondre.'
        r['answer_sha256']=hashlib.sha256(self.row['answer'].encode()).hexdigest()
        self.assertTrue(q.judge('live_unknown',self.row,self.calls,True,self.commit,{})['passed'])
        r['citations']=[{'number':1}]
        with self.assertRaises(ValueError):q.judge('live_unknown',self.row,self.calls,True,self.commit,{})
    def test_offline_never_calls_model_and_never_promotes(self):
        with patch.object(sys,'argv',['qualifier']),patch.object(q,'run_unit_suite',return_value={'rc':0,'tests':2,'skips':0}),patch.object(q,'run_live_qwen') as runner,contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(q.main(),0);self.assertEqual(json.loads(out.getvalue())['verdict'],'PASS_OFFLINE_ONLY');runner.assert_not_called()
    def test_live_on_other_architecture_fails_before_suite_or_model(self):
        with patch.object(sys,'argv',['qualifier','--live-qwen']),patch.object(q.platform,'machine',return_value='x86_64'),patch.object(q,'run_live_qwen') as runner,contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertNotEqual(q.main(),0);self.assertEqual(json.loads(out.getvalue())['verdict'],'NOT_QUALIFIED');runner.assert_not_called()
    def test_extracted_app_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);app=root/'app';app.mkdir();f=app/'p0_missions.py';f.write_bytes(b'code');f.chmod(0o644)
            manifest={'schema':1,'commit':self.commit,'files':{'app/p0_missions.py':{'mode':0o644,'sha256':hashlib.sha256(b'code').hexdigest(),'bytes':4}}}
            raw=json.dumps(manifest).encode();(root/'release.json').write_bytes(raw);pin=hashlib.sha256(raw).hexdigest()
            self.assertEqual(verify_app(root,pin,self.commit),manifest)
            f.write_bytes(b'Code')
            with self.assertRaises(ValueError):verify_app(root,pin,self.commit)
            f.write_bytes(b'code');(app/'extra').touch()
            with self.assertRaises(ValueError):verify_app(root,pin,self.commit)
