from hashlib import sha256
from copy import deepcopy
from itertools import product
import unittest
from astra2.science import replication
from replication_scope import compare_replication, plan_pin, FIELDS, ROOTS


def h(s): return sha256(s.encode()).hexdigest()


def fixture():
    a=dict(claim='c',protocol='p',source='s1',code='m1',author='a1',verifier='v1',outcome='+',result=h('yes'))
    b=dict(a,source='s2',code='m2',author='a2',verifier='v2',result=h('yes-2'))
    rows=tuple(dict({k:r[k] for k in FIELDS}, **{k:(h(k+str(i)),) for k in ROOTS}) for i,r in enumerate((a,b)))
    return a,b,dict(expected=rows,observed=deepcopy(rows),pin=plan_pin(rows),runs=(h('r1'),h('r2')),
        artifacts=(h('o1'),h('o2')),provenance_verified=True,frozen=True,results_reconciled=True,
        novelty_review=True,useful=True,clean=True)


def sealed(kw):
    kw['observed']=deepcopy(kw['expected']); kw['pin']=plan_pin(kw['expected'])


class Test(unittest.TestCase):
    def test_grid(self):
        accepted=0
        for flags in product((False,True),repeat=8):
            a,b,k=fixture()
            src,method,actor,run,artifact,attest,freeze,drift=flags
            if src: k['expected'][1]['source_roots']=k['expected'][0]['source_roots']
            if method: k['expected'][1]['method_roots']=k['expected'][0]['method_roots']
            if actor: k['expected'][1]['verifier_roots']=k['expected'][0]['author_roots']
            sealed(k)
            if run: k['runs']=(k['runs'][0],)*2
            if artifact: k['artifacts']=(k['artifacts'][0],)*2
            if attest: k['provenance_verified']=False
            if freeze: k['frozen']=False
            if drift: k['observed'][1]['source']='new'
            r=compare_replication(a,b,**k)
            oracle=not any(flags)
            self.assertEqual(r['status']=='DIAGNOSTIC_ONLY',oracle,flags)
            self.assertEqual((r['N5'],r['promotion'],r['execution_authorized']),('UNKNOWN',False,False))
            accepted+=oracle
        print('GRID 256 diagnostic',accepted,'unknown',256-accepted,flush=True)
    def test_same_bytes_not_same_artifact(self):
        a,b,k=fixture(); b['result']=a['result']; r=compare_replication(a,b,**k)
        self.assertEqual(r['result_relation'],'MATCHING_RESULT_DIGEST')
        self.assertIn('shared:result',r['legacy_unresolved'])
        k['artifacts']=(k['artifacts'][0],)*2
        self.assertEqual(compare_replication(a,b,**k)['reason'],'REUSED_PHYSICAL_OBJECT')
    def test_alias_and_cross_material(self):
        a,b,k=fixture(); k['expected'][1]['method_roots']=k['expected'][0]['source_roots']; sealed(k)
        self.assertEqual(replication(a,b,novelty_review=True,useful=True,clean=True)['unresolved'],[])
        self.assertEqual(compare_replication(a,b,**k)['reason'],'SHARED_MATERIAL_ROOT')
        a,b,k=fixture(); k['expected'][0]['verifier_roots']=k['expected'][0]['author_roots']; sealed(k)
        self.assertEqual(compare_replication(a,b,**k)['reason'],'SHARED_PERSON_ROOT')
    def test_legacy_preserved(self):
        a,b,k=fixture(); b['outcome']='-'; k['novelty_review']=False; k['useful']=False; k['clean']=False
        self.assertEqual(compare_replication(a,b,**k)['legacy_unresolved'],replication(a,b,novelty_review=False,useful=False,clean=False)['unresolved'])
    def test_unreconciled_and_membership(self):
        a,b,k=fixture(); k['results_reconciled']=False
        self.assertEqual(compare_replication(a,b,**k)['reason'],'UNATTESTED')
        a,b,k=fixture(); b['source']='changed'
        self.assertEqual(compare_replication(a,b,**k)['reason'],'MEMBERSHIP')
        a,b,k=fixture(); b['result']='not-a-digest'
        self.assertEqual(compare_replication(a,b,**k)['reason'],'RESULT_DIGEST')
    def test_malformed(self):
        a,b,k=fixture(); k['runs']=(h('r1'),)
        self.assertEqual(compare_replication(a,b,**k)['reason'],'PHYSICAL_IDENTITY')
        a,b,k=fixture(); k['expected'][0]['source_roots']=()
        self.assertEqual(compare_replication(a,b,**k)['reason'],'INVALID')
