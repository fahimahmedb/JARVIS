"""Minimal DEV repair candidate for the native callback invocation boundary.
Only the exact pinned helper is evaluated. No worker, network, DB or runtime patch.
The correction does not prevent retries across later dispatcher ticks.
"""
import ast
import difflib
import hashlib
import json
import sys
from typing import Optional

PIN = "64edb768af3e403e444caa3310f8c28ab117a197"
OLD = """    try:
        sig = inspect.signature(spawn_fn)
        if "board" in sig.parameters:
            return spawn_fn(task, workspace, board=board)
        return spawn_fn(task, workspace)
    except (TypeError, ValueError):
        return spawn_fn(task, workspace)"""
NEW = """    try:
        sig = inspect.signature(spawn_fn)
    except (TypeError, ValueError):
        sig = None
    if sig is not None and "board" in sig.parameters:
        return spawn_fn(task, workspace, board=board)
    return spawn_fn(task, workspace)"""

def need(ok, label):
    if not ok:
        raise AssertionError(label)

def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def extract(source):
    node = next(n for n in ast.parse(source).body
                if isinstance(n, ast.FunctionDef) and n.name == "_call_spawn_fn")
    return ast.get_source_segment(source, node)

def load(fragment):
    ns = {"Task": object, "Optional": Optional}
    exec(compile(fragment, "native-callback", "exec"), ns)
    return ns["_call_spawn_fn"]

def check_error(fn, error, expects_board, count):
    calls = []
    if expects_board:
        def cb(task, workspace, board=None):
            calls.append((task, workspace, board))
            raise error("synthetic callback error")
    else:
        def cb(task, workspace):
            calls.append((task, workspace))
            raise error("synthetic callback error")
    try:
        fn(cb, "fixture", "scratch", "board")
    except error:
        pass
    else:
        raise AssertionError("EXCEPTION_SWALLOWED")
    need(len(calls) == count, "CALLBACK_COUNT")
    return len(calls)

def main():
    source = json.load(sys.stdin)
    need(blob(source.encode()) == PIN, "SOURCE_PIN")
    old = extract(source)
    need(old.count(OLD) == 1, "NATIVE_HELPER_CHANGED")
    new = old.replace(OLD, NEW)
    original, corrected = load(old), load(new)
    for error in (TypeError, ValueError):
        for board in (False, True):
            need(check_error(original, error, board, 2) == 2, "RED")
            need(check_error(corrected, error, board, 1) == 1, "GREEN")
            print("RED_2_GREEN_1", error.__name__, "board_arg", board, flush=True)
    for fn in (original, corrected):
        calls = []
        def legacy(t, w):
            calls.append((t,w))
            return 7
        need(fn(legacy, "t","w","b") == 7 and calls == [("t","w")], "LEGACY_COMPAT")
        calls.clear()
        def modern(t,w,board=None):
            calls.append((t,w,board))
            return 8
        need(fn(modern,"t","w","b") == 8 and calls == [("t","w","b")], "BOARD_COMPAT")
        calls.clear()
        class NoSignature:
            @property
            def __signature__(self):
                raise ValueError("synthetic no signature")
            def __call__(self,t,w):
                calls.append((t,w))
                return 9
        need(fn(NoSignature(),"t","w","b") == 9 and calls == [("t","w")], "FALLBACK_COMPAT")
    print("PASS_COMPAT_LEGACY_BOARD_NO_SIGNATURE_6_OF_6", flush=True)
    print("".join(difflib.unified_diff(old.splitlines(keepends=True),
          new.splitlines(keepends=True),fromfile="pinned-native",tofile="candidate")),flush=True)
    print("PASS_SCOPE_M03_CALLBACK_REENTRY_REPAIR_COMPONENT_ONLY",flush=True)

if __name__ == "__main__":
    main()
