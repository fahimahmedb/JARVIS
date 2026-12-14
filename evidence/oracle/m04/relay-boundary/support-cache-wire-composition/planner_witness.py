"""Pinned Hermes dispatch-plan witness, not actual Hermes or thread execution."""
import json
import logging
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Optional
import unittest

# Exact source excerpts from agent/tool_dispatch_helpers.py c7a5e0dc...
CONSTANTS = '''_NEVER_PARALLEL_TOOLS = frozenset({"clarify", "manage_connections", "manage_catalog", "setup_beat", "set_theme"})

# Read-only tools with no shared mutable session state.
_PARALLEL_SAFE_TOOLS = frozenset({
    "connectors__execute",  # pure remote batches have per-dispatch idempotency keys
    "image_generate",
    "read_file",
    "search_files",
    "session_search",
    "skill_view",
    "skills_list",
    "vision_analyze",
    "web_extract",
    "web_search",
})

# Filesystem tools admitted by path overlap: readers may share a subtree, a writer conflicts
# with ANY overlapping reservation (so a batched read never observes pre-mutation state).
_PATH_SCOPED_READERS = frozenset({"read_file", "search_files"})
_PATH_SCOPED_WRITERS = frozenset({"write_file", "patch"})
_PATH_SCOPED_TOOLS = _PATH_SCOPED_READERS | _PATH_SCOPED_WRITERS

'''
BRIDGE = '''_PARALLEL_SAFE_BRIDGE_LOOKUPS = frozenset({"tool_search", "tool_describe"})

'''
ADMISSION = '''def _batch_admission(tool_call, execution_cwd: Optional[Path]) -> tuple[str, list[Path], bool] | None:
    """Classify one call for the planner: ``None`` = sequential barrier, else
    ``(effective_name, scoped_paths, is_writer)`` (empty paths = unscoped parallel-safe)."""
    tool_name = tool_call.function.name
    if tool_name in _NEVER_PARALLEL_TOOLS:
        return None
    try:
        function_args = json.loads(tool_call.function.arguments)
    except Exception:
        _raw = tool_call.function.arguments
        logging.debug(
            "Could not parse args for %s — treating as sequential barrier; raw=%s",
            tool_name, _raw[:200] if isinstance(_raw, str) else repr(_raw)[:200],
        )
        return None
    if not isinstance(function_args, dict):
        logging.debug("Non-dict args for %s (%s) — treating as sequential barrier", tool_name, type(function_args).__name__)
        return None

    name, args = _peel_bridge_call(tool_name, function_args)
    if name in _NEVER_PARALLEL_TOOLS or _requires_extended_tool_deadline(name):
        return None
    if name in _PATH_SCOPED_TOOLS:
        scoped = _extract_parallel_scope_paths(name, args, execution_cwd=execution_cwd)
        return (name, scoped, name in _PATH_SCOPED_WRITERS) if scoped else None
    if name in _PARALLEL_SAFE_TOOLS or name in _PARALLEL_SAFE_BRIDGE_LOOKUPS or _is_mcp_tool_parallel_safe(name):
        return name, [], False
    return None


def _plan_tool_batch_segments(tool_calls, *, execution_cwd: Optional[Path] = None) -> list[tuple]:
    """Split a tool-call batch into ordered ``("parallel"|"sequential", calls)`` segments.

    Call order is preserved exactly (a later call never crosses an earlier barrier), so
    result order and side-effect boundaries match fully-sequential execution. Barriers:
    ``_NEVER_PARALLEL_TOOLS``, unparseable/non-dict args, anything not parallel-safe.
    Path-scoped tools join a run only if they don't conflict with its reservations:
    reader↔reader overlap stays parallel; any overlap involving a writer closes the run so
    the call starts a NEW run after the conflicting one lands. Runs shorter than two calls
    demote to sequential (it owns the richer inline dispatch); adjacent sequential merge.
    """
    segments: list[tuple] = []
    current: list = []
    reserved_paths: list[tuple[Path, bool]] = []  # (canonical_path, is_writer) for the current run

    def _extend_sequential(calls: list) -> None:
        if segments and segments[-1][0] == "sequential":
            segments[-1][1].extend(calls)
        else:
            segments.append(("sequential", list(calls)))

    def _close_parallel() -> None:
        nonlocal current, reserved_paths
        if len(current) >= 2:
            segments.append(("parallel", current))
        elif current:
            _extend_sequential(current)
        current, reserved_paths = [], []

    for tool_call in tool_calls:
        admission = _batch_admission(tool_call, execution_cwd)
        if admission is None:
            _close_parallel()
            _extend_sequential([tool_call])
            continue
        _name, scoped_paths, is_writer = admission
        if any(
            (is_writer or existing_is_writer) and _paths_overlap(scoped_path, existing)
            for scoped_path in scoped_paths
            for existing, existing_is_writer in reserved_paths
        ):
            _close_parallel()
        reserved_paths.extend((p, is_writer) for p in scoped_paths)
        current.append(tool_call)

    _close_parallel()
    return segments


def _should_parallelize_tool_batch(tool_calls) -> bool:
    """True iff the planner yields a single all-parallel segment for the WHOLE batch."""
    if len(tool_calls) <= 1:
        return False
    segments = _plan_tool_batch_segments(tool_calls)
    return len(segments) == 1 and segments[0][0] == "parallel"

'''

