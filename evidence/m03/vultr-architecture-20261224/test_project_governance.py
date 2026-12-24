"""Versioned goal/role/watch observations use actual chat, Git, Hermes, and P0.
All fixtures are disposable; no model, URL, service or secondary scheduler.
"""
import contextlib,json,secrets,unittest
from unittest.mock import patch
import chat,p0_missions as pm,project_governance as g
import test_p0_missions as fixtures
import test_request_continuity as cr

def plan(version='v1',duration=2):
    return dict(version=version,unit='minutes',additive=True,budget=5,spent=0,held=0,reserve=1,start=0,tasks=dict(A=dict(duration=duration,value=4,depends=[],available=True,feasible=True,done=False),B=dict(duration=2,value=5,depends=['A'],available=True,feasible=True,done=False)))
def roles():
    bid=lambda p,m,q:dict(producer=p,method=m,quality_floor=q,cost=[1,1,1],qualified=True)
    return dict(version='v1',work={'A':['DELIV_A',[]],'B':['DELIV_B',[]]},bids={'A':[bid('P','a',8),bid('Q','b',3)],'B':[bid('P','a',3),bid('Q','b',8)]},envelope=[10,10,10],reserve=[1,1,1],handoff=[1,1,1],capacities={'P':2,'Q':2},reviewer=['R','v',[1,1,1]],lineage={'P':['p'],'Q':['q'],'R':['r']})
def rss(which):
    return '<rss version="2.0"><channel><title>T</title>'+''.join(f'<item><title>{n}</title><link>https://invalid.example/{n}</link><description>item {n}</description></item>' for n in which)+'</channel></rss>'
