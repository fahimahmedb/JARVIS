"""Independent synthetic composition: existing lease + cache + actual binder + registry fixture."""
import hashlib
import json
import stat
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from jarvis.core import Store, LeaseScope, Refusal
from jarvis.memory import GitMemory, DocumentGrant, document_page, document_matches
from jarvis.supervisor import Supervisor
from jarvis.hermes_document import TOOL_NAME
from jarvis.m04_controller import guarded_native_document_controller_from_claim
from test_m04_github_reader import GitHubReaderTests
from test_m04_projection_controller import NativeDouble

def need(ok, label):
    if not ok:
        raise AssertionError(label)
    print("PASS", label, flush=True)

f = GitHubReaderTests("test_exact_membership_and_pagination")
try:
    f.setUp()
    f.path = "other.md"
    manifest = {"project": "synthetic-p", "tasks": [{
        "op": "sha256", "name": f.path, "expected": hashlib.sha256(f.raw).hexdigest(),
        "source_sha": hashlib.sha256(f.raw).hexdigest(), "label": "Synthetic composition",
        "priority": 1, "capability": "local"}]}
    (f.repo / "jarvis.json").write_text(json.dumps(manifest), encoding="utf-8")
    f.git("add", "jarvis.json")
    f.git("commit", "-qm", "synthetic manifest")
    f.commit = f.git("rev-parse", "HEAD").decode().strip()
    f.blob = f.git("rev-parse", "HEAD:" + f.path).decode().strip()
    f.grant = DocumentGrant("synthetic-p", f.commit, ((f.path, f.blob),))
    memory = GitMemory(f.root, "synthetic", f.grant.project)
    doc = memory.read_document(f.grant, f.path)
    cache = f.root / "fixture-cache"
    cache.mkdir(mode=0o700)
    store = Store(f.root / "state.sqlite", cache, create=True)
    try:
        supervisor = Supervisor(store, [memory])
        need(supervisor.admit_next()["status"] == "ADMITTED", "LOCAL_ADMISSION")
        lease = store.claim("m04-synthetic-worker", seconds=90, allowed_projects=(f.grant.project,))
        scope = store.scope_for_lease(lease, expected_project=f.grant.project)
        need(type(scope) is LeaseScope and scope.is_running() is True, "PREEXISTING_LEASE")
        claim = (lease, scope.is_running)
        def lease_count():
            return store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]
        need(lease_count() == 1, "ONE_CLAIM_BEFORE_BIND")
        native = NativeDouble()
        args = {"path": f.path, "commit": f.commit}
        refuse = {"error": "DOCUMENT_READ_REFUSED"}
        opts = dict(repo="fixture/project", grant=f.grant, claim=claim,
                    gh="/synthetic/never-executed", home="/synthetic/never-used",
                    token="synthetic-only-not-a-credential", max_calls=12, wall_seconds=20)
        # Real reader and binder; no actual transport process or network.
        def get_factory(*unused, **kw):
            return f.get
        with patch("jarvis.m04_controller.GhReadOnlyGet", get_factory):
            with guarded_native_document_controller_from_claim(supervisor, native, **opts) as (tool_name, running):
                current_scope = Path(native.scope)
                need(tool_name == TOOL_NAME and current_scope.is_dir() and
                     stat.S_IMODE(current_scope.stat().st_mode) == 0o700, "PRIVATE_CONTROLLER_SCOPE")
                entry = native.snapshot_registration(TOOL_NAME, scope=str(current_scope))
                need(entry is not None, "CAS_BINDER_REGISTERED")
                find = json.loads(entry.handler({**args, "find_many": ["BLOCK_LATE", "absent"]}))
                need(find["searches"] == [document_matches(doc, q, 3) for q in ("BLOCK_LATE", "absent")]
                     and find["source_blob"] == doc.blob, "COLD_FIND_WIRE_MATCH")
                cold = list(f.calls)
                need(len(cold) == 5, "COLD_5_GET")
                page = json.loads(entry.handler({**args, "index": 0}))
                need(page == document_page(doc, 0), "WARM_PAGE_WIRE_MATCH")
                warm = f.calls[len(cold):]
                need(warm == [f.prefix + "ref/heads/main"] * 2, "WARM_2_HEAD_ONLY")
                before = list(f.calls)
                need(lease_count() == 1, "NO_SECOND_CLAIM_DURING_BIND")
                store.stop(f.grant.project, value=True)
                need(not scope.is_running() and not running(), "SYNTHETIC_STOP_REVOKES_LEASE_AND_CONTROLLER")
                need(json.loads(entry.handler({**args, "index": 0})) == refuse and f.calls == before,
                     "STOP_WARM_WIRE_REFUSES_WITH_ZERO_GET")
            need(native.snapshot_registration(TOOL_NAME, scope=str(current_scope)) is None and
                 not current_scope.exists(), "BINDER_AND_PRIVATE_SCOPE_CLEANED")
            need(json.loads(entry.handler({**args, "index": 0})) == refuse and f.calls == before,
                 "ESCAPED_WIRE_REFUSES_WITH_ZERO_GET")
        need(lease_count() == 1 and store.status()["projects"][0]["stopped"] == 1,
             "SINGLE_CLAIM_AND_SYNTHETIC_STOP_PRESERVED")
        need(f.git("status", "--porcelain") == b"", "FIXTURE_GIT_UNCHANGED")
        print("SUMMARY=16/16 PASS; cold=5 warm=2 post_stop=0; SQLite + Git + reader + binder code, registry and GET fixtures; no real runtime", flush=True)
    finally:
        store.close()
finally:
    f.doCleanups()
