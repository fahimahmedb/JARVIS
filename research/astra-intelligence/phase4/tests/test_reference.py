from unittest.mock import patch
import unittest

from astra4.reference import certify
from trial_reference import checked
from prototypes.feedback import seal


def job(d,v,deps=(),a=True,f=True,done=False):
    return d,v,deps,a,f,done


class Certificate(unittest.TestCase):
    def test_zero_cost_in_value_dependency_and_acquisition(self):
        rows=dict(A=job(1,0),B=job(1,8,("A",)))
        self.assertEqual(checked(rows,1)["status"],"NEED_ORACLE")
        self.assertEqual(checked(rows,2)["reference"][1],8)
        rows["A"]=job(7,3,done=True)
        self.assertEqual(checked(rows,1)["reference"][1],8)
        rows["A"]=job(7,3,done=True,f=False)
        self.assertIsNone(checked(rows,1)["reference"])

    def test_negative_or_forbidden_prerequisite(self):
        for req in (job(1,-1), job(1,0,a=False), job(1,0,f=False)):
            self.assertEqual(checked(dict(A=req,B=job(1,7,("A",))),2)["status"],"NEED_ORACLE")
        self.assertEqual(checked(dict(A=job(1,-7)),2)["reference"][1],0)

    def test_tied_witness_failure_is_not_an_error_verdict(self):
        # A is tried first and needs unavailable C. Tied B would be feasible.
        rows=dict(A=job(1,8,("C",)),B=job(1,8),C=job(1,0,a=False))
        self.assertEqual(checked(rows,1)["status"],"NEED_ORACLE")

    def test_never_use_the_solver_under_test_as_oracle(self):
        with patch("astra3.value.portfolio",side_effect=AssertionError("circular check")):
            large=dict(A=job(5000,8),B=job(4999,5))
            self.assertEqual(checked(large,5000)["reason"],"CAPACITY")
            self.assertEqual(checked(dict(A=job(1,2)),1)["status"],"DEV_REFERENCE")

    def test_explicit_scope_and_stop(self):
        rows=dict(A=job(1,1))
        args=dict(expected=seal(rows,1,"v1"),running=True,current=True,fixed_additive=True)
        for override in (dict(current=False),dict(fixed_additive=1),dict(expected="stale")):
            self.assertEqual(certify(rows,1,"v1",**(args|override))["status"],"UNKNOWN")
        self.assertEqual(certify(rows,1,"v2",**args)["status"],"UNKNOWN")
        self.assertEqual(certify(None,1,"v1",**dict(args,running=False))["status"],"STOP")