class GovernanceTests(unittest.TestCase):
    setUp=cr.ContinuityTests.setUp;_cleanup_chat=cr.ContinuityTests._cleanup_chat
    send=cr.ContinuityTests.send;token=cr.ContinuityTests.token;row=cr.ContinuityTests.row
    p0=cr.ContinuityTests.p0
    def write(self,path,body,repo=None):
        repo=repo or self.repo_a;target=repo/path;target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(body,encoding='utf-8');fixtures._git(repo,'add',path);fixtures._git(repo,'commit','-qm','new version');return fixtures._git(repo,'rev-parse','HEAD')
    def request(self,question,previous=None,project='jarvis'):
        data=dict(tid=secrets.token_hex(16),cid=previous['cid'] if previous else secrets.token_hex(16),question=f'/mission {project} {question}',docs=[])
        if previous:data['after']=previous['tid']
        return self.send(data=data)
    def read_new(self,r):
        with chat.tx() as db:return chat.display(db,chat.authorize(db,self._read_token),r['cid'])['turns'][-1]
    def execute(self,r):
        with patch.object(chat,'ready',side_effect=AssertionError('no provider health')),patch.object(chat,'generate',side_effect=AssertionError('no model')):
            self.assertTrue(chat.process(check_model=True));self.assertFalse(chat.process(check_model=True));self._read_token=self.token();result=self.read_new(r)
        self.assertEqual(self.row(r)['attempts'],1);self.assertEqual(self.p0(self.row(r)['p0_task_id'])['attempts'],1)
        return result
    def check_observation(self,r,state,verdict='VERSIONED_GOVERNANCE_OBSERVED'):
        self.assertEqual(r['status'],'done');receipt=r['receipt'];obs=receipt['project_governance'];self.assertEqual((obs['status'],receipt['verifier_verdict']),(state,verdict));self.assertFalse(obs['execution_authorized']);self.assertEqual(receipt['model_calls'],0);self.assertIsNone(receipt['model']);return obs
    def test_exact_pinned_source_objective_and_replan_without_model(self):
        old=self.write('plan.json',json.dumps(plan()));r=self.request('Plan versionné : plan.json');self.assertEqual(self.row(r)['mission_commit'],old)
        latest=self.write('plan.json',json.dumps(plan('v2',4)))
        first=self.execute(r);v=self.check_observation(first,'DECLARED_ADVICE');self.assertEqual(v['source']['commit'],old);self.assertEqual(v['data']['planning']['astra']['plan'],['A','B']);self.assertEqual(first['receipt']['p0_status'],'DONE_VERIFIED');self.assertTrue(first['receipt']['verified_sources'])
        n=self.request('Plan versionné : plan.json',r);second=self.execute(n);v2=self.check_observation(second,'DECLARED_ADVICE');self.assertEqual(v2['source']['commit'],latest);self.assertEqual(v2['data']['planning']['astra']['plan'],['A']);self.assertNotEqual(v['source']['blob_sha256'],v2['source']['blob_sha256'])
        with patch.object(g,'observe',side_effect=AssertionError('no reobserve')),patch.object(chat,'generate',side_effect=AssertionError('no model')):
            chat.recover();self.assertEqual(self.read_new(n),second)
    def test_late_revision_requires_reconciliation_and_preserves_independent_structure(self):
        first=plan();t=first['tasks'];t['A']['done']=True;t['B']['done']=True
        t['C']=dict(duration=1,value=2,depends=[],available=True,feasible=True,done=False)
        self.write('plan.json',json.dumps(first));r=self.request('Plan versionné : plan.json');self.execute(r)
        second=json.loads(json.dumps(first));second['version']='v2';second['tasks']['A']['depends']=['P'];second['tasks']['P']=dict(duration=1,value=1,depends=[],available=True,feasible=True,done=False)
        self.write('plan.json',json.dumps(second));n=self.request('Plan versionné : plan.json',r);out=self.execute(n);v=self.check_observation(out,'DECLARED_ADVICE');delta=v['data']['graph_delta']
        self.assertEqual(delta['declared_done_recheck'],['A','B']);self.assertEqual(delta['preserve_structure'],['C']);self.assertEqual(delta['added'],['P']);self.assertEqual(delta['basis']['tid'],r['tid'])
        self.assertIn('C',v['data']['planning']['astra']['plan']);self.assertNotIn('A',v['data']['planning']['astra']['plan']);self.assertNotIn('B',v['data']['planning']['astra']['plan'])
        with patch.object(g,'graph_delta',side_effect=AssertionError('no graph recomputation')),patch.object(g,'observe',side_effect=AssertionError('no recomposition')):self.assertEqual(self.read_new(n),out)

    def test_conditional_host_scenario_never_creates_worker_or_actual_authority(self):
        d=roles();d['capacity_scenario']=dict(hosts={'MAC':[True,200,4096,5000,True,False],'ARM':[True,200,6000,10000,True,True],'AMD':None,'STALE':[True,90,9000,9000,True,True]},now=100,ram=2048,storage=1024,inference=False)
        self.write('delegation.json',json.dumps(d));r=self.request('Rôles versionnés : delegation.json');v=self.check_observation(self.execute(r),'KEEP_SOLO');self.assertEqual(v['data']['conditional_hosts'],['ARM','MAC']);self.assertFalse(v['data']['resource_authority_observed'])
        d['capacity_scenario']['inference']=True;self.write('delegation.json',json.dumps(d));n=self.request('Rôles versionnés : delegation.json',r);w=self.check_observation(self.execute(n),'KEEP_SOLO');self.assertEqual(w['data']['conditional_hosts'],['ARM']);self.assertFalse(w['data']['qualification_observed']);self.assertFalse(w['execution_authorized'])

    def test_role_advice_uses_astra_without_authorizing_team(self):
        self.write('delegation.json',json.dumps(roles()));r=self.request('Rôles versionnés : delegation.json');turn=self.execute(r);obs=self.check_observation(turn,'KEEP_SOLO');self.assertFalse(obs['data']['held_out_support']);self.assertFalse(obs['data']['qualification_observed']);self.assertEqual(obs['data']['reason'],'NO_HELD_OUT_SUPPORT')
        changed=roles();changed['lineage']['Q']=['r'];self.write('delegation.json',json.dumps(changed));n=self.request('Rôles versionnés : delegation.json',r);v=self.execute(n);x=v['receipt']['project_governance'];self.assertNotEqual(x['data']['status'],'CONSIDER_TEAM');self.assertFalse(x['execution_authorized'])
    def test_git_watch_native_receipt_baseline_and_single_change_per_chain(self):
        c1=self.write('watch.md','original\n');r=self.request('Veille Git : watch.md');a=self.execute(r);self.check_observation(a,'BASELINE_ONLY')
        self.write('other.md','unrelated source\n');n=self.request('Veille Git : watch.md',r);b=self.execute(n);x=self.check_observation(b,'UNCHANGED');self.assertEqual(x['data']['basis']['tid'],r['tid']);self.assertEqual(x['data']['basis']['commit'],c1)
        self.write('watch.md',' changed\n');m=self.request('Veille Git : watch.md',n);z=self.execute(m);self.check_observation(z,'CHANGED')
        k=self.request('Veille Git : watch.md',m);last=self.execute(k);self.check_observation(last,'UNCHANGED')
        with patch.object(g,'observe',side_effect=AssertionError('no repeat')),patch.object(chat,'generate',side_effect=AssertionError('no provider')):
            chat.recover();self.assertEqual(self.read_new(k),last);self.assertFalse(chat.process(check_model=True))
        self.assertEqual([x['receipt']['project_governance']['status'] for x in (a,b,z,last)],['BASELINE_ONLY','UNCHANGED','CHANGED','UNCHANGED'])
    def test_rss_normalized_reorder_duplicate_and_change_from_git_only(self):
        self.write('feed.xml',rss(['A','B']));r=self.request('Veille RSS : feed.xml');a=self.execute(r);x=self.check_observation(a,'BASELINE_ONLY');self.assertEqual(x['data']['entries_count'],2)
        self.write('feed.xml',rss(['B','A','A']));n=self.request('Veille RSS : feed.xml',r);b=self.execute(n);self.check_observation(b,'UNCHANGED')
        self.write('feed.xml',rss(['B','C','A']));m=self.request('Veille RSS : feed.xml',n);c=self.execute(m);y=self.check_observation(c,'CHANGED');self.assertEqual((y['data']['new_entries_count'],y['data']['removed_entries_count']),(1,0))
        k=self.request('Veille RSS : feed.xml',m);self.check_observation(self.execute(k),'UNCHANGED')
    def test_malformed_source_hard_bounds_and_unknown_cost_not_false_plan(self):
        self.write('feed.xml','<!DOCTYPE x [<!ENTITY z "x">]><rss><channel>&z;</channel></rss>');r=self.request('Veille RSS : feed.xml');a=self.execute(r);self.check_observation(a,'UNAVAILABLE','VERSIONED_GOVERNANCE_UNAVAILABLE');self.assertEqual(a['receipt']['p0_status'],'BLOCK')
        d=plan();d['tasks']['A']['duration']=None;self.write('plan.json',json.dumps(d));q=self.request('Plan versionné : plan.json');obs=self.check_observation(self.execute(q),'UNKNOWN');self.assertFalse(obs['data']['execution_authorized'])
        self.write('huge.json','\n'*90+json.dumps(plan()));z=self.request('Plan versionné : huge.json');a=self.execute(z);self.check_observation(a,'UNAVAILABLE','VERSIONED_GOVERNANCE_UNAVAILABLE')
    def test_stop_after_source_before_publication_and_independent_project(self):
        self.write('plan.json',json.dumps(plan()));r=self.request('Plan versionné : plan.json');self.write('plan.json',json.dumps(plan()),repo=self.repo_b);b=self.request('Plan versionné : plan.json',project='pilot-b')
        real=g.observe
        selected=[]
        def stop(*args,**kwargs):
            value=real(*args,**kwargs);pid=args[2]['project'];selected.append(pid);chat.admin('stop-project',pid);return value
        with patch.object(g,'observe',stop),patch.object(chat,'generate',side_effect=AssertionError('no model')):
            self.assertTrue(chat.process(check_model=True))
        stopped,other=(r,b) if selected==['jarvis'] else (b,r)
        self.assertIn(self.row(stopped)['status'],('stopped','unknown'));self.assertIsNone(self.row(stopped)['receipt'])
        self.check_observation(self.execute(other),'DECLARED_ADVICE');self.assertEqual(self.p0(self.row(stopped)['p0_task_id'])['attempts'],1)
    def test_watch_cannot_claim_a_fabricated_prior_and_readback_never_fetches(self):
        self.write('watch.md','a');r=self.request('Veille Git : watch.md');self.execute(r)
        self.write('watch.md','b');n=self.request('Veille Git : watch.md',r);turn=self.execute(n)
        receipt=turn['receipt'];receipt['project_governance']['data']['basis']['receipt_sha256']='0'*64;receipt['project_governance_sha256']=chat.sha(chat.canonical(receipt['project_governance']))
        with chat.tx() as db:db.execute('UPDATE turns SET receipt=? WHERE tid=?',(chat.canonical(receipt),n['tid']))
        with patch.object(g,'observe',side_effect=AssertionError('no reobserve')), self.assertRaises((chat.Reject,pm.MissionRefusal)):self.read_new(n)
    def test_read_revocation_prevents_new_watch_and_tampered_authority_refused(self):
        self.write('watch.md','x');r=self.request('Veille Git : watch.md');a=self.execute(r)
        receipt=a['receipt'];receipt['project_governance']['execution_authorized']=True;receipt['project_governance_sha256']=chat.sha(chat.canonical(receipt['project_governance']))
        with chat.tx() as db:db.execute('UPDATE turns SET receipt=? WHERE tid=?',(chat.canonical(receipt),r['tid']))
        with self.assertRaises((chat.Reject,pm.MissionRefusal)):self.read_new(r)
        chat.admin('withdraw-project-read','jarvis')
        with self.assertRaises(chat.Reject):self.request('Veille Git : watch.md',r)
if __name__=='__main__':unittest.main()
