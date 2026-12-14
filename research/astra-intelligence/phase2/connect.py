"""Integration tests in an isolated pinned source tree. No git fetch."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(HERE.parent)]
from replay import verified_copy, blob, LOG, SCRIPTS
from astra2.evidence import exposure, visibility
from astra2.reasoning import fee
from astra2.strategy import require
from tests.transfer import projection

PINS = {
 'jarvis/hermes_document.py': ('8480f771924b92b7b098ba5fe3086d753c7c2e64','4857a3b005410efa0966114c4c3d4b968278a6fc'),
 'tools/m06_l10_receipt_dev_test.py': ('HEAD','f3546c85b30745335437e66680527a358c74a89d'),
 'tools/m02_pilot_reference.py': ('HEAD','1b3de15cbc139af4231f41b84dd816100250bad7'),
 'tools/m01_context_fixture.py': ('HEAD','37c146af8aa0d811e33010e9d373363abba3054b'),
}
F29 = '8cdef1e3fff8317077a5b617c76e78245e83dfc8:evidence/m06/relay-coverage-reuse-dev-20261213/'


def git(ref):
    return subprocess.check_output(['git','--no-lazy-fetch','show',ref],cwd=ROOT)


def exercise(root):
    verified_copy(ROOT,root)
    for path, (ref, pin) in PINS.items():
        raw = git(ref+':'+path)
        require(blob(raw) == pin,path)
        (root/path).write_bytes(raw)
    sys.path[:0] = [str(root),str(root/SCRIPTS)]
    from jarvis.memory import document_page
    from jarvis.hermes_document import document_result, _checked_projection
    from tools.m06_l10_native_find_dev import verify_find_receipt
    from tools.m06_l10_receipt_dev_test import fixture, PATH
    from tools.m01_mission_timing import summarize
    from tools.m02_pilot_reference import reference, parse_pilot_json, pilot_task
    from examples import mission_fields

    raw = (root/LOG).read_bytes()
    report = summarize(raw,expected_blob=blob(raw))
    fields = mission_fields(report)
    require(fields['tokens'] == (927,871,86) and fields['calls'] == 2)
    tasks = [pilot_task('A',True,True,1),pilot_task('B',False,True,3)]
    result = reference(parse_pilot_json(json.dumps(tasks)))
    require(result['decision']=='A' and result['execution_authorized'] is False)
    skill = git(F29+'receipt-skill-native-candidate/SKILL.md')
    h = hashlib.sha256(skill).hexdigest()
    require(blob(skill)=='486d74b7c5712d8c886bd9a8dfe87f3d5599a795' and
            ('RENDER_SHA256 '+h+' BYTES 2023').encode() in git(F29+'F29_EXACT_CANDIDATE_RENDER_LOCAL.log'))
    trace = exposure(h,(('b','fixed',(),()), ('f','fixed',(h,),(h,)), ('r','fixed',(),())))
    require(trace == 'EXPOSURE_ONLY')
    data = {}
    for case in projection():
        i, doc = case['id'], case['document']
        _, memory, grant = fixture(root, i.lower(), doc)
        pinned = memory.read_document(grant,PATH)
        require(pinned.blob == case['blob'])
        pages = [document_page(pinned,k) for k in range(len(pinned.segments))]
        quotes = doc.splitlines()
        queries = [case['literal']]
        if i in ('D01','D02'):
            quotes = quotes[:1]
        if i in ('D07','D08'):
            queries.append('décision définitive')
            quotes = [doc[doc.index('décision définitive'):].strip()]
        for query in queries:
            args = dict(path=PATH,commit=grant.commit,find=query)
            result = document_result(grant,args,memory.read_document,lambda:True)
            hit = json.loads(_checked_projection(grant,args,result))
            check = visibility(hit['search'],tuple(quotes))
            require(check['visible'] == (query != 'A-9'))
            if check['visible']:
                for quote in quotes:
                    verified = verify_find_receipt(grant,PATH,query,quote,pages,hit,
                        lambda g,p: g==grant and p==PATH and memory.head()==g.commit)
                    require(verified['claim_status']=='UNKNOWN' and verified['authority_granted'] is False)
            if i in ('D05','D06'):
                base, rate = (r['excerpt'].split('|')[1].strip() for r in hit['search']['matches'])
                amount = int(base.removeprefix('base de calcul ').removesuffix(' EUR').replace(' ',''))
                number, unit = rate.removeprefix('taux applicable ').split()
                check['fee_eur'] = str(fee(amount,int(number),unit))
                require(check['fee_eur']+' EUR'==case['dev_oracle'])
            data[i+' '+query] = check
    return dict(M01=fields,M02='synthetic A', M04_M06=data, F29_archived_render=h,
                F29_synthetic_trace=trace, model=False, native_activation=False)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(exercise(Path(tmp)),indent=2,ensure_ascii=False))
