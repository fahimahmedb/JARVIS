from __future__ import annotations

import concurrent.futures
import contextvars
import json
import sqlite3
import sys
import threading
import time
import textwrap
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

# Exact source identities re-fetched from GitHub for this source-derived challenge.
SOURCE_PINS = {
    "jarvis/core.py": "8d94f837c7c40f39e9478fda6715012883c5c6fe",
    "jarvis/supervisor.py": "1abc6f00e0433c47b7ce999c20a2a374989b14cb",
    "jarvis/m04_controller.py": "066ddd668232ce908fad63fd4a716c544bed9034",
    "jarvis/hermes_document.py": "c23e7d688a330862a7617a2e52765e6b1a83c19a",
    "agent/tool_executor.py": "e94cc397f6688253036b3d2935c7e59bc5f405b1",
    "agent/tool_dispatch_helpers.py": "c7a5e0dc2ca4878f9b2ab243f532a5ee567da0a4",
    "tools/calls.py": "79bf9a7733e2b3cb90a476aca730400671137bb8",
    "tools/context.py": "c2dc13f0a12946b2cdfcc0045548dfb14aafdba4",
    "tools/registry.py": "cdb33762d9fdf370ddba65d7f7445e7403ab9d7f",
    "tools/user_device/dispatch.py": "0ca485e1218afbd4e0f79f6278bf84a62d5a9ed1",
}

# Exact source excerpts inspected at the pinned blobs above.
M03_CONNECT = "self.db = sqlite3.connect(self.path, timeout=10, isolation_level=None)"
M03_LEASE_SCOPE_METHOD = '''    def is_running(self) -> bool:
        try:
            row = self._store._active(
                {"id": self.task_id, "owner": self._owner, "generation": self._generation},
                time.time(),
            )
        except Refusal:
            return False
        return row["project"] == self.project'''
M03_ACTIVE_METHOD = '''    def _active(self, lease, now):
        row = self.db.execute("""
            SELECT t.*,p.stopped AS project_stop,c.stopped AS global_stop
            FROM tasks t JOIN projects p ON t.project=p.id CROSS JOIN control c WHERE t.id=?
        """, (lease["id"],)).fetchone()
        if (row is None or row["status"] != "LEASED" or row["owner"] != lease["owner"]
                or row["generation"] != lease["generation"] or row["lease_until"] <= now
                or row["project_stop"] or row["global_stop"]):
            raise Refusal("STALE_OR_STOPPED_LEASE")
        return row'''
M04_RUNNING_METHOD = '''    def running():
        if revoked.is_set():
            return False
        try:
            allowed = is_running() is True
        except Exception:
            allowed = False
        if not allowed:
            revoked.set()
        return not revoked.is_set()'''
M04_TO_BINDER = '''            with bind_document_tool(
                    native, scope=scope, grant=grant,
                    result_reader=result_reader, is_running=running) as tool_name:
                yield tool_name, running'''
HERMES_NEVER_PARALLEL = '_NEVER_PARALLEL_TOOLS = frozenset({"clarify", "manage_connections", "manage_catalog", "setup_beat", "set_theme"})'
HERMES_WORKER_DISPATCH = '''    def _run() -> _ManagedToolResult:
        with _registered_tool_worker(agent) as tid:
            worker_tid.append(tid)
            return _run_agent_tool_execution_middleware(agent, authorization_gate=authorization_gate, **kwargs)

    if ref.trace is None:
        ref.trace = []
    if prepared is None:
        executor = DaemonThreadPoolExecutor(max_workers=1)
        future = executor.submit(propagate_context_to_thread(_run))'''
HERMES_REGISTRY_SYNC_CALL = '''            if entry.is_async:
                result = run_async(entry.handler(args, **kwargs))
            else:
                result = entry.handler(args, **kwargs)'''
HERMES_REGISTER_DEFAULT = '''        self, name: str, toolset: str, schema: dict, handler: Callable,
        check_fn: Callable | None = None, requires_env: list | None = None, is_async: bool = False,'''
HERMES_DEVICE_DEFAULT = '''    if not isinstance(args, dict) or "device" not in args:
        return call(args, kwargs)'''
M06_BINDER_REGISTER = '''            registry.register(name=TOOL_NAME,toolset=TOOLSET,schema=schema,
                              handler=handler,scope=scope,override=False,
                              max_result_size_chars=104857,execution_timeout=35.0)'''
M06_BINDER_ALLOWED = '''    def allowed():
        return (active and native.current_session_tool_scope() == scope
                and is_running() is True)'''
