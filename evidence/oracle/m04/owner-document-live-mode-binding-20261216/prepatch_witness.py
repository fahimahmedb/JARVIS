"""Pre-patch function-fragment counterexample: caller label was trusted."""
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
class GitMemory:
    def head(self): return Grant.commit
    def read_document(self, grant, path): return Doc()
def _validate_request(grant, *, mode, queries=(), limit=5, pages=()):
    if mode not in {"LOCAL_MAIN_ONLY", "HISTORICAL_CAPTURE_ONLY", "LIVE_GITHUB_GET_ONLY"}:
        raise Refusal("OWNER_DOCUMENT_REQUEST_INVALID")
def document_page(doc, index): return {"index": index}
def verify_document_pages(grant, path, pages): return Verified()
def document_matches(doc, query, limit): return {"query": query}
# Verbatim pre-patch control flow from owner_document.py::inspect_documents;
# imported data helpers and the local GitMemory reader are synthetic stubs.
def inspect_documents(reader, grant, *, mode, queries=(), limit=5, pages=()):
    _validate_request(grant, mode=mode, queries=queries, limit=limit, pages=pages)
    if reader.head() != grant.commit: raise Refusal("CANONICAL_HEAD_DRIFT")
    results, total = [], 0
    for path, oid in grant.sources:
        doc = reader.read_document(grant, path)
        all_pages = [document_page(doc, i) for i in range(max(1, len(doc.segments)))]
        verified = verify_document_pages(grant, path, all_pages)
        total += verified.size
        if total > 4 * 1024 * 1024: raise Refusal("OWNER_TOTAL_BYTES_LIMIT")
        results.append({"path": path, "blob": oid, "sha256": verified.sha256,
                        "bytes": verified.size, "segments": len(verified.segments),
                        "coverage": "COMPLETE_VERIFIED",
                        "search": [document_matches(verified, q, limit) for q in queries],
                        "requested_pages": [document_page(verified, i) for p, i in pages if p == path]})
    if reader.head() != grant.commit: raise Refusal("CANONICAL_HEAD_DRIFT")
    return {"status": "OWNER_DOCUMENT_INSPECTION_ONLY", "mode": mode,
            "project": grant.project, "commit": grant.commit,
            "remote_freshness": ("PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY"
                                 if mode == "LIVE_GITHUB_GET_ONLY"
                                 else "NOT_ESTABLISHED_BY_THIS_COMMAND"),
            "model_used": False, "mission_qualified": False,
            "search_semantics": "CASE_SENSITIVE_LITERAL_WITHIN_LINE",
            "total_bytes": total, "sources": results}
report = inspect_documents(GitMemory(), Grant(), mode="LIVE_GITHUB_GET_ONLY")
assert report["remote_freshness"] == "PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY"
assert report["mission_qualified"] is False
print("COUNTEREXAMPLE_PREPATCH: local GitMemory + LIVE mode returned PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY; mission_qualified=False.")
