"""Current native M03 proof -> exact M02 deterministic rule, never a provider."""

from hashlib import sha1, sha256
import json
from pathlib import Path
import runpy
import tempfile

HERE=Path(__file__).resolve().parent
BASE=runpy.run_path(str(HERE/"test_authorized_advice_view.py"))
from native_release import UNAVAILABLE

M02_PIN="a117d225dc83be01f8982c6a80d63bca101ec580"
RULE_BLOB="ed197865ef7ffc14ecb312b7c3519f662ab90cf4"
RULE_LABEL="confirmé par la règle M02 sans modèle".encode()

def main():
    source=(BASE["REPO"]/"dev/m02/l06_tool_judgment.py").read_bytes()
    assert sha1(f"blob {len(source)}\0".encode()+source).hexdigest()==RULE_BLOB
    from dev.m02.l06_tool_judgment import direct_judgment
    results={}
    with tempfile.TemporaryDirectory(prefix="m05-bound-m02-") as tmp:
        for mode,action in (("nominal","VERIFY_REAL_PILOT_USE"),("contradiction","RECONCILE_SOURCE_TEST")):
            root=Path(tmp)/mode
            x=BASE["Example"](root,BASE["demo"](root,mode,"after"),mode)
            initial=x.snapshot()
            seen=[]
            def exact(view,current,*,intent):
                r=direct_judgment(view,current,intent=intent)
                assert r["public_action"]==action
                assert r["wire_calls"]==r["tool_calls"]==0 and not r["new_execution_authority"]
                seen.append(r["public_action"])
                return r

            absent=x.serve()
            assert RULE_LABEL not in absent and "Avis documentaire M04".encode() in absent
            page=x.serve(decision_rule=exact)
            assert seen==[action,action] and RULE_LABEL in page
            assert page.replace(b", "+RULE_LABEL,b"")==absent
            assert [int(n) for n in BASE["COUNTS"].findall(page)]==[7,19,3,3,3]

            # Refuse the M02 attribution if its selected proof comes from some
            # other tool, even if M04 itself still verified the opinion.
            def different_scope(view,current,*,intent):
                r=direct_judgment(view,current,intent=intent)
                r["synthetic_reviewed_evidence"]=[{"source":"E03","ligne":1}]
                return r
            assert x.serve(decision_rule=different_scope)==absent

            try:
                assert x.serve(after_prepare=lambda:setattr(x,"permit",None), decision_rule=exact)==UNAVAILABLE
                assert seen==[action,action,action]
            finally:
                x.permit=x.original
            assert initial==x.snapshot()
            results[mode]=dict(decision=action,native_rule_only=True,wire_calls=0,tool_calls=0,
                body_sha256=sha256(page).hexdigest(),trusted_recheck_calls=2,
                wrong_scope_m04_only=True,revocation_after_prepare_neutral=True)

        root=Path(tmp)/"m04-case-only"
        no_rule=BASE["Example"](root,BASE["demo"](root,"one_archived_failure","after"),"absent-rule")
        def no_call(*args,**kwargs):
            raise AssertionError("an unsupported sense-making path must not invoke M02")
        only_m04=no_rule.serve(decision_rule=no_call)
        assert "Identifier la cause de l’échec archivé".encode() in only_m04 and RULE_LABEL not in only_m04

    print(json.dumps(dict(m02_commit=M02_PIN,m02_blob=RULE_BLOB,results=results,
        m02_unsupported_category_not_called=True,signed_current_m03_readback=True,
        detached_companions=True,models_called=0,iphone=False,deployed=False),sort_keys=True,indent=2))

if __name__=="__main__":
    main()
