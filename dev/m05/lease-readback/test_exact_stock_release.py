"""Use the exact later M04 synthetic stock via the detached M03 candidate."""
from pathlib import Path
import json
import runpy
import sys
import unittest

N=runpy.run_path(str(Path(__file__).with_name("test_native_release.py")))
M03=N["M03"]

class ExactStock(N["Review"]):
    def setUp(self):
        from dev.m04.l06_representative_fixture import make_request, oracle_counts
        f=M03["AuthorizedDocumentTest"]("test_l06_representative_signed_detached_19_queries")
        self.addCleanup(f.doCleanups)
        f.setUp()
        parent=f.root/"m04-stock"
        parent.mkdir()
        repo, original, synthetic=make_request(parent,owner=M03["OWNER"],recipient=M03["RECIPIENT"],
                                               repository=M03["REPO"])
        req=M03["build_request"](project=M03["PROJECT"],**{k:v for k,v in original.items() if k!="task_id"})
        self.oracle=oracle_counts(req,synthetic)
        self.assertEqual(sum(map(len,synthetic.values())),696062)
        checkout=str(repo.relative_to(f.root))
        state={**f.state,"request":req,"checkout":checkout,"scope_sizes":True,
                              "max_file_bytes":max(M03["L06_SIZES"])}
        read=M03["signed"](f.receiver,M03["claims"]("read",req))
        # Call the exact upstream helper. The producer exits, signer files
        # disappear, and a distinct worker actually finishes the fixture.
        f._detached_readback(state,self.oracle,checkout)
        self.assertFalse(f.signers.exists())
        persisted=json.loads((f.root/"state.json").read_bytes())
        f.ctrl=M03["runtime"](f.root,persisted)
        self.fixture=f
        with f.store() as s:
            row=s.db.execute("SELECT evidence,created FROM receipts WHERE task_id=?", (f.ctrl.task_id,)).fetchone()
        self.created=float(row["created"])
        self.original=N["Grant"](M03["RECIPIENT"],f.ctrl.task_id,json.loads(row["evidence"])["receipt_sha256"],1,read)
        self.gate=N["Gate"](self.original)
        view,fence=f.store(),f.store()
        self.addCleanup(view.close)
        self.addCleanup(fence.close)
        self.release=N["NativeRelease"](f.ctrl,view,fence,locked_authority=self.gate.locked,
                                max_receipt_age=30,max_prepared_age=4)
    def test_exact_detached_m04_stock_19_2_reaches_view_and_revocation_withholds(self):
        keys=("documents","queries","matched_terms","distinct_matched_lines","total_occurrences")
        expected=[self.oracle[k] for k in keys]
        self.assertEqual(expected,[7,19,2,2,2])
        before=self.state()
        self.assertEqual(N["HTML"](self.serve()).fields,expected)
        self.assert_neutral(self.serve(after_prepare=lambda:self.gate.change(None)))
        self.assertEqual(self.state(),before)

if __name__=="__main__":
    result=unittest.TextTestRunner(verbosity=2).run(
        unittest.TestSuite([ExactStock("test_exact_detached_m04_stock_19_2_reaches_view_and_revocation_withholds")]))
    sys.exit(not result.wasSuccessful())
