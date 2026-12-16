"""DEV regression: full controller and projection with synthetic GETs."""
import hashlib
import json
import os
import sys
import unittest
from jarvis.core import Refusal
from jarvis.hermes_document import _checked_projection
from jarvis.m04_controller import guarded_document_controller
import test_m04_cache_size_recovery as size_fixture


class ControllerRecoveryTests(unittest.TestCase):
    def setUp(self):
        fixture=size_fixture.SizeRecoveryTests("setUp")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture=fixture
        self.f=fixture.f
        self.state=[True]
        self.page={"path":self.f.path,"commit":self.f.commit,"index":0}

    def controller(self,max_calls):
        # Reuse the synthetic process fixture. Its initial reader/transport are
        # never called; the real controller creates the only used transport.
        unused_reader,unused_transport,repair,calls=self.fixture.process_fixture(max_calls,lambda:True)
        exe,home=unused_transport._gh,unused_transport._env["HOME"]
        del unused_reader,unused_transport
        self.assertEqual(calls(),[])
        return guarded_document_controller(repo="fixture/project",grant=self.f.grant,gh=exe,home=home,
                  token="synthetic-only",max_calls=max_calls,wall_seconds=20,timeout=4,
                  is_running=lambda:self.state[0]),repair,calls

    def test_explicit_recovery_page_and_search_same_controller(self):
        context,repair,calls=self.controller(15)
        with context as (read,running):
            with self.assertRaisesRegex(Refusal,"GITHUB_BLOB_INVALID"):read(self.f.grant,self.page)
            self.assertEqual(len(calls()),6);self.assertTrue(running())
            repair()
            row=read(self.f.grant,self.page)
            self.assertEqual(json.loads(_checked_projection(self.f.grant,self.page,row)),row)
            raw=self.f.raw
            self.assertEqual(row["text"].encode(),raw[:16383])
            self.assertEqual((row["start"],row["end"],row["source_blob"],row["source_sha256"]),
                            (0,16383,self.f.blob,hashlib.sha256(raw).hexdigest()))
            self.assertEqual(len(calls()),11)
            args={"path":self.f.path,"commit":self.f.commit,"find_many":["BLOCK_LATE","not-present"]}
            found=read(self.f.grant,args)
            self.assertEqual(json.loads(_checked_projection(self.f.grant,args,found)),found)
            self.assertEqual(found["model_coverage"],"EXCERPTS_ONLY")
            self.assertEqual(found["controller_coverage"],"COMPLETE_VERIFIED")
            self.assertEqual([x["matching_lines"] for x in found["searches"]],[1,0])
            hit=found["searches"][0]["matches"][0]
            offset=raw.index(b"BLOCK_LATE")
            self.assertEqual((hit["line"],hit["column"],hit["start_byte"],hit["end_byte"],hit["excerpt"]),
                             (3,1,offset,offset+len(b"BLOCK_LATE"),"BLOCK_LATE"))
            # Warm search uses two HEAD checks, not a second commit/blob fetch.
            self.assertEqual(len(calls()),13)
            # Preserve the original 15-call cap and prove the last legal warm read.
            self.assertEqual(read(self.f.grant,self.page),row)
            observed=calls();self.assertEqual(len(observed),15)
            self.assertEqual(observed[-2:],[self.f.prefix+"ref/heads/main"]*2)
            with self.assertRaisesRegex(Refusal,"GH_CALL_BUDGET_EXHAUSTED"):read(self.f.grant,self.page)
            self.assertEqual(calls(),observed)
        self.assertFalse(running())
        with self.assertRaisesRegex(Refusal,"DOCUMENT_REVOKED"):read(self.f.grant,self.page)
        self.assertEqual(calls(),observed)
        print("CONTROLLER_RECOVERY refused=6 page=5 warm_search=2 final_warm_page=2 budget=15 no_extra=PASS",flush=True)

    def test_repair_does_not_restore_revoked_controller(self):
        context,repair,calls=self.controller(15)
        with context as (read,running):
            with self.assertRaisesRegex(Refusal,"GITHUB_BLOB_INVALID"):read(self.f.grant,self.page)
            observed=calls();self.assertEqual(len(observed),6)
            repair();self.state[0]=False
            with self.assertRaisesRegex(Refusal,"DOCUMENT_REVOKED"):read(self.f.grant,self.page)
            self.state[0]=True;self.assertFalse(running())
            with self.assertRaisesRegex(Refusal,"DOCUMENT_REVOKED"):read(self.f.grant,self.page)
            self.assertEqual(calls(),observed)
        print("CONTROLLER_STOP revoked=sticky no_extra=PASS",flush=True)

    def test_persistent_bad_metadata_never_falls_back(self):
        context,_,calls=self.controller(10)
        with context as (read,running):
            for count in (6,10):
                with self.assertRaisesRegex(Refusal,"GITHUB_BLOB_INVALID"):read(self.f.grant,self.page)
                self.assertEqual(len(calls()),count)
                self.assertTrue(running())
            observed=calls()
            with self.assertRaisesRegex(Refusal,"GH_CALL_BUDGET_EXHAUSTED"):read(self.f.grant,self.page)
            self.assertEqual(calls(),observed)
        print("CONTROLLER_PERSISTENT_BAD refused=6+4 budget=10 no_fallback=PASS",flush=True)


if __name__=="__main__":
    print("PID",os.getpid(),"PYTHON",sys.version.split()[0],flush=True)
    unittest.main(verbosity=2)
