"""M06: same authentic subject and accepted receipt, rotated fixture signature."""
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import tempfile
from unittest.mock import patch

from dev.m02.authorized_closed_advice import after_deferred_calculation
from dev.m04.authorized_decision_facts import for_decision
from dev.m04.authorized_decision_facts_fixture import fixture
from dev.m04 import signed_advice_restart_fixture as source
from jarvis.authorized_advice_readback import BOUND, advice_for_current, capture_advice_basis
from jarvis.core import Store, canonical

HERE=Path(__file__).resolve().parent
KEYS=("documents","queries","matched_terms","distinct_matched_lines","total_occurrences")

def main():
    example=runpy.run_path(str(HERE/"dev/m05/lease-readback/test_authorized_advice_view.py"))["Example"]
    with tempfile.TemporaryDirectory(prefix="m06-rotated-auth-wire-") as tmp:
        originals=[]
        equivalents=[]
        authentic=source.signed.signed
        def two_wires(key,claim):
            result=authentic(key,claim)
            if claim["action"]=="read":
                originals.append(result)
                alternatives=dict(claim,expires_at=claim["expires_at"]+13)
                equivalents.append(authentic(key,alternatives))
            return result
        with patch.object(source.signed,"signed",two_wires):
            demo,original=fixture(Path(tmp),"nominal",example)
        echo,=originals
        rotated,=equivalents
        assert original==echo and original!=rotated
        assert Path(demo.state["checkout"]).exists() is False
        before=demo.snapshot()
        baseline=demo.serve()
        with Store(demo.db,demo.stock) as view,Store(demo.db,demo.stock) as fence:
            # Both are real signatures for the same full claims other than expiry.
            orig_claims=demo.controller.check_wire(original,"read")["claims"]
            new_claims=demo.controller.check_wire(rotated,"read")["claims"]
            assert new_claims["expires_at"]==orig_claims["expires_at"]+13
            assert {k:v for k,v in orig_claims.items() if k!="expires_at"}=={k:v for k,v in new_claims.items() if k!="expires_at"}
            def inputs(wire,readback):
                return dict(signed_read=wire,current_readback=readback,checkpoint_dir=demo.path,may_release=lambda:True)
            with fence.tx():
                orig=demo.controller.read_result(view,original)
                assert demo.controller.read_result(view,rotated)==orig
                cfg=inputs(original,orig)
                anchored=capture_advice_basis(demo.controller,view,fence,authority_revision=7,**cfg)
                held=advice_for_current(demo.controller,view,fence,**cfg)
                assert anchored is not None and held.status==BOUND
                facts=for_decision(held,orig,requested_tools=("git.source",),may_release=cfg["may_release"])
                del held,cfg
            assert not view.db.in_transaction and not fence.db.in_transaction
            one,=facts["tools"]
            tests=one["archived_tests"]
            assert tests["state"]=="POSITIF_CONSIGNE" and all(r["constat"]=="PASS" for r in tests["references"])
            # The same authentic supported proposal persists outside the lock;
            # it cannot acquire new provenance when a valid signature changes.
            advisory=canonical(dict(action="VERIFY_REAL_PILOT_USE",tool="git.source",
                                   evidence=[r["ref"] for r in tests["references"]],usage="NON_ETABLI"))
            unchanged_id=7
            with fence.tx():
                current=demo.controller.read_result(view,original)
                admitted=after_deferred_calculation(anchored,demo.controller,view,fence,
                     authority_revision=unchanged_id,tool="git.source",proposal=advisory,**inputs(original,current))
                assert admitted["status"]=="NON_AUTHORIZING_ADVICE" and admitted["advice"]==json.loads(advisory)
                assert admitted["authority_granted"] is False
            with fence.tx():
                current=demo.controller.read_result(view,rotated)
                assert current==orig and [current["result"][k] for k in KEYS]==[7,19,3,3,3]
                withheld=after_deferred_calculation(anchored,demo.controller,view,fence,
                     authority_revision=unchanged_id,tool="git.source",proposal=advisory,**inputs(rotated,current))
                assert withheld=={"status":"COUNTS_ONLY","advice":None,"authority_granted":False}
                tasks=view.status()
                active,=tasks["tasks"]
                assert (active["status"],active["attempts"],active["generation"])==("DONE_VERIFIED",1,1)
                assert len(tasks["receipts"])==1
                assert view.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1
            assert before==demo.snapshot() and demo.serve()==baseline
    print(canonical(dict(scope="DEV_SYNTHETIC_REAL_SIGNED_KEEP_COUNTS_ON_WIRE_ROTATION",
      same_subject_and_same_owner_receipt=True, validated_two_real_fixture_wires=True,
      same_server_revision=True,current_counts=[7,19,3,3,3],
      original_proposal_status=admitted["status"],proposed_action_was_calculated_outside_fence=True,
      later_wire_current_and_valid=True,rotated_proposal_status=withheld["status"],no_new_advice=True,
      proposal_sha256=sha256(advisory.encode()).hexdigest(),one_existing_lease_and_attempt=True,
      immutable_html_and_store=True,no_live_transport=True,no_oracle=True,no_model_invoked=True)))

if __name__=="__main__":
    main()
