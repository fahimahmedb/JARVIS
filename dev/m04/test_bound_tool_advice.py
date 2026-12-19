from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dev.m04.bound_tool_advice import MODE,prepare_with_summary,project_for_recipient,resolve_citation,seal_after_readback,verify_and_prepare
from dev.m04.bound_tool_advice_fixture import make
from dev.m04.git_document_fixture import make_local_git_adapter,make_local_git_exact_loader
from dev.m04.l06_representative_fixture import fixture_lease,SIZES
from jarvis.authorized_document_reader import L06_MAX_FILE
from jarvis.core import Refusal,canonical,digest


class JustificationFromTheSameRead(unittest.TestCase):
    def make(self,mode):
        life=TemporaryDirectory()
        self.addCleanup(life.cleanup)
        repo,request,sizes=make(Path(life.name),mode=mode)
        self.assertEqual(sizes,SIZES)
        self.assertEqual(sum(sizes),696062)
        ls=fixture_lease(request)
        def allowed(candidate):
            return self.open and candidate==ls
        self.open=True
        reader=make_local_git_adapter(repo,request["repository"],request["commit"],allowed,max_file_bytes=L06_MAX_FILE)
        observation=reader.read(request,ls)
        self.assertEqual(observation["found"]["queries"],19)
        loader=make_local_git_exact_loader(repo,request["commit"],max_file_bytes=L06_MAX_FILE)
        args=dict(mode=MODE,load_exact=loader,is_running=allowed,max_file_bytes=L06_MAX_FILE)
        verified_summary=reader.verify(request,ls,observation)
        self.outer=dict(status="VERIFIED_DOCUMENT_RESULT_AVAILABLE",task_id=request["task_id"],
            receipt_sha256=digest(canonical(["SIMULATED_OUTER_RECEIPT",request["task_id"]]).encode()),
            result=verified_summary)
        return request,ls,observation,args

    def bundle(self,mode):
        rq,ls,obs,args=self.make(mode)
        prepared=verify_and_prepare(rq,ls,obs,**args)
        bound=seal_after_readback(prepared,trusted_lease=ls,trusted_candidate_sha256=prepared["candidate_sha256"],
            trusted_observation_sha256=obs["observation_sha256"],trusted_receipt_sha256=self.outer["receipt_sha256"],
            verified_readback=self.outer,may_seal=lambda:self.open)
        authority=dict(trusted_lease=ls,trusted_observation_sha256=obs["observation_sha256"],
                       trusted_receipt_sha256=self.outer["receipt_sha256"],
                       trusted_companion_sha256=bound["companion_sha256"],may_release=lambda:self.open)
        return bound,authority

    def test_decision_is_grounded_in_the_exact_artefacts_and_not_counts(self):
        normal,a=self.bundle("nominal")
        literal=self.outer["result"]
        conflict,b=self.bundle("contradiction")
        self.assertEqual(self.outer["result"],literal)
        ordinary=project_for_recipient(normal,**a)
        failed=project_for_recipient(conflict,**b)
        self.assertEqual(ordinary["decision"],"USAGE_REEL_NON_ETABLI")
        self.assertEqual(failed["decision"],"ABSTENTION_SUR_PREUVES_CONTRADICTOIRES")
        self.assertEqual(failed["perimetre"],"FIXTURE_SYNTHETIQUE_DEV")
        self.assertEqual(ordinary["outils"][:1]+ordinary["outils"][2:],failed["outils"][:1]+failed["outils"][2:])
        self.assertEqual(ordinary["outils"][1]["test"]["sources"],[{"source":"E03","ligne":2}])
        self.assertEqual(failed["outils"][1]["test"]["sources"],[{"source":"E04","ligne":1},{"source":"E03","ligne":2}])
        self.assertEqual(failed["outils"][1]["usage"]["etat"],"NON_ETABLI")

    def test_copy_does_not_change_the_advice_or_count_as_independent(self):
        copy,c=self.bundle("copy")
        v=project_for_recipient(copy,**c)
        self.assertEqual(v["decision"],"USAGE_REEL_NON_ETABLI")
        self.assertEqual(v["outils"][1]["test"]["preuves_distinctes"],1)

    def test_counts_only_or_missing_evidence_are_refused(self):
        rq,ls,obs,args=self.make("missing")
        with self.assertRaises(Refusal):
            verify_and_prepare(rq,ls,obs["found"],**args)
        with self.assertRaises(Refusal):
            verify_and_prepare(rq,ls,obs,**args)

    def test_same_number_of_queries_all_correspondence_cannot_cross_attempt(self):
        nominal,a=self.bundle("nominal")
        changed,b=self.bundle("contradiction")
        with self.assertRaises(Refusal):
            project_for_recipient(nominal,**b)
        with self.assertRaises(Refusal):
            project_for_recipient(changed,**{**b,"trusted_receipt_sha256":"a"*64})

    def test_stop_or_public_view_cannot_expose_private_binding(self):
        nominal,a=self.bundle("nominal")
        raw=canonical(project_for_recipient(nominal,**a))
        for private in (nominal["receipt_sha256"],nominal["observation_sha256"],nominal["companion_sha256"],
                        "lease_id","task_id","repo","evidence/lot","JARVIS_FIXTURE_EVIDENCE", "journal_fixture"):
            self.assertNotIn(private,raw)
        self.open=False
        with self.assertRaises(Refusal):
            project_for_recipient(nominal,**a)

    def test_candidate_cannot_be_sealed_without_exact_readback_and_live_authority(self):
        rq,ls,obs,args=self.make("nominal")
        candidate=verify_and_prepare(rq,ls,obs,**args)
        gate=dict(trusted_lease=ls,trusted_candidate_sha256=candidate["candidate_sha256"],
            trusted_observation_sha256=obs["observation_sha256"],trusted_receipt_sha256=self.outer["receipt_sha256"],
            verified_readback=self.outer,may_seal=lambda:self.open)
        x=dict(self.outer,result={**self.outer["result"],"queries":20})
        for altered in ({**gate,"verified_readback":x},{**gate,"trusted_candidate_sha256":"a"*64},
                        {**gate,"trusted_receipt_sha256":"b"*64}):
            with self.assertRaises(Refusal):
                seal_after_readback(candidate,**altered)
        self.open=False
        with self.assertRaises(Refusal):
            seal_after_readback(candidate,**gate)

    def test_select_one_cited_factual_claim_with_no_raw_excerpt_or_public_path(self):
        companion,gate=self.bundle("contradiction")
        fact=resolve_citation(companion,source="E04",line=1,**gate)
        self.assertEqual(fact,dict(perimetre="FIXTURE_SYNTHETIQUE_DEV",
            repere=dict(source="E04",ligne=1),outil="git.source",etape="TEST",constat="FAIL"))
        self.assertNotIn("audit",project_for_recipient(companion,**gate))
        self.assertNotIn("JARVIS_FIXTURE_EVIDENCE",canonical(fact))
        self.assertNotIn("lease",canonical(fact))

    def test_not_cited_claim_and_citation_of_another_attempt_are_refused(self):
        duplicate,gate=self.bundle("copy")
        # E04/1 exists in the source but is not either retained distinct proof
        # row chosen by the view in this case.
        ref=project_for_recipient(duplicate,**gate)["outils"][1]["test"]["sources"][0]["source"]
        other="E03" if ref=="E04" else "E04"
        line=2 if other=="E03" else 1
        with self.assertRaises(Refusal):
            resolve_citation(duplicate,source=other,line=line,**gate)
        conflict,foreign=self.bundle("contradiction")
        with self.assertRaises(Refusal):
            resolve_citation(conflict,source="E04",line=1,**gate)
        self.open=False
        with self.assertRaises(Refusal):
            resolve_citation(conflict,source="E04",line=1,**foreign)

    def test_return_exact_existing_summary_after_one_verification_not_a_second_scan(self):
        rq,ls,obs,args=self.make("nominal")
        reads=[]
        old=args["load_exact"]
        def count(path,blob):
            reads.append((path,blob))
            return old(path,blob)
        expected=self.outer["result"]
        candidate,checked=prepare_with_summary(rq,ls,obs,**{**args,"load_exact":count})
        self.assertEqual(len(reads),7)
        self.assertEqual(checked,expected)
        self.assertEqual(candidate["counts_sha256"],digest(canonical(checked).encode()))
        self.assertNotIn("view",checked)

    def test_revocation_after_initial_guard_before_return_is_not_a_release(self):
        companion,gate=self.bundle("contradiction")
        moment=iter((True,False))
        with self.assertRaises(Refusal):
            project_for_recipient(companion,**{**gate,"may_release":lambda:next(moment)})
        moment=iter((True,True,False))
        with self.assertRaises(Refusal):
            resolve_citation(companion,source="E04",line=1,**{**gate,"may_release":lambda:next(moment)})

    def test_resigned_candidate_or_unavailable_receipt_is_not_an_authority(self):
        rq,ls,obs,args=self.make("nominal")
        candidate=verify_and_prepare(rq,ls,obs,**args)
        gate=dict(trusted_lease=ls,trusted_candidate_sha256=candidate["candidate_sha256"],
            trusted_observation_sha256=obs["observation_sha256"],trusted_receipt_sha256=self.outer["receipt_sha256"],
            verified_readback=self.outer,may_seal=lambda:self.open)
        edited={k:v for k,v in candidate.items() if k!="candidate_sha256"}
        edited["view"]={**edited["view"],"decision":"PRODUCTION_OK"}
        edited["candidate_sha256"]=digest(canonical(edited).encode())
        with self.assertRaises(Refusal):
            seal_after_readback(edited,**gate)
        with self.assertRaises(Refusal):
            seal_after_readback(candidate,**{**gate,"verified_readback":dict(self.outer,status="BLOCK")})
