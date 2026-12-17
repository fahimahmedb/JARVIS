"""Reproduce the exact synthetic M03 positive and independent M06 zero views."""
import hashlib
import json
from pathlib import Path
from render_lease_document_check import render_document_check

HERE=Path(__file__).resolve().parent
def read(name,expected_sha):
    b=(HERE/name).read_bytes()
    if hashlib.sha256(b).hexdigest()!=expected_sha:
        raise ValueError("The exact scoped DEV capture is missing or changed.")
    return json.loads(b)

def render(prefix, fixture_sha, expectation_sha):
    e=read(prefix+"-readback.synthetic.json",fixture_sha)
    s=read(prefix+"-expectation.synthetic.json",expectation_sha)
    scope=dict(expected_task_id=s["expected_task_id"],expected_receipt=s["expected_receipt_sha256"],authorized=True)
    return render_document_check(e,**scope),render_document_check(None,**scope)

positive, neutral=render("m03-live-worker-public",
    "c893bed179ec7b721cafed6a7d7a58b75be09b9f380d7ddec59b136f8693f4e0",
    "139db22c6f25f6e7ca7ce55860f7fc1f2fcd9ed5424682c08796ed7796500030")
zero, also_neutral=render("m06-native-zero",
    "54a09e0fbef0c2095bad2eab7e8ec1de6300dbf1f41731c8a1c2867d48dc4db1",
    "35c2d7b937d818d4b54cbb3e7c7a2aaeb1305067ad16f200a3261c129c1b0cf5")
if neutral!=also_neutral: raise ValueError("Unavailable views differ by fixture identity.")
out={}
for name,body in (("fixture",positive),("zero",zero),("neutral",neutral)):
    out[name]=dict(html=body.decode(),blob=hashlib.sha1(b"blob "+str(len(body)).encode()+b"\x00"+body).hexdigest())
print(json.dumps(out,ensure_ascii=False))
