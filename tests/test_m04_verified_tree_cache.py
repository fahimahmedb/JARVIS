"""DEV only: exact reader/controller, real local Git, synthetic API/gh children."""
import base64
import copy
import json
import os
import sys
import shlex
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import test_m04_github_reader as existing
from jarvis import github_document as gd
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, document_page, pinned_document_from_bytes
from jarvis.hermes_document import document_result
from jarvis.m04_controller import guarded_document_controller


class EnabledReaderRegression(existing.GitHubReaderTests):
    """Existing seven reader regressions with cache explicitly enabled."""
    def setUp(self):
        super().setUp()
        self.reader = gd.GitHubDocumentReader("fixture/project", "synthetic-p", self.get,
                                              cache_verified_trees=True)

    def read_with(self, hook):
        return gd.GitHubDocumentReader("fixture/project", "synthetic-p", hook,
                                       cache_verified_trees=True).read_document(self.grant, self.path)


class CacheTests(unittest.TestCase):
    def setUp(self):
        f = existing.GitHubReaderTests("test_exact_membership_and_pagination")
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f = f
        self.reader = self.new_reader(f.get)

    def new_reader(self, get):
        return gd.GitHubDocumentReader("fixture/project", "synthetic-p", get,
                                       cache_verified_trees=True)

    def read(self, reader=None):
        return (reader or self.reader).read_document(self.f.grant, self.f.path)

    def test_warm_read_still_fetches_head_commit_blob_head(self):
        first = self.read()
        self.assertEqual(len(self.f.calls), 7)
        self.f.calls.clear()
        self.assertEqual(self.read(), first)
        self.assertEqual([s[len(self.f.prefix):] for s in self.f.calls],
                         ["ref/heads/main", "commits/"+self.f.commit,
                          "blobs/"+self.f.blob, "ref/heads/main"])

    def test_warm_cache_wrong_grant_rejected_before_get(self):
        self.read()
        self.f.calls.clear()
        with self.assertRaisesRegex(Refusal, "GITHUB_DOCUMENT_SCOPE"):
            self.reader.read_document(self.f.grant, "other.md")
        self.assertEqual(self.f.calls, [])

    def test_warm_cache_head_drift_before_and_after(self):
        f = self.f
        phase = ["nominal"]
        def get(endpoint):
            value = f.get(endpoint)
            if phase[0] == "before" and "/ref/" in endpoint:
                value["object"]["sha"] = "0" * 40
            if phase[0] == "after" and "/blobs/" in endpoint:
                (f.repo / "other.md").write_bytes(b"new commit")
                f.git("add", "-A"); f.git("commit", "-qm", "drift")
            return value
        reader = self.new_reader(get)
        self.read(reader)
        phase[0] = "before"; f.calls.clear()
        with self.assertRaisesRegex(Refusal, "CANONICAL_HEAD_DRIFT"):
            self.read(reader)
        self.assertEqual(len(f.calls), 1)
        phase[0] = "after"; f.calls.clear()
        with self.assertRaisesRegex(Refusal, "CANONICAL_HEAD_DRIFT"):
            self.read(reader)
        self.assertEqual(len(f.calls), 4)

    def test_warm_cache_blob_still_hash_checked(self):
        bad = [False]
        def get(endpoint):
            v = self.f.get(endpoint)
            if bad[0] and "/blobs/" in endpoint:
                v["content"] = base64.b64encode(b"z" * len(self.f.raw)).decode()
            return v
        r = self.new_reader(get)
        self.read(r); bad[0] = True
        with self.assertRaisesRegex(Refusal, "GIT_OBJECT_IDENTITY_MISMATCH"):
            self.read(r)

    def test_failed_tree_verification_is_never_cached(self):
        bad = [True]
        def get(endpoint):
            v = self.f.get(endpoint)
            if bad[0] and "/trees/" in endpoint:
                v["tree"][0]["path"] = "forged"
            return v
        r = self.new_reader(get)
        with self.assertRaises(Refusal):
            self.read(r)
        self.assertEqual(len(r._tree_cache), 0)
        bad[0] = False
        self.assertEqual(self.read(r).blob, self.f.blob)
        self.assertEqual(len(r._tree_cache), 3)

    def test_tree_cache_is_immutable_and_detached_from_transport(self):
        returned = []
        def get(endpoint):
            v = self.f.get(endpoint)
            if "/trees/" in endpoint:
                returned.append(v)
            return v
        r = self.new_reader(get)
        original = self.read(r)
        root = self.f.git("rev-parse", "HEAD^{tree}").decode().strip()
        tree = r._tree(root)
        with self.assertRaises(TypeError):
            tree["docs"]["sha"] = "0" * 40
        with self.assertRaises(TypeError):
            tree["invented"] = {}
        for response in returned:
            for e in response["tree"]:
                e["sha"] = "0" * 40
        self.assertEqual(self.read(r), original)

    def test_bounded_fifo_and_oversize_tree_not_retained(self):
        r = self.reader
        with patch.object(gd, "MAX_CACHED_TREES", 2):
            self.read()
            self.assertEqual(len(r._tree_cache), 2)
            root = self.f.git("rev-parse", "HEAD^{tree}").decode().strip()
            self.assertNotIn(root, r._tree_cache)
            self.f.calls.clear(); self.read()
            self.assertTrue(any("/trees/" in x for x in self.f.calls))
        r = self.new_reader(self.f.get)
        with patch.object(gd, "MAX_CACHED_TREE_BYTES", 1):
            self.read(r)
            self.assertEqual(len(r._tree_cache), 0)
            self.assertEqual(r._cached_bytes, 0)
        r = self.new_reader(self.f.get)
        with patch.object(gd, "MAX_CACHED_TREE_ENTRIES", 1):
            self.read(r)
            self.assertLessEqual(r._cached_entries, 1)

    def test_concurrent_reads_preserve_content_and_bounds(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            docs = list(pool.map(lambda _: self.read(), range(8)))
        self.assertTrue(all(d == docs[0] for d in docs))
        self.assertEqual(len(self.reader._tree_cache), 3)
        self.assertEqual(self.reader._cached_entries,
                         sum(v[1] for v in self.reader._tree_cache.values()))
        self.assertEqual(self.reader._cached_bytes,
                         sum(v[2] for v in self.reader._tree_cache.values()))

    def test_invalid_cache_configuration_refused(self):
        with self.assertRaisesRegex(Refusal, "GITHUB_READER_SCOPE"):
            gd.GitHubDocumentReader("fixture/project", "synthetic-p", self.f.get,
                                    cache_verified_trees=1)


class MissionBudgetTests(unittest.TestCase):
    """Use only the seven path/depth/byte shapes, not the actual T03 documents."""
    SHAPES = (("MANDAT.md", 9167), ("ROADMAP.md", 9702), ("ETAT.md", 183581),
              ("docs/oracle/reuse/CAPABILITES.md", 13688),
              ("docs/lot-06/03_SFD.md", 1219),
              ("evidence/lot-06/DELIVERY.md", 559),
              ("evidence/lot-06/tests-focused.log", 565))

    def setUp(self):
        f = existing.GitHubReaderTests("test_exact_membership_and_pagination")
        f.setUp(); self.addCleanup(f.doCleanups); self.f = f
        self.raw = {}
        for i, (path, size) in enumerate(self.SHAPES):
            prefix = f"SYNTHETIC_MARKER_{i}\n".encode()
            data = prefix + b"x" * (size - len(prefix))
            dest = f.repo / path; dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data); self.raw[path] = data
        f.git("add", "-A"); f.git("commit", "-qm", "synthetic mission shapes")
        commit = f.git("rev-parse", "HEAD").decode().strip()
        sources = tuple((path, f.git("rev-parse", "HEAD:"+path).decode().strip())
                        for path, _ in self.SHAPES)
        self.grant = DocumentGrant("synthetic-p", commit, sources)
        self.requests = []
        self.expected = []
        for i, (path, blob) in enumerate(sources):
            doc = pinned_document_from_bytes(self.grant, path, blob, self.raw[path])
            args = [{"path":path, "commit":commit, "index":j}
                    for j in range(len(doc.segments))]
            args.append({"path":path, "commit":commit, "find":f"SYNTHETIC_MARKER_{i}"})
            self.requests.extend(args)
            self.expected.extend(document_result(self.grant, a, lambda *_:doc, lambda:True)
                                 for a in args)
        self.assertEqual(len(self.requests), 25)
        # Obtain API fixture objects by walking the real synthetic Git tree.
        f.calls.clear()
        source_reader = gd.GitHubDocumentReader("fixture/project", "synthetic-p", f.get)
        for path, _ in sources:
            source_reader.read_document(self.grant, path)
        objects = {ep:f.get(ep) for ep in list(dict.fromkeys(f.calls))}
        self.objects = objects
        self.marker = f.root / "calls.jsonl"
        self.exe = f.root / "gh-synthetic"
        self.home = f.root / "private-home"; self.home.mkdir(mode=0o700)
        (self.home / "gh").mkdir(mode=0o700)
        # Real subprocesses, static synthetic JSON. No Python interpreter startup
        # per request, so the complete budget contrast remains bounded locally.
        responses = f.root / "responses"; responses.mkdir()
        lines = ["#!/bin/sh", "set -eu",
                 '[ "$1 $2 $3 $4 $5" = "api --hostname github.com --method GET" ]',
                 '[ "$GH_TOKEN" = "synthetic-only" ]',
                 'endpoint=${10}',
                 'printf "%s\\n" "$endpoint" >> '+shlex.quote(str(self.marker)),
                 'case "$endpoint" in']
        for i, (endpoint, obj) in enumerate(objects.items()):
            target = responses / str(i)
            target.write_text(json.dumps(obj))
            lines.append(shlex.quote(endpoint)+') exec /bin/cat '+shlex.quote(str(target))+';;')
        lines.extend(['*) exit 7;;', 'esac'])
        self.exe.write_text("\n".join(lines)+"\n")
        self.exe.chmod(0o700)
        self.options = dict(repo="fixture/project", grant=self.grant, gh=self.exe,
                            home=self.home, token="synthetic-only", max_calls=128,
                            wall_seconds=120, timeout=4)
        self.addCleanup(lambda:self.assertEqual(f.git("status", "--porcelain"), b""))

    def child_calls(self):
        return self.marker.read_text().splitlines() if self.marker.exists() else []

    def test_identical_25_requests_budget_red_then_green(self):
        calls = []
        def get(endpoint):
            calls.append(endpoint)
            return copy.deepcopy(self.objects[endpoint])
        baseline = gd.GitHubDocumentReader("fixture/project", "synthetic-p", get)
        self.assertEqual([document_result(self.grant, a, baseline.read_document, lambda:True)
                          for a in self.requests], self.expected)
        self.assertEqual(len(calls), 143)
        get = gd.GhReadOnlyGet("fixture/project", self.exe, self.home, "synthetic-only",
                               max_calls=128, wall_seconds=120, timeout=4, is_running=lambda:True)
        baseline = gd.GitHubDocumentReader("fixture/project", "synthetic-p", get)
        completed = 0
        with self.assertRaisesRegex(Refusal, "GH_CALL_BUDGET_EXHAUSTED"):
            for a in self.requests:
                self.assertEqual(document_result(self.grant, a, baseline.read_document, lambda:True),
                                 self.expected[completed])
                completed += 1
        self.assertEqual(len(self.child_calls()), 128)
        print(f"RED_BASELINE actual_children=128 completed={completed}/25 required=143", flush=True)
        self.marker.unlink()
        state = [True]
        with guarded_document_controller(**self.options, is_running=lambda:state[0]) as (read, running):
            out = [read(self.grant, a) for a in self.requests]
            self.assertEqual(out, self.expected)
            observed = self.child_calls()
            self.assertEqual(len(observed), 107)
            self.assertEqual(sum("/ref/" in x for x in observed), 50)
            self.assertEqual(sum("/commits/" in x for x in observed), 25)
            self.assertEqual(sum("/blobs/" in x for x in observed), 25)
            self.assertEqual(sum("/trees/" in x for x in observed), 7)
            state[0] = False
            with self.assertRaisesRegex(Refusal, "DOCUMENT_REVOKED"):
                read(self.grant, self.requests[0])
            state[0] = True
            self.assertFalse(running())
            with self.assertRaisesRegex(Refusal, "DOCUMENT_REVOKED"):
                read(self.grant, self.requests[0])
            self.assertEqual(self.child_calls(), observed)
        with self.assertRaisesRegex(Refusal, "DOCUMENT_REVOKED"):
            read(self.grant, self.requests[0])
        self.assertEqual(self.child_calls(), observed)
        print("GREEN_CACHED actual_children=107 completed=25/25 equal_results=25/25 "
              "head=50 commit=25 blob=25 tree=7 warm_stop=PASS", flush=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
