"""M04 DEV composition witness. No Hermes runtime, network, real token or project.
Run on the pinned candidate sources, in disposable scratch. Git and child
processes are real; registry, GitHub replies and authority are explicit doubles.
"""
import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import unittest
from jarvis.hermes_document import bind_document_tool, TOOL_NAME, TOOLSET
from jarvis.m04_controller import guarded_document_controller
from jarvis.memory import DocumentGrant
from jarvis.model import strict_json

ERROR = {"error": "DOCUMENT_READ_REFUSED"}
PREFIX = "repos/fixture/project/git/"

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def canonical_wire(value):
    # Same canonical serialization as the frozen-wire witness; no real HTTP.
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)

class RegistryDouble:
    """Only the methods needed by bind_document_tool; not native Hermes."""
    def __init__(self):
        self.registry = self
        self.scope = None
        self.entries = {}

    def current_scope_key(self):
        return self.scope

    def current_session_tool_scope(self):
        return self.scope

    @contextmanager
    def session_tool_scope(self, scope):
        old, self.scope = self.scope, scope
        try:
            yield
        finally:
            self.scope = old

    def get_entry(self, name, scope=None):
        return self.entries.get((self.scope if scope is None else scope, name))

    def get_tool_names_for_toolset(self, toolset):
        return [name for (scope, name), row in self.entries.items()
                if scope == self.scope and row.toolset == toolset]

    def register(self, *, name, toolset, schema, handler, scope, override, **options):
        assert scope == self.scope and not override and (scope, name) not in self.entries
        self.entries[scope, name] = SimpleNamespace(schema=schema, handler=handler,
                                                    toolset=toolset, options=options)

    def snapshot_registration(self, name, scope):
        return self.entries.get((scope, name))

    def deregister(self, name, scope):
        del self.entries[scope, name]

    def definitions(self):
        return [{"type": "function", "function": self.get_entry(n).schema}
                for n in self.get_tool_names_for_toolset(TOOLSET)]

