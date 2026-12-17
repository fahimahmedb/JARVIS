"""M04/M06 compatibility on a synthetic seven-file archived Git Data capture."""
import base64
import json
from pathlib import Path
import tempfile
import unittest

from dev.m04.owner_scenario import _run_git
from dev.m04.run_dossier import request, evaluate
from jarvis.core import Refusal, canonical, digest
from jarvis.m04_dossier import inspect_dossier
from jarvis.m06_literal_review import review


def archived_fixture(root):
    # All documents, archive files and object identities originate in this
    # temporary synthetic repository; no external data, endpoint or credentials.
    repo, docs, body, _ = request(root)
    cap = root / "synthetic-capture"
    cap.mkdir()
    def write(name, obj):
        (cap / name).write_text(canonical(obj), encoding="utf-8")
    trees = {}
    def pack_tree(oid):
        entries = []
        for record in _run_git(repo, "ls-tree", oid).splitlines():
            header, name = record.split("\t")
            mode, kind, child = header.split()
            entry = dict(path=name, mode=mode, type=kind, sha=child)
            if kind == "tree":
                pack_tree(child)
            else:
                entry["size"] = int(_run_git(repo,"cat-file","-s",child))
            entries.append(entry)
        trees[oid] = dict(sha=oid, truncated=False, tree=entries)
    tree = _run_git(repo, "rev-parse", "HEAD^{tree}")
    pack_tree(tree)
    commit = body["commit"]
    ref = dict(ref="refs/heads/main", object=dict(type="commit", sha=commit))
    write("github-real-meta.json",dict(repository=body["repository"], initial=ref, final=ref,
                                       commit=dict(sha=commit,tree=dict(sha=tree)), trees=trees))
    for src in body["sources"]:
        oid = src["blob_oid"]
        raw = docs[src["path"]]
        write(f"github-real-blob-{oid}.json", dict(sha=oid, size=len(raw), encoding="base64",
              content=base64.b64encode(raw).decode("ascii")))
    body["mode"] = "HISTORICAL_CAPTURE_ONLY"
    raw = (canonical(body) + "\n").encode()
    return cap, docs, body, raw


class ArchivedDossierReviewTests(unittest.TestCase):
    def test_pinned_capture_rechecked_from_blobs_not_receipt_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            cap, docs, body, raw = archived_fixture(Path(tmp))
            mode, pin = body["mode"], digest(raw)
            receipt = inspect_dossier(raw, expected_plan_sha256=pin, mode=mode,root=cap)
            # M04's own seven-piece acceptance assertions, then M06's separate implementation.
            evaluate(body, docs, receipt)
            wire = canonical(receipt).encode()
            result = review(raw,pin,wire,root=cap,mode=mode)
            self.assertEqual((result["bytes"],result["paths"],result["distinct_contents"]),
                             (696062,7,7))
            self.assertEqual((result["plan_sha256"],result["source_receipt_sha256"]),
                             (pin,receipt["result_sha256"]))
            self.assertFalse(result["mission_qualified"])
            # Missing/changed historical blob must prevent replay of a previously good receipt.
            ref = body["sources"][-1]
            f = cap / ("github-real-blob-"+ref["blob_oid"]+".json")
            obj = json.loads(f.read_text(encoding="utf-8"))
            obj["content"] = base64.b64encode(b"!" * obj["size"]).decode("ascii")
            f.write_text(canonical(obj), encoding="utf-8")
            with self.assertRaises(Refusal):
                review(raw,pin,wire,root=cap,mode=mode)
            f.unlink()
            with self.assertRaises(OSError):
                review(raw,pin,wire,root=cap,mode=mode)
