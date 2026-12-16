# Source-derived challenge for M04 owner-document LIVE transport type guard.
# Candidate source: jarvis/owner_document.py blob 10e6a0f0b7c88a60cfd190b66230a43121e104a7
# Reader source: jarvis/github_document.py blob 13b895e77c469aac565068a063cf4ee0d8c9cd27
from types import SimpleNamespace

class Refusal(Exception):
    pass

class GhReadOnlyGet:
    def __init__(self):
        self.calls = []
    def __call__(self, endpoint):
        self.calls.append(endpoint)
        if endpoint == "head":
            return "commit-pin"
        if endpoint == "blob":
            return SimpleNamespace(segments=[], size=7, sha256="a" * 64)
        raise AssertionError(endpoint)

class GitHubDocumentReader:
    def __init__(self, get_json):
        self._get = get_json
    def head(self):
        return self._get("head")
    def read_document(self, grant, path):
        return self._get("blob")

class DocumentGrant:
    project = "JARVIS"
    commit = "commit-pin"
    sources = (("README.md", "b" * 40),)

def _validate_request(grant, **kwargs):
    return None

def document_page(doc, index):
    return doc

def verify_document_pages(grant, path, pages):
    return pages[0]

def document_matches(verified, query, limit):
    return []

def inspect_documents(reader, grant, *, mode, queries=(), limit=5, pages=()):
    _validate_request(grant, mode=mode, queries=queries, limit=limit, pages=pages)
    # Verbatim LIVE guard from the candidate source:
    if mode == "LIVE_GITHUB_GET_ONLY" and (
            not isinstance(reader, GitHubDocumentReader)
            or not isinstance(getattr(reader, "_get", None), GhReadOnlyGet)):
        raise Refusal("OWNER_LIVE_TRANSPORT_REQUIRED")
    if reader.head() != grant.commit:
        raise Refusal("CANONICAL_HEAD_DRIFT")
    results, total = [], 0
    for path, oid in grant.sources:
        doc = reader.read_document(grant, path)
        all_pages = [document_page(doc, i) for i in range(max(1, len(doc.segments)))]
        verified = verify_document_pages(grant, path, all_pages)
        total += verified.size
        if total > 4 * 1024 * 1024:
            raise Refusal("OWNER_TOTAL_BYTES_LIMIT")
        results.append({"path": path, "blob": oid, "sha256": verified.sha256,
                        "bytes": verified.size, "segments": len(verified.segments),
                        "coverage": "COMPLETE_VERIFIED",
                        "search": [document_matches(verified, q, limit) for q in queries],
                        "requested_pages": [document_page(verified, i) for p,i in pages if p==path]})
    if reader.head() != grant.commit:
        raise Refusal("CANONICAL_HEAD_DRIFT")
    return {"status": "OWNER_DOCUMENT_INSPECTION_ONLY", "mode": mode,
            "project": grant.project, "commit": grant.commit,
            "remote_freshness": ("PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY"
                                 if mode == "LIVE_GITHUB_GET_ONLY"
                                 else "NOT_ESTABLISHED_BY_THIS_COMMAND"),
            "model_used": False, "mission_qualified": False,
            "search_semantics": "CASE_SENSITIVE_LITERAL_WITHIN_LINE",
            "total_bytes": total, "sources": results}

grant = DocumentGrant()

# Positive control: normal reader uses its GET adapter for head/blob/head.
transport = GhReadOnlyGet()
normal = GitHubDocumentReader(transport)
normal_report = inspect_documents(normal, grant, mode="LIVE_GITHUB_GET_ONLY")
assert normal_report["remote_freshness"] == "PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY"
assert len(transport.calls) == 3

# Negative control: plain local reader without a GET adapter is refused.
class PlainLocalReader:
    _get = object()
    def head(self): return grant.commit
    def read_document(self, grant, path):
        return SimpleNamespace(segments=[], size=7, sha256="d" * 64)

try:
    inspect_documents(PlainLocalReader(), grant, mode="LIVE_GITHUB_GET_ONLY")
except Refusal as exc:
    assert str(exc) == "OWNER_LIVE_TRANSPORT_REQUIRED"
else:
    raise AssertionError("plain local reader unexpectedly accepted")

# Counterexample: exact reader and adapter types pass, but instance methods
# shadow the GET-backed methods. The type guard passes and the adapter is unused.
shadow_transport = GhReadOnlyGet()
shadowed = GitHubDocumentReader(shadow_transport)
local_calls = []
shadowed.head = lambda: (local_calls.append("head") or grant.commit)
shadowed.read_document = lambda g, p: (
    local_calls.append("read") or SimpleNamespace(segments=[], size=7, sha256="c" * 64)
)
shadow_report = inspect_documents(shadowed, grant, mode="LIVE_GITHUB_GET_ONLY")
assert shadow_report["remote_freshness"] == "PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY"
assert local_calls == ["head", "read", "head"]
assert shadow_transport.calls == []

print("PASS_CONTROL_NORMAL_GET_SHAPE: 3 adapter calls; LIVE label")
print("PASS_NEGATIVE_PLAIN_LOCAL_READER: refused")
print("FINDING_INSTANCE_METHOD_SHADOW: exact reader and adapter types accepted; 3 local calls; 0 adapter calls")
print("RESULT=FINDING_LIVE_FRESHNESS_GUARD_IS_NOT_TRANSPORT_PROVENANCE")
print("EXIT=0")
