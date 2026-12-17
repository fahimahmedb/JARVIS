"""M04: verified facts may outlive explicitly absent advisory evidence (DEV only)."""
from pathlib import Path
import shutil
import signal
import tempfile
import unittest
from unittest.mock import patch

from dev.m04.bound_advice_checkpoint import checkpoint_bytes, private_checkpoint_bytes
from dev.m04.bound_tool_advice import (MODE, DocumentaryBasisUnavailable, prepare_with_summary,
                                      seal_after_readback, seal_from_committed)
from dev.m04.bound_tool_advice_fixture import make
from dev.m04.git_document_fixture import make_local_git_adapter, make_local_git_exact_loader
from dev.m04.l06_representative_fixture import fixture_lease
from dev.m04 import signed_advice_restart_fixture as fixture
from jarvis.authorized_advice_readback import BOUND, COUNT_ONLY, advice_for_current
from jarvis.authorized_document_reader import L06_MAX_FILE
from jarvis.core import Store, Refusal
from tests.test_m03_authorized_advice_readback import context


class CountOnlyWhenEvidenceAbsent(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="m04-optional-advice-")
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)

    def setup_case(self,mode):
        root=self.base/mode
        root.mkdir(mode=0o700)
        repo,request,_=make(root,mode=mode)
        lease=fixture_lease(request)
        current=[True]
        def guarded(v):
            return current[0] and v==lease
        rd=make_local_git_adapter(repo,request["repository"],request["commit"],guarded,max_file_bytes=L06_MAX_FILE)
        observation=rd.read(request,lease)
        load=make_local_git_exact_loader(repo,request["commit"],max_file_bytes=L06_MAX_FILE)
        reads=[]
        def observed_load(path,blob):
            reads.append(path)
            return load(path,blob)
        args=dict(mode=MODE,load_exact=observed_load,is_running=guarded,max_file_bytes=L06_MAX_FILE)
        return (request,lease,observation),args,reads,current

    def test_explicit_option_never_returns_a_semantic_candidate_from_literal_counts(self):
        primary,args,reads,_=self.setup_case("missing_one_requirement")
        result,checked=prepare_with_summary(*primary,**args,count_only_if_basis_missing=True)
        self.assertIsNone(result)
        self.assertEqual(len(reads),7)
        self.assertEqual(len(set(reads)),7)
        self.assertEqual([checked[k] for k in ("documents","queries","matched_terms","distinct_matched_lines","total_occurrences")],
                         [7,19,3,3,3])
        with self.assertRaises(DocumentaryBasisUnavailable):
            prepare_with_summary(*primary,**args)

    def test_missing_does_not_hide_duplicate_declaration_or_byte_mismatch(self):
        case,args,_,_=self.setup_case("missing_with_duplicate")
        with self.assertRaises(Refusal) as r:
            prepare_with_summary(*case,**args,count_only_if_basis_missing=True)
        self.assertNotIsInstance(r.exception,DocumentaryBasisUnavailable)
        case,args,_,_=self.setup_case("missing_with_malformed_card")
        with self.assertRaises(Refusal) as r:
            prepare_with_summary(*case,**args,count_only_if_basis_missing=True)
        self.assertNotIsInstance(r.exception,DocumentaryBasisUnavailable)
        case,args,_,_=self.setup_case("missing_one_requirement")
        parsed=args["load_exact"]
        def not_exact(path,blob):
            original=parsed(path,blob)
            return original[:-1]+b"x"
        with self.assertRaises(Refusal):
            prepare_with_summary(*case,**{**args,"load_exact":not_exact},count_only_if_basis_missing=True)

    def test_revocation_after_literal_verification_still_refuses_return(self):
        case,args,reads,allowed=self.setup_case("missing_one_requirement")
        def stop_after_verify(_):
            allowed[0]=False
            raise DocumentaryBasisUnavailable("M04_BOUND_ADVICE_REFUSED")
        with patch("dev.m04.bound_tool_advice._projection",side_effect=stop_after_verify):
            with self.assertRaises(Refusal) as r:
                prepare_with_summary(*case,**args,count_only_if_basis_missing=True)
        self.assertNotIsInstance(r.exception,DocumentaryBasisUnavailable)
        self.assertEqual(len(reads),7)

    def test_same_private_bytes_from_internal_receipt_or_legacy_signed_readback(self):
        case,args,_,_=self.setup_case("nominal")
        candidate,checked=prepare_with_summary(*case,**args)
        lease=case[1]
        receipt="f"*64
        auth=dict(trusted_lease=lease,trusted_candidate_sha256=candidate["candidate_sha256"],
                  trusted_observation_sha256=candidate["observation_sha256"],trusted_receipt_sha256=receipt)
        current=lambda:True
        historical=dict(status="VERIFIED_DOCUMENT_RESULT_AVAILABLE", task_id=lease["task_id"],
                        receipt_sha256=receipt,result=checked)
        old=seal_after_readback(candidate,**auth,verified_readback=historical,may_seal=current)
        internal=seal_from_committed(candidate,**auth,verified_result=checked,may_seal=current)
        self.assertEqual(internal,old)
        private={k:v for k,v in auth.items() if k!="trusted_candidate_sha256"}
        private["trusted_companion_sha256"]=internal["companion_sha256"]
        self.assertEqual(private_checkpoint_bytes(internal,**private,may_checkpoint=current),
                         checkpoint_bytes(old,**private,may_release=current,may_checkpoint=current))
        with self.assertRaises(Refusal):
            seal_from_committed(candidate,**auth,verified_result={**checked,"documents":6},may_seal=current)
        with self.assertRaises(Refusal):
            seal_from_committed(None,**auth,verified_result=checked,may_seal=current)
        with self.assertRaises(Refusal):
            private_checkpoint_bytes(internal,**private,may_checkpoint=lambda:False)

    def test_native_signed_count_only_without_checkpoint_and_sources(self):
        counts=[]
        statuses=[]
        for mode,step,expected in (("nominal","after",BOUND),
                                   ("missing_one_requirement","missing-basis",COUNT_ONLY)):
            root=self.base/mode
            root.mkdir(mode=0o700)
            _,_,state=fixture.initial(root,mode=mode)
            worker=fixture.fork(step,root)
            self.assertEqual(worker.returncode,-signal.SIGKILL if step=="after" else 0)
            raw=Path(state["checkout"]).resolve(strict=True)
            self.assertTrue(raw.is_relative_to(root) and raw!=root)
            shutil.rmtree(raw)
            ctrl,db,cache,wire=context(root)
            with Store(db,cache) as view,Store(db,cache) as fence:
                with fence.tx():
                    literal=ctrl.read_result(view,wire)
                    delivered=advice_for_current(ctrl,view,fence,signed_read=wire,current_readback=literal,
                                                 checkpoint_dir=root,may_release=lambda:True)
                    self.assertEqual(delivered.status,expected)
                    counts.append(delivered.readback["result"])
                    statuses.append(delivered.status)
                    if expected==COUNT_ONLY:
                        self.assertEqual((delivered.advice,delivered.resolve,delivered.version),(None,None,None))
                        self.assertFalse((root/"sealed-checkpoint").exists())
                        self.assertFalse((root/"controller-pins").exists())
                    else:
                        self.assertEqual(delivered.resolve("E03",2)["constat"],"PASS")
                self.assertEqual(len(view.status()["receipts"]),1)
                self.assertEqual(view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0],1)
        self.assertEqual(statuses,[BOUND,COUNT_ONLY])
        self.assertEqual(counts[0],counts[1])


if __name__=="__main__":
    unittest.main()
