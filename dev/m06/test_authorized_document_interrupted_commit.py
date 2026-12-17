from copy import deepcopy
import unittest
from tests import test_m03_authorized_documents as fixture
from tests.test_m03_authorized_documents import PROJECT

class InterruptedCommit(fixture.AuthorizedDocumentTest):
    def exercise(self, project):
        with self.store() as store:
            self.ctrl.admit(store,self.wire())
            observed=[]
            parent=self
            def factory(req,running):
                actual=fixture.make_local_git_adapter(parent.root/"git",fixture.REPO,req["commit"],running)
                class StopResumeBetweenProofAndCommit:
                    def read(self,req,ls):
                        observed.append(("read",deepcopy(ls)))
                        return actual.read(req,ls)
                    def verify(self,req,ls,obs):
                        result=actual.verify(req,ls,obs)
                        observed.append(("verified",deepcopy(ls)))
                        with parent.store() as second:
                            second.stop(project)
                            second.stop(project,value=False)
                        return result
                return StopResumeBetweenProofAndCommit()
            controller=fixture.runtime(self.root,self.state,factory=factory)
            outcome=fixture.supervisor(store).cycle(authorized_documents=controller)["execution"]
            self.assertEqual((outcome["status"],outcome["reason"]),("BLOCK","STOP_EFFECT_OUTCOME_UNKNOWN"))
            self.assertEqual([x[0] for x in observed],["read","verified"])
            self.assertEqual(observed[0][1],observed[1][1])
            self.assertEqual(fixture.supervisor(store).cycle(authorized_documents=controller)["execution"]["status"],
                             "IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(self.assert_no_credit(store)["tasks"][0]["attempts"],1)
    def test_project_stop_resume_already_completed_before_return(self):
        self.exercise(PROJECT)
    def test_global_stop_resume_already_completed_before_return(self):
        self.exercise(None)

if __name__ == "__main__":
    names = ["test_project_stop_resume_already_completed_before_return",
             "test_global_stop_resume_already_completed_before_return"]
    suite = unittest.TestSuite(InterruptedCommit(name) for name in names)
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
