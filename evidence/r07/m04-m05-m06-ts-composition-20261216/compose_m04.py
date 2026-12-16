from pathlib import Path
import sys, json, hashlib, base64
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from jarvis.memory import DocumentGrant, pinned_document_from_bytes, document_page, verify_document_pages
from jarvis.hermes_document import document_result

project = "r07synthetic"
commit = "a" * 40
path = "docs/fixture.md"
text = (
    "R07 M05 M06 synthetic composition fixture\n"
    "R07_COMPOSE_ALPHA is a unique synthetic evidence phrase for transfer.\n"
    + "A" * 16360 + "\n"
    + "R07_COMPOSE_BETA is another unique synthetic evidence phrase for the parser.\n"
    + "B" * 16360 + "\n"
    + "R07_COMPOSE_GAMMA is a final synthetic marker for the third page.\n"
)
data = text.encode("utf-8")
blob = hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()
grant = DocumentGrant(project, commit, ((path, blob),))
doc = pinned_document_from_bytes(grant, path, blob, data)

running_calls = 0
def is_running():
    global running_calls
    running_calls += 1
    return True

def reader(requested_grant, requested_path):
    assert requested_grant is grant
    assert requested_path == path
    return doc

queries = ["R07_COMPOSE_ALPHA", "R07_COMPOSE_BETA", "R07_COMPOSE_GAMMA"]
projection = document_result(
    grant,
    {"path": path, "commit": commit, "find_many": queries},
    reader,
    is_running,
)
pages = [document_page(doc, i) for i in range(max(1, len(doc.segments)))]
verified = verify_document_pages(grant, path, pages)

assert len(doc.segments) == 3, len(doc.segments)
assert len(verified.segments) == 3
assert projection["path"] == path
assert projection["source_blob"] == blob
assert projection["source_sha256"] == hashlib.sha256(data).hexdigest()
assert projection["source_bytes"] == len(data)
assert projection["segment_count"] == 3
assert projection["controller_coverage"] == "COMPLETE_VERIFIED"
assert projection["model_coverage"] == "EXCERPTS_ONLY"
assert [s["query"] for s in projection["searches"]] == queries
assert all(s["shown"] == 1 and s["omitted"] == 0 for s in projection["searches"])
assert running_calls >= 5

fixture = {
    "project": project,
    "commit": commit,
    "path": path,
    "blob": blob,
    "source_sha256": hashlib.sha256(data).hexdigest(),
    "source_bytes": len(data),
    "source_text_b64": base64.b64encode(data).decode("ascii"),
    "projection": projection,
    "pages": pages,
    "queries": queries,
    "running_guard_calls": running_calls,
}
Path(ROOT / "fixture.json").write_text(json.dumps(fixture, ensure_ascii=False), encoding="utf-8")
print(f"PASS_M04_FULL_MODULE_DOCUMENT_RESULT segments={len(doc.segments)} queries={len(queries)} pages={len(pages)}")
print(f"PASS_M04_PAGE_COVERAGE sha1={blob} sha256={fixture['source_sha256']} bytes={len(data)}")