import hashlib,json
from pathlib import Path
from render_lease_document_check import render_document_check
e=json.loads(Path("m03-live-worker-public-readback.synthetic.json").read_bytes())
s=json.loads(Path("m03-live-worker-readback-expectation.synthetic.json").read_bytes())
scope=dict(expected_task_id=s["expected_task_id"],expected_receipt=s["expected_receipt_sha256"],authorized=True)
out={}
for name, data in (("fixture",e),("neutral",None)):
    body=render_document_check(data,**scope)
    out[name]=dict(html=body.decode(),blob=hashlib.sha1(b"blob "+str(len(body)).encode()+b"\x00"+body).hexdigest())
print(json.dumps(out,ensure_ascii=False))
