"""Manual OWNER pilot: offline pinned document inventory and literal search.
No model, network, service, credential or persistent state.
Use only owner-selected trusted repositories or prepared captures.
"""
import argparse
import json
import os
import stat
import sys
from pathlib import Path
from .core import Refusal
from .memory import (DocumentGrant, GitMemory, document_page, verify_document_pages,
                     document_matches, valid_document_query, MAX_DOCUMENT_SEGMENTS)
from .github_document import GitHubDocumentReader, MAX_RESPONSE_BYTES
from .model import strict_json

REPOSITORY = "fahimahmedb/JARVIS"

def _capture_json(root, name):
    fd = os.open(root / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_RESPONSE_BYTES:
            raise Refusal("OWNER_CAPTURE_FILE_INVALID")
        data = f.read(MAX_RESPONSE_BYTES + 1)
    if len(data) > MAX_RESPONSE_BYTES:
        raise Refusal("OWNER_CAPTURE_FILE_INVALID")
    value = strict_json(data)
    if type(value) is not dict:
        raise Refusal("OWNER_CAPTURE_JSON_INVALID")
    return value

def capture_reader(root, grant):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise Refusal("OWNER_CAPTURE_ROOT_INVALID")
    root = root.resolve()
    meta = _capture_json(root, "github-real-meta.json")
    if meta.get("repository") != REPOSITORY:
        raise Refusal("OWNER_CAPTURE_REPOSITORY_MISMATCH")
    initial, final = meta.get("initial"), meta.get("final")
    commit, trees = meta.get("commit"), meta.get("trees")
    if any(type(x) is not dict for x in (initial, final, commit, trees)):
        raise Refusal("OWNER_CAPTURE_METADATA_INVALID")
    for ref in (initial, final):
        obj = ref.get("object")
        if (ref.get("ref") != "refs/heads/main" or type(obj) is not dict
                or obj.get("type") != "commit" or obj.get("sha") != grant.commit):
            raise Refusal("OWNER_CAPTURE_HEAD_MISMATCH")
    if commit.get("sha") != grant.commit:
        raise Refusal("OWNER_CAPTURE_HEAD_MISMATCH")
    prefix = "repos/" + REPOSITORY + "/git/"
    allowed = frozenset(oid for _, oid in grant.sources)

    def get(endpoint):
        if not endpoint.startswith(prefix):
            raise Refusal("OWNER_CAPTURE_ENDPOINT_REFUSED")
        suffix = endpoint[len(prefix):]
        if suffix == "ref/heads/main":
            return initial  # historical observations, never a live GET
        kind, _, oid = suffix.partition("/")
        if kind == "commits" and oid == grant.commit:
            return commit
        if kind == "trees" and oid in trees:
            return trees[oid]
        if kind == "blobs" and oid in allowed:
            return _capture_json(root, "github-real-blob-" + oid + ".json")
        raise Refusal("OWNER_CAPTURE_ENDPOINT_REFUSED")
    return GitHubDocumentReader(REPOSITORY, grant.project, get)

def inspect_documents(reader, grant, *, mode, queries=(), limit=5, pages=()):
    if (type(grant) is not DocumentGrant or len(grant.sources) > 8
            or mode not in {"LOCAL_MAIN_ONLY", "HISTORICAL_CAPTURE_ONLY"}
            or type(queries) is not tuple or len(queries) > 4
            or any(not valid_document_query(q) for q in queries)
            or len(set(queries)) != len(queries)
            or type(limit) is not int or not 1 <= limit <= 20
            or type(pages) is not tuple or len(pages)>2
            or any(type(p) is not tuple or len(p)!=2 or not isinstance(p[0],str)
                   or p[0] not in dict(grant.sources) or type(p[1]) is not int
                   or not 0<=p[1]<MAX_DOCUMENT_SEGMENTS for p in pages)
            or len(set(pages))!=len(pages)):
        raise Refusal("OWNER_DOCUMENT_REQUEST_INVALID")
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
            "remote_freshness": "NOT_ESTABLISHED_BY_THIS_COMMAND",
            "model_used": False, "mission_qualified": False,
            "search_semantics": "CASE_SENSITIVE_LITERAL_WITHIN_LINE",
            "total_bytes": total, "sources": results}

def main(argv=None):
    p = argparse.ArgumentParser(description="JARVIS M04 manual OWNER document pilot (offline)")
    scope = p.add_mutually_exclusive_group(required=True)
    scope.add_argument("--capture", help="trusted prepared GitHub capture directory")
    scope.add_argument("--repo-root", help="trusted local Git checkout, main ref only")
    p.add_argument("--commit", required=True, help="independently selected 40-hex commit")
    p.add_argument("--source", action="append", required=True, metavar="PATH=BLOB")
    p.add_argument("--find", action="append", default=[], metavar="LITERAL")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--page", action="append", default=[], metavar="PATH=INDEX",
                   help="return up to two exact pages (zero-based)")
    args = p.parse_args(argv)
    try:
        grant = DocumentGrant("JARVIS", args.commit,
                              tuple(tuple(x.rsplit("=", 1)) for x in args.source))
        if args.capture:
            reader = capture_reader(args.capture, grant)
            mode = "HISTORICAL_CAPTURE_ONLY"
        else:
            repo = Path(args.repo_root)
            if repo.is_symlink() or not repo.is_dir():
                raise Refusal("OWNER_LOCAL_ROOT_INVALID")
            repo = repo.resolve()
            reader = GitMemory(repo.parent, repo.name, grant.project)
            mode = "LOCAL_MAIN_ONLY"
        pages=tuple((p,int(i)) for p,i in (x.rsplit("=",1) for x in args.page))
        result = inspect_documents(reader, grant, mode=mode,
                                   queries=tuple(args.find), limit=args.limit, pages=pages)
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0
    except (Refusal, OSError, ValueError, TypeError, RecursionError):
        print('{"status":"BLOCK","reason":"OWNER_DOCUMENT_INSPECTION_REFUSED"}',
              file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
