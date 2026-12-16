from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from jarvis.core import LeaseScope, Refusal, Store
from jarvis.memory import DocumentGrant, GitMemory
from jarvis.supervisor import Supervisor
from jarvis.hermes_document import TOOL_NAME
from jarvis.m04_controller import guarded_native_document_controller_from_claim


def check(value, label):
    if not value:
        raise AssertionError(label)


def git(repo: Path, *args):
    env = os.environ.copy()
    env.update({
        "GIT_AUTHOR_NAME": "JARVIS synthetic fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "JARVIS synthetic fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0",
    })
    subprocess.run(["git", *args], cwd=repo, env=env, check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)


class FakeTransport:
    def __init__(self, *args, **kwargs):
        self.args, self.kwargs = args, kwargs


class FakeReader:
    def __init__(self, *args, **kwargs):
        self.args, self.kwargs = args, kwargs

    def read_document(self, grant, path):
        raise AssertionError("reader must not run after the lease is revoked")


def main():
    with tempfile.TemporaryDirectory(prefix="jarvis-m04-real-lease-") as tmp:
        base = Path(tmp)
        workspace = base / "repos"
        repo = workspace / "alpha"
        repo.mkdir(parents=True)
        cache = base / "cache"
        cache.mkdir(mode=0o700)

        fixture = b"alpha\nbeta\n"
        source_sha = hashlib.sha256(fixture).hexdigest()
        manifest = {
            "project": "alpha",
            "tasks": [{
                "op": "line_count",
                "name": "fixture.txt",
                "expected": 2,
                "source_sha": source_sha,
                "label": "Synthetic M04 lease-to-controller test",
                "priority": 1,
                "capability": "local",
            }],
        }
        (repo / "fixture.txt").write_bytes(fixture)
        (repo / "jarvis.json").write_text(json.dumps(manifest, separators=(",", ":")), encoding="utf-8")
        git(repo, "init", "-q", "-b", "main")
        git(repo, "add", "fixture.txt", "jarvis.json")
        git(repo, "commit", "-q", "-m", "synthetic M04 fixture")

        memory = GitMemory(workspace, "alpha", "alpha")
        snapshot = memory.snapshot()
        check(len(snapshot.tasks) == 1, "one synthetic task")
        source_blob = snapshot.tasks[0].blob
        grant = DocumentGrant("alpha", snapshot.commit, (("fixture.txt", source_blob),))

        db = base / "state.sqlite"
        store = Store(db, cache, create=True)
        try:
            supervisor = Supervisor(store, [memory])
            admission = supervisor.admit_next()
            check(admission["status"] == "ADMITTED", f"admission={admission}")
            claim = supervisor.claim_document_scope(
                grant, owner="m04-synthetic-worker", seconds=30.0
            )
            check(type(claim) is tuple and len(claim) == 2, "real M03 claim tuple")
            lease, is_running = claim
            scope = is_running.__self__
            check(type(scope) is LeaseScope, "exact M03 LeaseScope type")
            check(scope._store is store, "same Store identity")
            check(scope.project == grant.project, "scope project bound")
            check(scope.task_id == lease["id"], "scope task bound")
            check(scope._owner == lease["owner"], "scope owner bound")
            check(scope._generation == lease["generation"], "scope generation bound")
            check(is_running.__func__ is LeaseScope.is_running, "exact bound LeaseScope method")
            check(is_running() is True, "lease active before STOP")

            binder_calls = []
            captured = {}

            @contextmanager
            def fake_bind(native, *, scope, grant, result_reader, is_running):
                binder_calls.append("entered")
                scope_path = Path(scope)
                check(scope_path.is_dir(), "private native scope exists")
                check(stat.S_IMODE(scope_path.stat().st_mode) == 0o700, "private scope mode 0700")
                captured.update(
                    scope_path=scope_path,
                    result_reader=result_reader,
                    is_running=is_running,
                )
                check(is_running() is True, "M04 wrapper active before STOP")
                yield TOOL_NAME

            args = {
                "repo": "synthetic/alpha",
                "gh": "/synthetic/gh",
                "home": "/synthetic/home",
                "token": "SYNTHETIC_ONLY_NOT_A_CREDENTIAL",
                "max_calls": 1,
                "wall_seconds": 1.0,
                "timeout": 0.2,
            }
            native = object()

            wrong_grant = DocumentGrant(
                "beta", snapshot.commit, (("fixture.txt", source_blob),)
            )
            with patch("jarvis.m04_controller.GhReadOnlyGet", FakeTransport), \
                 patch("jarvis.m04_controller.GitHubDocumentReader", FakeReader), \
                 patch("jarvis.m04_controller.bind_document_tool", fake_bind):
                try:
                    with guarded_native_document_controller_from_claim(
                        supervisor, native, grant=wrong_grant, claim=claim, **args
                    ):
                        raise AssertionError("wrong project unexpectedly entered binder")
                except Refusal as exc:
                    check(str(exc) == "DOCUMENT_CONTROLLER_SCOPE_INVALID",
                          f"wrong project refusal={exc}")
                check(binder_calls == [], "wrong project refused before binder")

                with guarded_native_document_controller_from_claim(
                    supervisor, native, grant=grant, claim=claim, **args
                ) as (tool_name, running):
                    check(tool_name == TOOL_NAME, "native tool name")
                    check(running() is True, "M04 running latch initially true")
                    check(captured["is_running"] is running, "same M04 running callback")
                    check(is_running() is True, "underlying M03 lease initially true")

                    store.stop("alpha", value=True)
                    check(is_running() is False, "M03 callback false after project STOP")
                    check(running() is False, "M04 latch revokes after STOP")

                    store.stop("alpha", value=False)
                    check(is_running() is False, "old M03 lease remains stale after resume")
                    check(running() is False, "M04 latch does not re-arm after resume")

                    try:
                        captured["result_reader"](
                            grant, {"path": "fixture.txt", "commit": grant.commit, "index": 0}
                        )
                    except Refusal as exc:
                        check(str(exc) == "DOCUMENT_REVOKED",
                              f"escaped reader refusal={exc}")
                    else:
                        raise AssertionError("escaped reader returned after STOP")

                check(len(binder_calls) == 1, "only correct project reached binder")
                check(not captured["scope_path"].exists(), "private native scope cleaned")

            state = store.status()
            task = state["tasks"][0]
            check(task["status"] == "PENDING", f"STOP leaves task pending: {task['status']}")
            check(task["generation"] == lease["generation"] + 1, "STOP advanced generation")
            print("PASS_REAL_M03_STORE_SUPERVISOR_LEASE_TO_M04_ADAPTER")
            print("PASS_EXACT_LEASESCOPE_STORE_PROJECT_TASK_OWNER_GENERATION")
            print("PASS_WRONG_PROJECT_REFUSED_BEFORE_BINDER")
            print("PASS_STOP_REVOKES_CALLBACK_AND_RESUME_DOES_NOT_REARM")
            print("PASS_ESCAPED_READER_REFUSED_AND_PRIVATE_SCOPE_CLEANED")
            print("SUMMARY 5/5 PASS; synthetic SQLite/Git only; no real GH/Hermes/network/credential")
        finally:
            store.close()


if __name__ == "__main__":
    main()
