# R07 — PASS_SCOPE_FIXED_DOC_PIN_DEV_ONLY / CONNECT

Claim #7720696874. Distinct from baseline core+presentation #7720573886 / terminal #7720686748, and active F24 #7720692098. No replay of admission or native handler qualification. Main pre-test d8e3a3b80f979d3db49741bd7862a57bf6addaab.

## Primary inputs / limits

Renderer blob 4563d871faa1c1529fb30c17e2c1bb1dea1fdefe: JSON-decode GUARD= RHS, extract from def observe( up to async def consultation_status (exclusive). Exact 459 B, FNV32 e0c3ad81 remote/local, local Git e18f0541f4ecd6ea7aa6ac69d0731ff864f80cb2 and SHA256 3426e7af889b4cf9aa54cad04bde758333f5387274499321709b5e5bd4704ac0. Candidate handler a9ceb4c5821ff66a81337eaf970381179addd8a1 (1730 B); historic.json blob 979100eaf07db4b9183ea510e83e01c0e26cbf1e (1141 B); bundle.json ff4d7ca31a8ab9d8eeaae08954d52b0942061149 recovered per prior receipt. All 4 Git pins matched before/after. Python -I -B; verified bytes compiled directly, FastAPI 0.128.2 / Starlette 0.50.0 actual response and threadpool. read_status and peek_session are synthetic facades; ROOT private scratch and synthetic OWNER/NO_STORE supplied in namespace. Original SCOPE and DOC_SHA maintained; no install, actual grant, mount, server, socket, host, model, project, product mutation or activation.

## Executed

PID592 stdout below; outer tool reported status1 despite inner PROCESS_EXIT=0. Confirmed direct command python -I -B test-pin-boundary.py PID614, tool success, same five outcomes and four pre/post pins. Confirmation not counted again.

~~~text
pid 592 pins_pre 4 foreign_sha256 6f6f106a53770fdbdc0fb00b9b1fca5611dd69af27cb9107ed76966dd8da50ba
exact_historic 200 document_present True UNKNOWN preserved
foreign_archive 503 document_present False UNKNOWN preserved
valid_json_byte_mutation 503 document_present False UNKNOWN preserved
missing_file 503 document_present False UNKNOWN preserved
exact_restored 200 document_present True UNKNOWN preserved
pins_post 4 PASS_SCOPE_FIXED_DOC_PIN_DEV_ONLY 5/5
PROCESS_EXIT=0
~~~

First terminal Git cc3943ab7e5e91e66244070d2978da985a23ff18, SHA256 34f190e6fcc61bb6fa75cffb37dfa9ca7d4ce2fe3798402aa1798d520b6ba28b. Exact historic SHA256 f9efbcdc7b2935dafb3b4b1cfaed19ecd115385bb7098619c1172971f63fdb61 unchanged. The archive is valid for prior UI fixture composition but rejected by this existing closed historical server pin; the same JSON plus trailing whitespace also refused. No leak of document in 503. Restoration of original bytes returns 200 under synthetic session and grant. This is correct fail-closed behavior, not a bug. Decision: NO_CHANGE_REQUIRED for closed historical fixture; no repin or broaden grant. Future M05 authorized composition requires explicit source/fixture identity and independent runtime admission; UI compatibility alone does not establish server compatibility. Not proof of session auth, native server, actual end-to-end admission or production. No new gate. No cost addition.

## Reproducer

In fresh private scratch: copy exact excerpt to observe.py, candidate blob to handler.py, historic blob to historic.json and prior archived bundle to bundle.json. Save following script as test-pin-boundary.py including final LF. Git ecc2a2ce847a2b76de9b2b006a51a8cdf35984b0 / SHA256 7209f1529e4b71befadc442246021af67e35986e2927c9fd5562a7a7b7070501. Run python -I -B test-pin-boundary.py.

~~~python
import asyncio, hashlib, json, os, time
from pathlib import Path
from types import SimpleNamespace as NS
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
ROOT=Path.cwd()
SCOPE=('owned','p1','t1')
DOC_SHA='f9efbcdc7b2935dafb3b4b1cfaed19ecd115385bb7098619c1172971f63fdb61'
OWNER=('fixture','issuer','user','org')
NO_STORE={'Cache-Control':'no-store'}
def gitblob(b): return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
files={'observe.py':'e18f0541f4ecd6ea7aa6ac69d0731ff864f80cb2','handler.py':'a9ceb4c5821ff66a81337eaf970381179addd8a1','historic.json':'979100eaf07db4b9183ea510e83e01c0e26cbf1e','bundle.json':'ff4d7ca31a8ab9d8eeaae08954d52b0942061149'}
def pins():
    for p,h in files.items(): assert gitblob((ROOT/p).read_bytes())==h,p
pins()
b=(ROOT/'observe.py').read_bytes(); h=2166136261
for c in b: h=((h^c)*16777619)&0xffffffff
assert len(b)==459 and h==0xe0c3ad81
status={'source':'PINNED_CLOSED_DEV','scope':list(SCOPE),'execution':'UNKNOWN','verified_completion':'UNKNOWN'}
def read_status(grant,scope):
    assert grant=='fixture-only' and scope==SCOPE
    return status.copy()
sess=NS(provider=OWNER[0],issuer=OWNER[1],user_id=OWNER[2],org_id=OWNER[3],expires_at=int(time.time())+600,access_token='synthetic-only')
def peek_session(request): return sess
for name in ['observe.py','handler.py']:
    exec(compile((ROOT/name).read_bytes(),name,'exec'),globals())
request=NS(app=NS(state=NS(ui_surface='webapp',auth_required=True,m05_consultation_grant='fixture-only')),query_params={},headers={})
original=(ROOT/'historic.json').read_bytes()
assert hashlib.sha256(original).hexdigest()==DOC_SHA
foreign=json.dumps(json.loads((ROOT/'bundle.json').read_bytes())['nominal'],ensure_ascii=False,separators=(',',':')).encode()
assert hashlib.sha256(foreign).hexdigest()!=DOC_SHA
print('pid',os.getpid(),'pins_pre',len(files),'foreign_sha256',hashlib.sha256(foreign).hexdigest(),flush=True)
path=ROOT/'consultation-projection.json'
async def check(label, raw, expected):
    if raw is None: path.unlink(missing_ok=True)
    else: path.write_bytes(raw)
    r=await consultation_status(request)
    body=json.loads(r.body)
    assert r.status_code==expected,(label,r.status_code,body)
    assert r.headers['cache-control']=='no-store'
    assert body['execution']==body['verified_completion']=='UNKNOWN'
    if expected==200:
        assert body['document']==json.loads(original) and body['document_sha256']==DOC_SHA
        assert body['environment']=='SYNTHETIC_DEV_ONLY'
    else:
        assert body=={'source':'UNAVAILABLE','execution':'UNKNOWN','verified_completion':'UNKNOWN'}
    print(label,r.status_code,'document_present', 'document' in body,'UNKNOWN preserved',flush=True)
async def main():
    await check('exact_historic',original,200)
    await check('foreign_archive',foreign,503)
    await check('valid_json_byte_mutation',original+b' ',503)
    await check('missing_file',None,503)
    await check('exact_restored',original,200)
try: asyncio.run(main())
finally: path.unlink(missing_ok=True)
pins(); print('pins_post',len(files),'PASS_SCOPE_FIXED_DOC_PIN_DEV_ONLY 5/5',flush=True)
~~~
