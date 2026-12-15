import unittest
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
from astra2.evidence import Episode
from astra3.learning import CONTRACT, learn, validate
from lineage import plan_pin, validate_lineage


def root(s):
    return sha256(s.encode()).hexdigest()


def fixture(n=59):
    train = tuple(Episode(f't{i}', 'train-family', CONTRACT,
                          frozenset({'slack'}) if i < 2 else frozenset(),
                          i >= 2, True, False, False, False) for i in range(4))
    hold = tuple(Episode(f'h{i}', f'hold-family-{i}', CONTRACT,
                         frozenset(), True, True, False, False, False) for i in range(n))
    plan = tuple((split, e.origin, e.family, (root(e.origin),))
                 for split, rows in (('train', train), ('holdout', hold)) for e in rows)
    return train, learn(train), hold, plan


def call(data, **kw):
    t, l, h, p = data
    args = dict(expected=p, observed=p, pin=plan_pin(p),
                provenance_verified=True, independent=True, frozen=True)
    return validate_lineage(t, l, h, **(args | kw))


class Lineage(unittest.TestCase):
    def test_nominal_parity_and_exact_boundary(self):
        for n in (58, 59, 60):
            t, l, h, p = fixture(n)
            original = validate(t, l, h, independent=True, frozen=True)
            out = call((t, l, h, p))
            self.assertEqual({k:out[k] for k in original}, original)
            exact = Fraction(19,20)**n
            self.assertAlmostEqual(out['conditional_p'], float(exact))
            self.assertEqual(out['status'], 'BELOW_5PCT_ON_ASSUMPTIONS' if exact <= Fraction(1,20) else 'NOT_ESTABLISHED')
            self.assertFalse(out['execution_authorized'])
            self.assertFalse(out['promotion'])
            print('BOUND', n, out['status'], out['conditional_p'])

    def test_renamed_material_aliases(self):
        t,l,h,p = fixture()
        old = validate(t,l,h,independent=True,frozen=True)
        self.assertEqual(old['status'],'BELOW_5PCT_ON_ASSUMPTIONS')
        for a,b in ((0,1),(0,4),(4,5)):
            q = list(p); q[b] = (*q[b][:3], (q[a][3][0], root('extra'))); q = tuple(q)
            out = call((t,l,h,q))
            self.assertEqual((out['status'],out['reason'],out['conditional_p']),
                             ('UNKNOWN','SHARED_MATERIAL_ROOT',None))
        print('ALIASES train/train train/holdout holdout/holdout refused; legacy p',old['conditional_p'])

    def test_identity_plan_and_observation(self):
        data = fixture(); t,l,h,p = data
        altered = p[:-1]+((*p[-1][:3],(root('new'),)),)
        self.assertEqual(call(data, observed=altered)['reason'],'PLAN_DRIFT')
        self.assertEqual(call(data, expected=altered, observed=altered)['reason'],'PLAN_DRIFT')
        wrong = p[:-1]+(('train',*p[-1][1:]),)
        self.assertEqual(call((t,l,h,wrong))['reason'],'MEMBERSHIP')
        renamed = h[:-1]+(replace(h[-1],family='alias'),)
        self.assertEqual(call((t,l,renamed,p))['reason'],'MEMBERSHIP')
        self.assertEqual(call(data,observed=p[:-1])['status'],'UNKNOWN')
        self.assertEqual(call(data,observed=p[:-1]+(p[0],))['status'],'UNKNOWN')
        self.assertEqual(call(data,observed=p[:-1]+((*p[-1][:3],()),))['status'],'UNKNOWN')

    def test_order_and_multi_root(self):
        t,l,h,p = fixture()
        q = p[:-1]+((*p[-1][:3],(root('independent extra'),p[-1][3][0])),)
        r = tuple((*x[:3],tuple(reversed(x[3]))) for x in reversed(q))
        self.assertEqual(plan_pin(q),plan_pin(r))
        self.assertEqual(call((t,l,h,q),observed=r)['status'],'BELOW_5PCT_ON_ASSUMPTIONS')
        self.assertEqual(call((t,l,tuple(reversed(h)),q),observed=r)['status'],'BELOW_5PCT_ON_ASSUMPTIONS')

    def test_veto_and_loss_preserved(self):
        t,l,h,p = fixture()
        critical = h[:-1]+(replace(h[-1],critical=True),)
        out = call((t,l,critical,p)); self.assertEqual((out['status'],out['critical'],out['conditional_p']),('VETO',1,None))
        loss = h[:-1]+(replace(h[-1],features=frozenset({'slack'}),method=False),)
        out = call((t,l,loss,p)); self.assertEqual((out['status'],out['losses']),('VETO',1))

    def test_external_contract_and_frozen_rule(self):
        data=fixture(); t,l,h,p=data
        for k in ('provenance_verified','independent','frozen'):
            for v in (False,None,1):
                self.assertEqual(call(data,**{k:v})['reason'],'UNATTESTED')
        self.assertEqual(call((t,l|{'when':('fills',)},h,p))['status'],'UNKNOWN')
        self.assertEqual(call(data,pin='0'*64)['status'],'UNKNOWN')

if __name__ == '__main__': unittest.main(verbosity=2)
