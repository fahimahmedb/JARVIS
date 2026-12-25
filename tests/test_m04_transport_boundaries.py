"""Offline regression for optional M04 cache and guarded transport.

Reuse existing fixture and scoped cache/guard tests, with no controller,
native registry, model, real credential or network dependency.
"""
import base64
import os
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import test_m04_github_reader as existing
from jarvis import github_document as gd
from jarvis.core import Refusal
from jarvis.github_document import GhReadOnlyGet
from jarvis.memory import document_matches

ENDPOINT="repos/fixture/project/git/ref/heads/main"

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

    def test_cached_reads_preserve_main_search_projection(self):
        first = self.read()
        expected = document_matches(first, "BLOCK_LATE", 3)
        self.assertEqual(expected["matching_lines"], 1)
        self.f.calls.clear()
        actual = document_matches(self.read(), "BLOCK_LATE", 3)
        self.assertEqual(actual, expected)
        for hit in actual["matches"]:
            self.assertEqual(self.f.raw[hit["start_byte"]:hit["end_byte"]].decode(), hit["excerpt"])
        self.assertEqual(len(self.f.calls), 4)


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.f=existing.GhGetTests("test_concrete_command_get_only_and_explicit_env")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.marker=self.f.root/"child-pid"
    def transport(self, body, guard, timeout=4):
        self.f.executable(body)
        return GhReadOnlyGet("fixture/project",self.f.exe,self.f.home,"synthetic-only",
                             max_calls=8,wall_seconds=12,timeout=timeout,is_running=guard)
    def test_strict_false_exception_and_sticky_refusal_before_spawn(self):
        state=[False]
        get=self.transport("raise AssertionError('must not launch')\n",lambda:state[0])
        with self.assertRaisesRegex(Refusal,"^GH_CONTROLLER_REVOKED$"):get(ENDPOINT)
        state[0]=True
        with self.assertRaisesRegex(Refusal,"^GH_CONTROLLER_REVOKED$"):get(ENDPOINT)
        self.assertEqual(get._remaining,8)
        self.assertFalse(self.marker.exists())
        for fn in (lambda:1,lambda:None):
            get=self.transport("raise AssertionError('must not launch')\n",fn)
            with self.assertRaisesRegex(Refusal,"^GH_CONTROLLER_REVOKED$"):get(ENDPOINT)
        def broken():raise RuntimeError("PRIVATE_SYNTHETIC_GUARD")
        get=self.transport("raise AssertionError('must not launch')\n",broken)
        with self.assertRaisesRegex(Refusal,"^GH_CONTROLLER_REVOKED$") as err:get(ENDPOINT)
        self.assertIsNone(err.exception.__context__)
        with self.assertRaisesRegex(Refusal,"GH_CONTROLLER_CONFIG_INVALID"):
            GhReadOnlyGet("fixture/project",self.f.exe,self.f.home,"synthetic-only",
                          max_calls=1,wall_seconds=12,is_running=1)
    def test_kills_child_on_observed_stop_with_and_without_stdout_eof(self):
        for close_stdout in (False,True):
            with self.subTest(eof=close_stdout):
                self.marker.unlink(missing_ok=True)
                # Publish the marker atomically so the guard never observes an
                # empty file between creation and write, which would kill the
                # child before its pid is readable by the assertion below.
                body=("import os,pathlib,time\n"
                      + ("os.close(1)\n" if close_stdout else "")
                      + "p=pathlib.Path("+repr(str(self.marker))+")\n"
                      + "tmp=p.with_suffix('.tmp')\n"
                      + "tmp.write_text(str(os.getpid()))\n"
                      + "tmp.replace(p)\n"
                      + "time.sleep(10)\n")
                # The marker is written only after the actual child starts. It is
                # a synthetic signal, not the native authority used in production.
                running=lambda:not self.marker.exists()
                get=self.transport(body,running)
                start=time.monotonic()
                with self.assertRaisesRegex(Refusal,"^GH_CONTROLLER_REVOKED$"):get(ENDPOINT)
                elapsed=time.monotonic()-start
                pid=int(self.marker.read_text())
                self.assertLess(elapsed,2.0)
                with self.assertRaises(ProcessLookupError):os.kill(pid,0)
                self.marker.unlink()
                with self.assertRaisesRegex(Refusal,"^GH_CONTROLLER_REVOKED$"):get(ENDPOINT)
                self.assertFalse(self.marker.exists())
                print("STOP_CHILD_REAPED",close_stdout,round(elapsed,6),flush=True)
    def test_nominal_guard_and_timeout_not_extended(self):
        get=self.transport("print('{}')\n",lambda:True)
        self.assertEqual(get(ENDPOINT),{})
        get=self.transport("import time;time.sleep(10)\n",lambda:True,timeout=0.25)
        start=time.monotonic()
        with self.assertRaisesRegex(Refusal,"^GH_GET_TIMEOUT$"):get(ENDPOINT)
        self.assertLess(time.monotonic()-start,2.0)
    def test_observed_deadline_before_spawn_keeps_call_debited(self):
        # Deterministic clock only; Popen is instrumented as a trap. No child
        # should start, so this is not a timing or OS-preemption test.
        now=[100.0]
        checks=[0]
        def running():
            checks[0]+=1
            if checks[0]==2:
                now[0]=101.0
            return True
        with patch.object(gd.time,"monotonic",side_effect=lambda:now[0]):
            get=self.transport("raise AssertionError('must not launch')\n",running,timeout=1)
            with patch.object(gd.subprocess,"Popen",side_effect=AssertionError("late spawn")) as popen:
                with self.assertRaisesRegex(Refusal,"^GH_GET_TIMEOUT$"):get(ENDPOINT)
                popen.assert_not_called()
            self.assertEqual(get._remaining,7)
    def test_result_cutoff_after_parser_even_without_optional_guard(self):
        # Actual fixture child and actual strict parser, with deterministic
        # advancement at the parser boundary. The historical unguarded caller
        # must not receive a result once the individual deadline is observed.
        now=[100.0]
        parser=gd.strict_json
        def parse(raw):
            result=parser(raw)
            now[0]=101.0
            return result
        with patch.object(gd.time,"monotonic",side_effect=lambda:now[0]):
            self.f.executable("print('{}')\n")
            get=GhReadOnlyGet("fixture/project",self.f.exe,self.f.home,"synthetic-only",
                             max_calls=2,wall_seconds=12,timeout=1)
            with patch.object(gd,"strict_json",side_effect=parse) as p:
                with self.assertRaisesRegex(Refusal,"^GH_GET_TIMEOUT$"):get(ENDPOINT)
                p.assert_called_once()
            self.assertEqual(get._remaining,1)
            # Per-call timeout is not a permanent revocation; no implicit retry.
            self.assertEqual(get(ENDPOINT),{})
            self.assertEqual(get._remaining,0)

if __name__ == "__main__":
    unittest.main()
