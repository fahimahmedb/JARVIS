import unittest

from astra3.allocation import allocate, Option, Probe, ZERO

FLAGS = dict(confirmed=True, current=True, running=True, objective="maximin")
W = ("A","B","C","D")
def check(ws,actions,probes,**kw):
    opts = dict(FLAGS, depth=2, left=(10,2,20,20,2), reserve=ZERO, seen=frozenset())
    return allocate(ws,actions,probes,**(opts|kw))


class Compute(unittest.TestCase):
    def test_equal_floor_must_not_select_dominated_route(self):
        actions = {"A":Option(dict.fromkeys(W,2),ZERO),
                   "B":Option(dict(zip(W,(2,4,2,5))),ZERO)}
        self.assertEqual(check(W,actions,{})["choice"],"B")

    def test_complements_require_different_second_calls(self):
        actions,probes=branching()
        a=check(W,actions,probes)
        self.assertEqual((a["choice"],a["direct"],a["one_step"],a["guarantee"]),("root",3,3,8))
        self.assertEqual([x[-1] for _,x in a["branches"]],["left","right"])
        self.assertFalse(a["execution_authorized"])
        self.assertEqual(check(W,actions,probes,seen=frozenset({"root"}))["action"],"finish")
        self.assertEqual(check(W,actions,probes,depth=1)["action"],"finish")

    def test_preserve_terminal_capacity_every_dimension(self):
        actions,probes=branching()
        cap=(2,0,4,4,0)
        acts={k:Option(a.net,cap) for k,a in actions.items()}
        for i in range(5):
            spare=list(ZERO)
            spare[i]=1
            r=check(W,acts,probes,reserve=tuple(spare))
            self.assertEqual(r["action"],"finish",i)
        self.assertEqual(check(W,acts,probes)["guarantee"],8)
        self.assertEqual(check(W,acts,probes,left=ZERO)["status"],"BLOCK")

    def test_insufficient_model_no_default(self):
        actions,p=branching()
        for opts in (dict(objective=None),dict(current=None),dict(confirmed=False),
                     dict(left=(0,0,0,0,None)),dict(depth=3)):
            self.assertEqual(check(W,actions,p,**opts)["status"],"UNKNOWN")
        self.assertEqual(check(W,actions,p,running=False)["status"],"STOP")
        self.assertEqual(check(W,actions,p|{"dup":p["root"]})["status"],"UNKNOWN")
        missing=p.copy()
        missing["left"]=Probe({"A":1},ZERO,1,"left")
        self.assertEqual(check(W,actions,missing)["status"],"UNKNOWN")

    def test_causal_predictions_feed_probes(self):
        from astra2.science import discriminate
        models={w:{"X":((),(False,)), "Y":(("X",),(False,w=="causal"))}
                for w in ("causal","inert")}
        exp=discriminate(models,{"Y":False},{"turn":({"X":True},"Y",1)},1)
        p=Probe({w:int(flag) for flag,names in exp["partitions"]["turn"].items()
                 for w in names},(0,1,1,1,0),1,"new")
        a={w:Option({v:8 if w==v else -1 for v in models},ZERO) for w in models}
        self.assertEqual(check(tuple(models),a,{"test":p})["guarantee"],7)


def branching():
    actions={k: Option({w:10 if w==k else -8 for w in W},ZERO) for k in W}
    actions["safe"]=Option(dict.fromkeys(W,3),ZERO)
    probes={k:Probe(dict(zip(W,v)),(4,1,8,8,1),1,k)
            for k,v in (("root",(0,0,1,1)),("left",(0,1,"?","?")),("right",("?","?",0,1)))}
    return actions,probes