M06_BINDER_HANDLER = '''    def handler(args):
        try:
            if not allowed():
                return _error()
            _request(grant,args)
            # Never pass the model a credential or complete document in projection mode.
            if result_reader is None:
                row=document_result(grant,args,reader,allowed)
            else:
                row=result_reader(grant,args)
            if not allowed():
                return _error()
            wire=_checked_projection(grant,args,row)
            return wire if allowed() else _error()
        except Exception:
            return _error()'''


def require(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)


class Refusal(RuntimeError):
    pass


class StoreSlice:
    """Minimal SQLite host for the exact M03 _active source method."""

    def __init__(self) -> None:
        # Mirrors the pinned M03 sqlite3.connect call: no check_same_thread override.
        self.db = sqlite3.connect(":memory:", timeout=10, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE tasks (
                id TEXT PRIMARY KEY, project TEXT, owner TEXT, generation INTEGER,
                status TEXT, lease_until REAL
            );
            CREATE TABLE projects (id TEXT PRIMARY KEY, stopped INTEGER);
            CREATE TABLE control (id INTEGER PRIMARY KEY, stopped INTEGER);
            INSERT INTO projects VALUES ('alpha', 0);
            INSERT INTO control VALUES (1, 0);
            INSERT INTO tasks VALUES ('task-1','alpha','worker-1',1,'LEASED',9999999999);
        """)


@dataclass(frozen=True)
class LeaseScopeSlice:
    _store: Any
    task_id: str
    project: str
    _owner: str
    _generation: int


# Execute the exact source-derived M03 methods, not hand-written equivalents.
_active_ns = {"Refusal": Refusal}
exec(textwrap.dedent(M03_ACTIVE_METHOD), _active_ns)
StoreSlice._active = _active_ns["_active"]
_scope_ns = {"Refusal": Refusal, "time": time}
exec(textwrap.dedent(M03_LEASE_SCOPE_METHOD), _scope_ns)
LeaseScopeSlice.is_running = _scope_ns["is_running"]


def main() -> None:
    # Source-contract assertions, including the inline-only counterexample.
    require(M03_CONNECT == "self.db = sqlite3.connect(self.path, timeout=10, isolation_level=None)",
            "M03 connection source slice changed")
    require("check_same_thread=False" not in M03_CONNECT, "unexpected SQLite thread override")
    require("self._store._active(" in M03_LEASE_SCOPE_METHOD and "except Refusal:" in M03_LEASE_SCOPE_METHOD
            and "except Exception" not in M03_LEASE_SCOPE_METHOD,
            "LeaseScope exception boundary changed")
    require("self.db.execute" in M03_ACTIVE_METHOD, "LeaseScope does not reach the Store connection")
    require("except Exception:" in M04_RUNNING_METHOD and "revoked.set()" in M04_RUNNING_METHOD,
            "M04 sticky fail-closed latch changed")
    require("is_running=running" in M04_TO_BINDER, "M04 no longer passes its lease-backed guard to binder")
    require('"jarvis_document_page"' not in HERMES_NEVER_PARALLEL,
            "document tool unexpectedly moved to inline-only list")
    require("DaemonThreadPoolExecutor(max_workers=1)" in HERMES_WORKER_DISPATCH
            and "executor.submit(propagate_context_to_thread(_run))" in HERMES_WORKER_DISPATCH,
            "Hermes sequential worker dispatch source changed")
    require("result = entry.handler(args, **kwargs)" in HERMES_REGISTRY_SYNC_CALL,
            "Hermes synchronous registry dispatch source changed")
    require("is_async: bool = False" in HERMES_REGISTER_DEFAULT,
            "Hermes sync-handler default changed")
    require("registry.register(name=TOOL_NAME" in M06_BINDER_REGISTER
            and "is_async=True" not in M06_BINDER_REGISTER,
            "M06 binder registration call shape changed")
    require("is_running() is True" in M06_BINDER_ALLOWED and "except Exception:" in M06_BINDER_HANDLER,
            "M06 binder callback/error boundary changed")
    require("if not isinstance(args, dict) or \"device\" not in args" in HERMES_DEVICE_DEFAULT,
            "Hermes device dispatch default changed")

    store = StoreSlice()
    scope = LeaseScopeSlice(store, "task-1", "alpha", "worker-1", 1)
    main_thread = threading.get_ident()
    require(scope.is_running() is True, "same-thread exact M03 lease callback must be active")

    profile = contextvars.ContextVar("hermes_profile", default=None)
    profile.set("synthetic-profile")
    session_scope = contextvars.ContextVar("hermes_session_tool_scope", default=None)
    scope_key = "/synthetic/private-scope"
    session_scope.set(scope_key)
    copied_context = contextvars.copy_context()

    revoked = threading.Event()
    m04_ns = {"revoked": revoked, "is_running": scope.is_running}
    exec(textwrap.dedent(M04_RUNNING_METHOD), m04_ns)
    running = m04_ns["running"]
    require(running() is True, "exact M04 running latch must initially allow same-thread callback")

    reader_calls: list[str] = []
    native = SimpleNamespace(current_session_tool_scope=session_scope.get)
    m06_ns = {
        "active": True,
        "native": native,
        "scope": scope_key,
        "is_running": running,
        "_error": lambda: '{"error":"DOCUMENT_READ_REFUSED"}',
        "_request": lambda _grant, _args: None,
        "grant": object(),
        "result_reader": lambda _grant, _args: (reader_calls.append("entered") or {"result": "synthetic-read"}),
        "_checked_projection": lambda _grant, _args, row: row,
        "document_result": lambda *_args: None,
        "reader": None,
    }
    exec(textwrap.dedent(M06_BINDER_ALLOWED), m06_ns)
    exec(textwrap.dedent(M06_BINDER_HANDLER), m06_ns)
    handler = m06_ns["handler"]

    same_thread_handler = handler({"path": "fixture.md", "commit": "a" * 40})
    require(same_thread_handler == {"result": "synthetic-read"},
            "same-thread exact M06 handler should reach the synthetic reader")
    require(reader_calls == ["entered"], "same-thread reader entry count mismatch")

    # The next call is made through the pinned Hermes sequential worker-thread path.
    reader_calls.clear()
    def worker_call() -> dict:
        worker_thread = threading.get_ident()
        copied_profile = profile.get()
        copied_scope = session_scope.get()
        try:
            scope.is_running()
            direct_error = None
        except Exception as exc:
            direct_error = type(exc).__name__
        handler_result = handler({"path": "fixture.md", "commit": "a" * 40})
        return {
            "thread_id": worker_thread,
            "profile": copied_profile,
            "session_scope": copied_scope,
            "direct_callback_error": direct_error,
            "handler_result": handler_result,
            "reader_calls": list(reader_calls),
            "revoked_in_worker": revoked.is_set(),
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        worker = pool.submit(copied_context.run, worker_call).result()

    require(worker["thread_id"] != main_thread, "Hermes worker must be a distinct OS thread")
    require(worker["profile"] == "synthetic-profile", "ContextVar profile propagation must be preserved")
    require(worker["session_scope"] == scope_key, "session-scope ContextVar propagation must be preserved")
    require(worker["direct_callback_error"] == "ProgrammingError",
            f"unexpected cross-thread Store callback result: {worker['direct_callback_error']}")
    require(json.loads(worker["handler_result"]).get("error") == "DOCUMENT_READ_REFUSED",
            "exact M06 handler must fail closed on cross-thread lease callback")
    require(worker["reader_calls"] == [], "reader must not be entered after callback failure")
    require(worker["revoked_in_worker"] is True, "M04 latch must revoke on callback exception")
    require(running() is False, "M04 revocation must remain sticky on the creator thread")

    print("PASS_SOURCE_CONTRACT_M03_SQLITE_DEFAULT_THREAD_OWNERSHIP")
    print("PASS_SOURCE_CONTRACT_HERMES_SEQUENTIAL_TOOL_WORKER")
    print("PASS_SOURCE_CONTRACT_JARVIS_DOCUMENT_PAGE_NOT_INLINE_ONLY")
    print("PASS_SOURCE_CONTRACT_M06_SYNCHRONOUS_HANDLER_CALLS_LEASE_CALLBACK")
    print("PASS_RUNTIME_EXACT_M03_ACTIVE_AND_LEASE_SCOPE_METHODS_SAME_THREAD")
    print("PASS_RUNTIME_EXACT_M04_RUNNING_LATCH_AND_M06_HANDLER_SAME_THREAD")
    print("PASS_RUNTIME_CONTEXTVAR_PROPAGATION_WITH_DISTINCT_THREAD")
    print("PASS_RUNTIME_CROSS_THREAD_SQLITE_PROGRAMMING_ERROR_STICKY_REFUSAL")
    print("SUMMARY 8/8 PASS; exact source-derived methods + SQLite thread-affinity reproduction only")
    print(json.dumps({
        "python": sys.version.split()[0],
        "sqlite3": sqlite3.sqlite_version,
        "main_thread_id": main_thread,
        "worker_thread_id": worker["thread_id"],
        "contextvars_propagated": worker["profile"] == "synthetic-profile" and worker["session_scope"] == scope_key,
        "same_thread_handler": same_thread_handler,
        "cross_thread_callback_exception": worker["direct_callback_error"],
        "cross_thread_handler": json.loads(worker["handler_result"]),
        "cross_thread_reader_calls": worker["reader_calls"],
        "m04_latch_revoked": worker["revoked_in_worker"],
        "source_pin_count": len(SOURCE_PINS),
    }, sort_keys=True))
    store.db.close()


if __name__ == "__main__":
    main()