class Composition(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="m04-composition-fixture-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo = self.root / "git"
        self.repo.mkdir()
        self.path = "docs/project/etat.md"
        self.raw = (b"x" * 16382 + b"ABCD" + "€".encode() + b"\n" +
                    b"y" * 36000 + b"\nBLOCK_LATE\nSTOP:scoped\n")
        target = self.repo / self.path
        target.parent.mkdir(parents=True)
        target.write_bytes(self.raw)
        (self.repo / "other.md").write_bytes(self.raw)
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")
        self.commit = self.git("rev-parse", "HEAD").decode().strip()
        self.blob = self.git("rev-parse", "HEAD:" + self.path).decode().strip()
        self.assertEqual(self.blob, git_blob(self.raw))
        self.grant = DocumentGrant("synthetic-p", self.commit, ((self.path, self.blob),))
        self.home = self.root / "home"
        self.home.mkdir(mode=0o700)
        (self.home / "gh").mkdir(mode=0o700)
        self.calls_file = self.root / "calls.jsonl"
        self.responses = self.root / "responses.json"
        self.fixture_responses()
        self.exe = self.root / "fixture-gh"
        # Executed as a real child by GhReadOnlyGet. No gh executable, socket,
        # network, ambient auth, or real credential is used by this double.
        self.exe.write_text("#!" + sys.executable + " -I\n" +
            "import json, os, sys\nfrom pathlib import Path\n" +
            "assert sys.argv[1:-1] == " + repr(["api", "--hostname", "github.com", "--method", "GET", "--header", "Accept: application/vnd.github+json", "--header", "X-GitHub-Api-Version: 2022-11-28"]) + "\n" +
            "assert os.environ.get('GH_TOKEN') == 'synthetic-only'\n" +
            "endpoint = sys.argv[-1]\n" +
            "with open(" + repr(str(self.calls_file)) + ", 'a') as f: f.write(json.dumps(endpoint) + '\\n')\n" +
            "print(json.dumps(json.loads(Path(" + repr(str(self.responses)) + ").read_bytes())[endpoint]))\n",
            encoding="utf-8")
        self.exe.chmod(0o700)
        self.native = RegistryDouble()
        self.scope = str(self.root / "session")
        self.state = True
        self.addCleanup(lambda: self.assertEqual(self.git("status", "--porcelain"), b""))

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "protocol.allow=never", "-c", "core.hooksPath=/dev/null",
            "-c", "user.name=Fixture", "-c", "user.email=fixture@local.invalid", *args], cwd=self.repo,
            env={"PATH": os.defpath, "LANG": "C", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0"})

    def fixture_responses(self):
        root = self.git("rev-parse", self.commit + "^{tree}").decode().strip()
        replies = {
            PREFIX+"ref/heads/main": {"ref": "refs/heads/main", "object": {"type": "commit", "sha": self.commit}},
            PREFIX+"commits/"+self.commit: {"sha": self.commit, "tree": {"sha": root}},
        }
        def visit(oid):
            entries = []
            for raw in self.git("ls-tree", "-z", oid).split(b"\0"):
                if not raw:
                    continue
                meta, name = raw.split(b"\t", 1)
                mode, kind, sha = meta.decode().split()
                entry = {"path": name.decode(), "mode": mode, "type": kind, "sha": sha}
                if kind == "tree":
                    visit(sha)
                elif kind == "blob":
                    data = self.git("cat-file", "blob", sha)
                    entry["size"] = len(data)
                    replies[PREFIX+"blobs/"+sha] = {"sha": sha, "size": len(data), "encoding": "base64", "content": base64.encodebytes(data).decode()}
                entries.append(entry)
            replies[PREFIX+"trees/"+oid] = {"sha": oid, "tree": entries[::-1], "truncated": False}
        visit(root)
        self.responses.write_text(json.dumps(replies), encoding="utf-8")

    def calls(self):
        if not self.calls_file.exists():
            return []
        return [json.loads(line) for line in self.calls_file.read_text().splitlines()]

    def controller(self, budget=128):
        return guarded_document_controller(repo="fixture/project", grant=self.grant,
            gh=self.exe, home=self.home, token="synthetic-only", max_calls=budget,
            wall_seconds=60, is_running=lambda: self.state)

    def bind(self, read, running):
        return bind_document_tool(self.native, scope=self.scope, grant=self.grant,
                                  result_reader=read, is_running=running)

    def args(self, **kw):
        return {"path": self.path, "commit": self.commit, **kw}

    def frozen(self):
        defs = self.native.definitions()
        self.assertEqual([x["function"]["name"] for x in defs], [TOOL_NAME])
        props = defs[0]["function"]["parameters"]["properties"]
        self.assertEqual(props["path"]["enum"], [self.path])
        self.assertEqual(props["commit"]["enum"], [self.commit])
        return canonical_wire(defs)

    def invoke(self, args, frozen):
        if canonical_wire(self.native.definitions()) != frozen:
            raise AssertionError("EXACT_DOCUMENT_ALLOWLIST")
        return strict_json(self.native.get_entry(TOOL_NAME).handler(args))

    def test_composed_cold_warm_projection_schema_and_scope(self):
        with self.controller() as (read, running):
            with self.bind(read, running):
                frozen = self.frozen()
                handler = self.native.get_entry(TOOL_NAME).handler
                row = self.invoke(self.args(find_many=["ABCD", "BLOCK_LATE", "ABSENT"]), frozen)
                self.assertEqual(row["source_blob"], self.blob)
                self.assertEqual(row["source_sha256"], hashlib.sha256(self.raw).hexdigest())
                self.assertEqual(row["source_bytes"], len(self.raw))
                self.assertEqual(row["controller_coverage"], "COMPLETE_VERIFIED")
                self.assertEqual(row["model_coverage"], "EXCERPTS_ONLY")
                self.assertNotIn("text", row)
                hit = row["searches"][0]["matches"][0]
                self.assertEqual(hit["column"], 16383)
                self.assertEqual(hit["pages"], [0, 1])
                self.assertEqual(self.raw[hit["start_byte"]:hit["end_byte"]], hit["excerpt"].encode())
                self.assertEqual(row["searches"][1]["matches"][0]["excerpt"], "BLOCK_LATE")
                self.assertEqual(row["searches"][2]["matching_lines"], 0)
                self.assertEqual(len(self.calls()), 7)
                self.assertEqual(self.invoke(self.args(find_many=["ABCD", "BLOCK_LATE", "ABSENT"]), frozen), row)
                self.assertEqual([x[len(PREFIX):] for x in self.calls()[7:]],
                    ["ref/heads/main", "commits/"+self.commit, "blobs/"+self.blob, "ref/heads/main"])
                self.assertEqual(len(self.calls()), 11)
                self.assertEqual(self.invoke(self.args(path="other.md", index=0), frozen), ERROR)
                self.assertEqual(self.invoke(self.args(index=0, find="ABCD"), frozen), ERROR)
                with self.native.session_tool_scope(str(self.root / "other-session")):
                    self.assertEqual(strict_json(handler(self.args(index=0))), ERROR)
                self.assertEqual(len(self.calls()), 11)
                # Mutate a nested enum after freeze. Same pre-wire comparison as
                # the support witness; no AIAgent or HTTP request is simulated.
                enum = self.native.get_entry(TOOL_NAME).schema["parameters"]["properties"]["path"]["enum"]
                enum.append("other.md")
                with self.assertRaisesRegex(AssertionError, "EXACT_DOCUMENT_ALLOWLIST"):
                    self.invoke(self.args(index=0), frozen)
                self.assertEqual(len(self.calls()), 11)
                enum.pop()
                self.assertEqual(self.frozen(), frozen)
            self.assertEqual(strict_json(handler(self.args(index=0))), ERROR)
            self.assertFalse(self.native.entries)
            self.assertEqual(len(self.calls()), 11)
        self.assertFalse(running())
        print("PASS_COMPOSED_COLD7_WARM4_SCHEMA_SCOPE_CLEANUP", flush=True)

    def test_composed_late_revocation_no_publication_or_reopen(self):
        with self.controller() as (read, running):
            armed = False
            def boundary(grant, args):
                nonlocal armed
                result = read(grant, args)
                if armed:
                    self.state = False  # fault injection after completed projection
                return result
            with self.bind(boundary, running):
                frozen = self.frozen()
                self.assertNotIn("error", self.invoke(self.args(find="BLOCK_LATE"), frozen))
                self.assertEqual(len(self.calls()), 7)
                armed = True
                self.assertEqual(self.invoke(self.args(find="STOP"), frozen), ERROR)
                self.assertEqual(len(self.calls()), 11)
                self.assertFalse(running())
                self.state = True  # must not reopen an observed revocation
                armed = False
                self.assertEqual(self.invoke(self.args(find="STOP"), frozen), ERROR)
                self.assertFalse(running())
                self.assertEqual(len(self.calls()), 11)
            self.assertFalse(self.native.entries)
        print("PASS_COMPOSED_LATE_STOP_NO_PUBLICATION_NO_REOPEN", flush=True)

    def test_composed_budget_exhausted_before_final_head_no_result(self):
        with self.controller(budget=10) as (read, running):
            with self.bind(read, running):
                frozen = self.frozen()
                self.assertNotIn("error", self.invoke(self.args(find="BLOCK_LATE"), frozen))
                self.assertEqual(len(self.calls()), 7)
                # Warm request has three remaining calls; the final HEAD must
                # not be skipped, and cached tree metadata cannot yield a result.
                self.assertEqual(self.invoke(self.args(find="STOP"), frozen), ERROR)
                self.assertEqual([x[len(PREFIX):] for x in self.calls()[7:]],
                    ["ref/heads/main", "commits/"+self.commit, "blobs/"+self.blob])
                self.assertEqual(len(self.calls()), 10)
                self.assertEqual(self.invoke(self.args(find="STOP"), frozen), ERROR)
                self.assertEqual(len(self.calls()), 10)
            self.assertFalse(self.native.entries)
        print("PASS_COMPOSED_BUDGET_FINAL_HEAD_REQUIRED", flush=True)

if __name__ == "__main__":
    unittest.main(verbosity=2)
