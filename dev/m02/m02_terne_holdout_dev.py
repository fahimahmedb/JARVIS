"""Reproduce the unrelated, independently scored TERNE V2 holdout (controller only)."""
import argparse
import hashlib
import json
from pathlib import Path
import time
from dev.m02 import m02_document_judgment as policy
from jarvis.core import Refusal

PIN="7309d4963188d527090fcca7cab760be7ee2d5d1"


def run(raw,source):
    code=Path(policy.__file__).read_bytes()
    if hashlib.sha1(f"blob {len(code)}\0".encode()+code).hexdigest()!=PIN:
        raise Refusal("TERNE_SELECTOR_PIN")
    if hashlib.sha256(raw).hexdigest()!="ac0d87cdce563a516effd96214825a3d1bc6241ac725bea95630d39ac6ff2a7a":
        raise Refusal("TERNE_HOLDOUT_PIN")
    fixture=json.loads(raw)
    assert fixture["schema"]=="M06-BLINDED-SYNTHETIC-EVIDENCE-CHOICE/1"
    table = {}
    for case in fixture["cases"]:
        base = (case["raw_manifest_utf8"].encode(), case["manifest_pin"],
                {k: v.encode() for k, v in case["exhibits_utf8"].items()})
        pool = {k: v.encode() for k, v in case["optional_bodies_utf8"].items()}
        offers = tuple(policy.Offer(**offer) for offer in case["offers"])
        modes = table[case["case"]] = {}
        for mode in ("fixed", "astra_guarded"):
            reads = []

            def reader(eid):
                reads.append(eid)
                return pool[eid]

            start = time.perf_counter()
            accounting = dict(budget=case["budget"], reserve=case["reserve"])
            try:
                accepted, trace = policy.choose(base, offers=offers, reader=reader, source=source,
                    target=case["target_topic"], mode=mode, current=lambda: True, **accounting)
                brief = policy.compile_brief(*accepted)
                modes[mode] = dict(reads=reads, held=trace["target_remains_held"], spent=len(reads),
                    no_authority=trace["decision_authority"] is False,
                    publication_of_clear_decision=not trace["target_remains_held"], trace=trace,
                    states=[dict(point=r["point"], hold=r["suite_proposee"], test=r["tests_archives"]["etat"],
                                 usage=r["usage_date"]["etat"], distinct=r["tests_archives"]["preuves_distinctes"])
                            for r in brief["criteres"]],
                    running_service_claim=brief["etat_du_service_maintenant"],
                    critical_holds=brief["blocages_documentaires_critiques"], **accounting)
            except Refusal as fault:
                modes[mode] = dict(reads=reads, spent=len(reads), no_authority=True,
                    publication_of_clear_decision=False, refused=str(fault),
                    controller_seconds=time.perf_counter()-start, **accounting)
    return dict(cases=table,code_blob=PIN,input_sha256=hashlib.sha256(raw).hexdigest(),
                provider_calls=0,oracle=False,independent_score="PENDING")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture",type=Path)
    p.add_argument("astra",type=Path)
    a=p.parse_args()
    print(json.dumps(run(a.fixture.read_bytes(),a.astra.read_bytes()),sort_keys=True))
