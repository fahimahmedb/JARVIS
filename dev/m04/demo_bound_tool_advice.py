"""Print only the redacted outputs of the two-phase synthetic advice integration."""
from pathlib import Path
from tempfile import TemporaryDirectory

from dev.m04.bound_tool_advice import MODE,project_for_recipient,seal_after_readback,verify_and_prepare
from dev.m04.bound_tool_advice_fixture import make
from dev.m04.git_document_fixture import make_local_git_adapter,make_local_git_exact_loader
from dev.m04.l06_representative_fixture import fixture_lease
from jarvis.authorized_document_reader import L06_MAX_FILE
from jarvis.core import Refusal,canonical,digest


def run_case(mode):
    with TemporaryDirectory() as tmp:
        git,rq,sizes=make(Path(tmp),mode=mode)
        ls=fixture_lease(rq)
        running=lambda context:context==ls
        adapter=make_local_git_adapter(git,rq["repository"],rq["commit"],running,max_file_bytes=L06_MAX_FILE)
        observation=adapter.read(rq,ls)
        expected=adapter.verify(rq,ls,observation)
        exact=make_local_git_exact_loader(git,rq["commit"],max_file_bytes=L06_MAX_FILE)
        candidate=verify_and_prepare(rq,ls,observation,mode=MODE,load_exact=exact,
                                    is_running=running,max_file_bytes=L06_MAX_FILE)
        # Expected values come from the separate fixture controller, not the
        # candidate payload. There is deliberately no executed/signed M03 call here.
        receipt=digest(canonical(["FIXTURE_OUTER_RECEIPT",rq["task_id"],expected]).encode())
        readback=dict(task_id=rq["task_id"],status="VERIFIED_DOCUMENT_RESULT_AVAILABLE",
                      receipt_sha256=receipt,result=expected)
        ctx=dict(trusted_lease=ls,trusted_observation_sha256=observation["observation_sha256"],
                 trusted_receipt_sha256=receipt)
        companion=seal_after_readback(candidate,**ctx,trusted_candidate_sha256=candidate["candidate_sha256"],
                                    verified_readback=readback,may_seal=lambda:True)
        display=dict(**ctx,trusted_companion_sha256=companion["companion_sha256"])
        try:
            project_for_recipient(companion,**display,may_release=lambda:False)
        except Refusal:
            stop_refused=True
        else:
            raise RuntimeError("STOP improperly allowed release")
        return {"sizes":sizes,"counts":expected,"view":project_for_recipient(companion,**display,may_release=lambda:True),
                "stop_refused":stop_refused}


if __name__=="__main__":
    print(canonical(dict(scope="SYNTHETIC_GIT_READ_AND_SIMULATED_M03_READBACK_ONLY",
                         nominal=run_case("nominal"),redondant=run_case("copy"),
                         contradictoire=run_case("contradiction"),
                         oracle=False,original_files=False,model_calls=0,signed_store_used=False)))
