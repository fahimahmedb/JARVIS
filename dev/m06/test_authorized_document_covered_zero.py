from copy import deepcopy
import unittest
from tests import test_m03_authorized_documents as f

class CoveredZero(f.AuthorizedDocumentTest):
    def test_scoped_zero_is_a_verified_literal_result_not_a_withheld_response(self):
        changed=deepcopy(self.req)
        for doc in changed["files"]:
            doc["terms"]=["zzzero__notpresent__", "zzanother__notpresent__"]
        self.req=f.build_request(project=f.PROJECT,**{k:v for k,v in changed.items() if k!="task_id"})
        self.state["request"]=self.req
        self.ctrl=f.runtime(self.root,self.state)
        with self.store() as store:
            tick=f.supervisor(store).cycle(authorized_documents=self.ctrl,owner_approval=self.wire())
            self.assertEqual(tick["execution"]["status"],"DONE_VERIFIED")
            read=self.wire("read")
            exact=self.ctrl.read_result(store,read)
            vals=exact["result"]
            self.assertEqual(vals["status"],"LITERAL_FIELDS_RECOMPUTED")
            self.assertEqual([vals[k] for k in ("documents","queries","matched_terms","distinct_matched_lines","total_occurrences")],
                             [7,14,0,0,0])
            self.assertEqual(store.status()["tasks"][0]["attempts"],1)
            store.stop(f.PROJECT)
            with self.assertRaisesRegex(f.Refusal,"DOCUMENT_RESULT_NOT_AVAILABLE"):
                self.ctrl.read_result(store,read)
            self.assertEqual(len(store.status()["receipts"]),1)
if __name__ == "__main__":
    suite = unittest.TestSuite([CoveredZero("test_scoped_zero_is_a_verified_literal_result_not_a_withheld_response")])
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
