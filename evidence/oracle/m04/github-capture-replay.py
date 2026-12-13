import os,sys,json,hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
def audit(event,args):
 if event in ("socket.connect","socket.bind","socket.sendto","urllib.Request","subprocess.Popen"):
  raise RuntimeError("DEV_EXTERNAL_EFFECT_DENIED")
sys.addaudithook(audit)
from jarvis.github_document import GitHubDocumentReader
from jarvis.memory import DocumentGrant,document_page,verify_document_pages
meta=json.loads((root/"github-real-meta.json").read_bytes())
prefix="repos/"+meta["repository"]+"/git/"
before=meta["initial"]["object"]["sha"];after=meta["final"]["object"]["sha"]
assert before==after==meta["commit"]["sha"]
print("CAPTURE_HEAD_BEFORE",before,flush=True)
print("CAPTURE_HEAD_AFTER",after,flush=True)
print("CAPTURE_ROOT_TREE",meta["commit"]["tree"]["sha"],flush=True)
print("CAPTURE_BLOB_ENVELOPE",meta["blob_envelope"],flush=True)
calls=[]
def get(endpoint):
 assert endpoint.startswith(prefix)
 calls.append(endpoint)
 suffix=endpoint[len(prefix):]
 if suffix=="ref/heads/main":
  return meta["initial"] if len(calls)==1 else meta["final"]
 kind,oid=suffix.split("/")
 if kind=="commits":
  assert oid==before
  return meta["commit"]
 if kind=="trees":
  return meta["trees"][oid]
 if kind=="blobs":
  return json.loads((root/("github-real-blob-"+oid+".json")).read_bytes())
 raise RuntimeError("UNEXPECTED_CAPTURE_ENDPOINT")
grant=DocumentGrant("JARVIS",before,tuple((x["path"],x["sha"]) for x in meta["grants"]))
reader=GitHubDocumentReader(meta["repository"],"JARVIS",get)
for source in meta["grants"]:
 calls.clear()
 doc=reader.read_document(grant,source["path"])
 assert (doc.blob,doc.size)==(source["sha"],source["size"])
 pages=[document_page(doc,i) for i in range(max(1,len(doc.segments)))]
 assert verify_document_pages(grant,source["path"],pages)==doc
 print("CAPTURE_DOCUMENT_OK",doc.path,doc.blob,doc.size,doc.sha256,"segments",len(doc.segments),"object_gets",len(calls),flush=True)
 print("CAPTURE_TREES_CHECKED",",".join(s.rsplit("/",1)[1] for s in calls if "/trees/" in s),flush=True)
print("PASS_SCOPE_M04_REAL_GITHUB_OBJECT_CAPTURE_REPLAY_CONTROLLER_ONLY",flush=True)

