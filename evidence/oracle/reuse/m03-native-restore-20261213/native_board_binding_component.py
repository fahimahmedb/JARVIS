"""DEV component: exact native board path resolution under worker context.
No native registry, DB open, network, task state change, or completion authority.
"""
import ast
import contextlib
from contextvars import ContextVar, Token
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import types
from typing import Optional


def need(ok, label):
    if not ok:
        raise AssertionError(label)
    print("PASS", label, flush=True)


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def main():
    source, delegation = json.load(sys.stdin)
    need(blob(source.encode()) == "a2d337774b868f194f93f445f844ecc9c4b8d814", "DB_SOURCE_PIN")
    need(blob(delegation.encode()) == "6e94f8d3a931863cfaaba7c9a2e422630ef6345a", "CONTEXT_SOURCE_PIN")
    agent = types.ModuleType("agent")
    context = types.ModuleType("agent.delegation_context")
    agent.delegation_context = context
    sys.modules["agent"] = agent
    sys.modules["agent.delegation_context"] = context
    exec(compile(delegation, "pinned-delegation-context", "exec"), context.__dict__)
    names = {"pin_first_board_resolution", "scoped_current_board", "_normalize_board_slug",
             "_slug_or_default", "kanban_home", "boards_root", "board_dir",
             "_explicit_board_slug", "_explicit_board_intent_pinned", "_board_path", "kanban_db_path"}
    constants = {"DEFAULT_BOARD", "_CURRENT_BOARD_OVERRIDE", "_PIN_FIRST_BOARD_RESOLUTION", "_BOARD_SLUG_RE"}
    selected = []
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            selected.append(node)
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in constants for t in node.targets):
            selected.append(node)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in constants:
            selected.append(node)
    need(len(selected) == len(names) + len(constants), "AST_SELECTION")
    ns = dict(os=os, re=re, Path=Path, Optional=Optional, ContextVar=ContextVar, Token=Token,
              contextlib=contextlib)
    exec(compile(ast.fix_missing_locations(ast.Module(body=selected, type_ignores=[])),
                 "pinned-board-resolver", "exec"), ns)
    with tempfile.TemporaryDirectory(prefix="jarvis-m03-board-binding-") as root:
        root = str(Path(root).resolve())
        original = dict(os.environ)
        try:
            # Test only private synthetic paths; never open a database.
            for key in list(os.environ):
                if key.startswith("HERMES_KANBAN_") or key == context.DELEGATED_CHILD_ENV_MARKER:
                    os.environ.pop(key)
            os.environ["HERMES_KANBAN_HOME"] = root
            pinned = Path(root) / "pinned.db"
            other = Path(root) / "kanban" / "boards" / "other" / "kanban.db"
            os.environ["HERMES_KANBAN_DB"] = str(pinned)
            os.environ["HERMES_KANBAN_TASK"] = "t_11111111"
            os.environ["HERMES_KANBAN_RUN_ID"] = "7"
            resolve = ns["kanban_db_path"]
            need(resolve() == pinned, "WORKER_DEFAULT_PIN")
            need(resolve("other") == pinned, "WORKER_EXPLICIT_BOARD_STAYS_PINNED")
            with ns["scoped_current_board"]("other"):
                need(resolve() == pinned, "WORKER_SCOPED_BOARD_STAYS_PINNED")
            # A missing pin is not protected by a task/run marker alone.
            os.environ.pop("HERMES_KANBAN_DB")
            need(resolve("other") == other, "OBSERVED_MISSING_PIN_EXPLICIT_PATH")
            os.environ["HERMES_KANBAN_DB"] = str(pinned)
            with context.non_dispatcher_owned_context():
                need(context.owned_kanban_task() == "" and resolve("other") == pinned,
                     "INHERITED_CONTEXT_NOT_OWNER_STILL_PINNED")
            os.environ.pop("HERMES_KANBAN_TASK")
            os.environ.pop("HERMES_KANBAN_RUN_ID")
            need(resolve("other") == other, "MANUAL_EXPLICIT_BOARD_ROUTE")
            with ns["pin_first_board_resolution"]():
                need(resolve("other") == pinned, "MACHINE_ENUMERATION_PIN")
            os.environ[context.DELEGATED_CHILD_ENV_MARKER] = root
            need(resolve("other") == pinned and context.kanban_path_is_fenced(pinned),
                 "DESCENDANT_PIN_AND_WRITE_FENCE")
            need(not pinned.exists() and not other.exists(), "NO_DB_OPEN_OR_CREATION")
        finally:
            os.environ.clear()
            os.environ.update(original)
    print("PASS_SCOPE_M03_NATIVE_BOARD_BINDING_COMPONENT_12_OF_12", flush=True)


if __name__ == "__main__":
    main()
