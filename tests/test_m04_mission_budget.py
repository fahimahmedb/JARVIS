"""Synthetic mission-shape regression on the current controller composition.

Reuses the seven historical byte/depth shapes, never actual mission content.
Expected pages/search rows are constructed independently from ASCII fixture
bytes and actual Git pins, not by calling document_result as an oracle.
"""
import hashlib
import json
import shlex
import unittest
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant
from jarvis.github_document import GitHubDocumentReader
from jarvis.hermes_document import bind_document_tool, TOOL_NAME
from jarvis.m04_controller import guarded_document_controller
import test_m04_github_reader as reader_fixture
from test_m04_projection_controller import NativeDouble, REFUSED


class MissionBudgetRegression(unittest.TestCase):
    SHAPES = (("MANDAT.md", 9167), ("ROADMAP.md", 9702), ("ETAT.md", 183581),
              ("docs/oracle/reuse/CAPABILITES.md", 13688),
              ("docs/lot-06/03_SFD.md", 1219),
              ("evidence/lot-06/DELIVERY.md", 559),
              ("evidence/lot-06/tests-focused.log", 565))

    def setUp(self):
        f = reader_fixture.GitHubReaderTests("test_exact_membership_and_pagination")
        f.setUp(); self.addCleanup(f.doCleanups); self.f = f
        raw = {}
        for i, (path, size) in enumerate(self.SHAPES):
            prefix = f"SYNTHETIC_MARKER_{i}\n".encode()
            data = prefix + b"x" * (size - len(prefix))
            dest = f.repo / path; dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data); raw[path] = data
        f.git("add", "-A"); f.git("commit", "-qm", "synthetic mission shapes")
        commit = f.git("rev-parse", "HEAD").decode().strip()
        sources = tuple((path, f.git("rev-parse", "HEAD:"+path).decode().strip())
                        for path, _ in self.SHAPES)
        self.grant = DocumentGrant("synthetic-p", commit, sources)
        self.requests = []
        self.expected = []
        # Independent fixture oracle: ASCII only, known literal on line 1,
        # explicit 16384-byte slicing, Git SHA1 verified by actual Git object.
        for i,(path,blob) in enumerate(sources):
            data=raw[path]
            self.assertEqual(hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest(),blob)
            chunks=[data[start:start+16384] for start in range(0,len(data),16384)]
            identity={"commit":commit,"path":path,"source_blob":blob,
                      "source_sha256":hashlib.sha256(data).hexdigest(),
                      "source_bytes":len(data),"segment_count":len(chunks)}
            for j,chunk in enumerate(chunks):
                self.requests.append({"path":path,"commit":commit,"index":j})
                self.expected.append({**identity,"index":j,"start":j*16384,
                                      "end":j*16384+len(chunk),
                                      "segment_sha256":hashlib.sha256(chunk).hexdigest(),
                                      "text":chunk.decode('ascii')})
            marker=f"SYNTHETIC_MARKER_{i}"
            self.assertEqual(data.count(marker.encode()),1)
            self.requests.append({"path":path,"commit":commit,"find":marker})
            self.expected.append({**identity,"controller_coverage":"COMPLETE_VERIFIED",
                                  "model_coverage":"EXCERPTS_ONLY",
                                  "search_semantics":"CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE",
                                  "search":{"query":marker,"matching_lines":1,"shown":1,"omitted":0,
                                            "selection":"LAST_MATCHING_LINES_IN_FILE_ORDER",
                                            "matches":[{"line":1,"column":1,"excerpt_start_column":1,
                                                        "excerpt":marker,"excerpt_truncated":False,
                                                        "start_byte":0,"end_byte":len(marker),"pages":[0]}]}})
        self.assertEqual(len(self.requests),25)
        # Existing synthetic Git object fixture and bounded real shell children.
        f.calls.clear()
        source_reader = GitHubDocumentReader("fixture/project", "synthetic-p", f.get)
        for path, _ in sources:
            source_reader.read_document(self.grant, path)
        objects = {ep:f.get(ep) for ep in list(dict.fromkeys(f.calls))}
        self.marker = f.root / "calls.jsonl"
        self.exe = f.root / "gh-synthetic"
        self.home = f.root / "private-home"; self.home.mkdir(mode=0o700)
        (self.home / "gh").mkdir(mode=0o700)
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

    def test_exact_current_composition_25_independent_expected_rows(self):
        n=NativeDouble()
        scope=str(self.f.root/"session")
        state=[True]
        with guarded_document_controller(**self.options,is_running=lambda:state[0]) as (read,running):
            with bind_document_tool(n,scope=scope,grant=self.grant,result_reader=read,is_running=running):
                entry=n.snapshot_registration(TOOL_NAME,scope=scope)
                for i,(args,expected) in enumerate(zip(self.requests,self.expected)):
                    with self.subTest(request=i):
                        self.assertEqual(json.loads(entry.handler(args)),expected)
                observed=self.child_calls()
                # 25 reads * 2 HEAD checks + 7 commits + 7 blobs + 7 trees.
                self.assertEqual(len(observed),71)
                self.assertLessEqual(len(observed),128)
                self.assertEqual([sum('/'+kind+'/' in x for x in observed) for kind in ('ref','commits','blobs','trees')],[50,7,7,7])
                state[0]=False
                self.assertEqual(json.loads(entry.handler(self.requests[0])),REFUSED)
                state[0]=True
                self.assertFalse(running())
                self.assertEqual(json.loads(entry.handler(self.requests[0])),REFUSED)
                self.assertEqual(self.child_calls(),observed)
            self.assertIsNone(n.snapshot_registration(TOOL_NAME,scope=scope))
        with self.assertRaisesRegex(Refusal,"DOCUMENT_REVOKED"):read(self.grant,self.requests[0])
        self.assertEqual(self.child_calls(),observed)
        print("PASS_CURRENT_BUDGET independent_rows=25/25 children=71 head=50 commit=7 blob=7 tree=7 remaining=57 warm_stop=PASS",flush=True)

if __name__ == "__main__":
    unittest.main()
