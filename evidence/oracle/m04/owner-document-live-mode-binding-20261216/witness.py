"""Function-fragment witness for the M04 live-mode/transport binding."""
class Refusal(Exception):
    pass

class Grant:
    project = "JARVIS"
    commit = "a" * 40
    sources = (("docs/etat.md", "b" * 40),)

class Doc:
    segments = ("synthetic",)

class Verified:
    size = 9
    sha256 = "c" * 64
    segments = ("synthetic",)

class GhReadOnlyGet:
    """Type stand-in only; no executable, credential or network is used."""

class GitHubDocumentReader:
    def __init__(self, get_json):
        self._get = get_json
    def head(self):
        return Grant.commit
    def read_document(self, grant, path):
        return Doc()

class GitMemory:
    def head(self):
        return Grant.commit
    def read_document(self, grant, path):
        return Doc()

def _validate_request(grant, *, mode, queries=(), limit=5, pages=()):
    if mode not in {"LOCAL_MAIN_ONLY", "HISTORICAL_CAPTURE_ONLY", "LIVE_GITHUB_GET_ONLY"}:
        raise Refusal("OWNER_DOCUMENT_REQUEST_INVALID")

def document_page(doc, index):
    return {"index": index}

def verify_document_pages(grant, path, pages):
    return Verified()

def document_matches(doc, query, limit):
    return {"query": query}

# Verbatim control flow from owner_document.py::inspect_documents, including
# the candidate guard; only imported data helpers and reader types are stubbed.
def inspect_documents(reader, grant, *, mode, queries=(), limit=5, pages=()):
    _validate_request(grant, mode=mode, queries=queries, limit=limit, pages=pages)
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
                        "requested_pages": [document_page(verified, i) for p, i in pages if p == path]})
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

def expect_live_refusal(reader):
    try:
        inspect_documents(reader, Grant(), mode="LIVE_GITHUB_GET_ONLY")
    except Refusal as exc:
        assert str(exc) == "OWNER_LIVE_TRANSPORT_REQUIRED", str(exc)
        return
    raise AssertionError("non-live reader was allowed to claim LIVE mode")

local = GitMemory()
capture = GitHubDocumentReader(lambda endpoint: {})
live_type_only = GitHubDocumentReader(GhReadOnlyGet())
expect_live_refusal(local)
expect_live_refusal(capture)
assert inspect_documents(local, Grant(), mode="LOCAL_MAIN_ONLY")["remote_freshness"] == "NOT_ESTABLISHED_BY_THIS_COMMAND"
assert inspect_documents(capture, Grant(), mode="HISTORICAL_CAPTURE_ONLY")["remote_freshness"] == "NOT_ESTABLISHED_BY_THIS_COMMAND"
assert inspect_documents(live_type_only, Grant(), mode="LIVE_GITHUB_GET_ONLY")["remote_freshness"] == "PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY"
print("PASS_SCOPE_FUNCTION_FRAGMENT_ONLY: 5/5 assertions; local/capture LIVE claims refused; declared modes remain correctly scoped.")