# Native manager prefix check, direct-binding path only. Store must not be touched.
MCP_TOOL_NAME_PREFIX = "mcp__"
class ForbiddenStore:
    def __getattr__(self, _):
        raise AssertionError('MCP store touched by non-MCP tool')
_store = ForbiddenStore()
def _is_mcp_tool_parallel_safe(name):
    if not name.startswith(MCP_TOOL_NAME_PREFIX):
        return False
    raise AssertionError('MCP branch outside this witness')

# Explicit doubles for branches outside the selected direct tool path.
# Direct name is unchanged by actual _peel_bridge_call when tool search is off.
def _peel_bridge_call(name, args):
    if name == 'tool_call':
        raise AssertionError('bridge not admitted in this witness')
    return name, args
extended = [False]
def _requires_extended_tool_deadline(name):
    return extended[0] and name == 'jarvis_document_page'
def _extract_parallel_scope_paths(*args, **kwargs):
    raise AssertionError('path-scoped branch outside this witness')
def _paths_overlap(*args):
    raise AssertionError('path overlap outside this witness')


def fnv(s):
    h = 2166136261
    for c in s:
        h = ((h ^ ord(c)) * 16777619) & 0xffffffff
    return h

for s, n, h in [(CONSTANTS,843,0x93c7dadb),(BRIDGE,77,0x6695846a),(ADMISSION,3889,0xf017a47e)]:
    assert (len(s),fnv(s)) == (n,h), (len(s),hex(fnv(s)))
    exec(s, globals())

def call(name, i):
    return SimpleNamespace(function=SimpleNamespace(name=name, arguments=json.dumps({'index': i})))

class PlanTests(unittest.TestCase):
    def test_25_direct_document_calls_sequential(self):
        c = [call('jarvis_document_page',i) for i in range(25)]
        for value in (False,True):
            extended[0] = value
            self.assertEqual(_plan_tool_batch_segments(c), [('sequential',c)])
            self.assertFalse(_should_parallelize_tool_batch(c))
        extended[0] = False
        print('PASS_DIRECT_25_ONE_SEQUENTIAL_SEGMENT extended_deadline_both_branches',flush=True)
    def test_mixed_batch_does_not_cross_barrier(self):
        c = [call(n,i) for i,n in enumerate(['skill_view','skill_view','jarvis_document_page','skill_view','skill_view'])]
        self.assertEqual(_plan_tool_batch_segments(c), [('parallel',c[:2]),('sequential',c[2:3]),('parallel',c[3:])])
        self.assertFalse(_should_parallelize_tool_batch(c))
        print('PASS_MIXED_PARALLEL_SEQUENTIAL_PARALLEL',flush=True)

if __name__ == '__main__':
    print(f'PID={os.getpid()} PYTHON={sys.version.split()[0]}',flush=True)
    unittest.main(verbosity=2)
