"""M06 F29 DEV: native skill_view package-dependency activation boundary.
Exact full function, fixture adapters incl parsed frontmatter, pm.ensure denied
in memory. No real pm, installs, shell, network, active skill or model.
"""
import hashlib
import json
import platform
import sys
import tempfile
import types
from pathlib import Path

SOURCE = "1c065f7faa73f27da69441fa7042ad67104f571f"
EXCERPT = "7848cbe0d8fdf2f3b8ef3d39e09b5d66ab95d76a"
def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
raw = Path(__file__).with_name("skill_view_excerpt.py").read_bytes()
assert blob(raw) == EXCERPT
print("SOURCE_BLOB", SOURCE, "EXCERPT_BLOB", EXCERPT, "PROBE_BLOB", blob(Path(__file__).read_bytes()), flush=True)
print("RUNTIME", platform.python_version(), platform.system(), platform.machine(), flush=True)
assert "pm" not in sys.modules
attempts = []
render_calls = []
def deny(dep):
    attempts.append(dep)
    raise PermissionError("fixture denied; no installation")
pm = types.ModuleType("pm")
pm.ensure = deny
sys.modules["pm"] = pm

def fail(msg, **kw):
    return json.dumps({"success": False, "error": msg, **kw})
def unexpected(*args, **kw):
    raise AssertionError("unexpected fixture route")
def render(content, *args):
    render_calls.append(True)
    return content

def allowed_frontmatter(frontmatter):
    # Proposed strict admission condition for zero install scope, fixture only.
    return "deps" not in frontmatter or (type(frontmatter["deps"]) is list and not frontmatter["deps"])

with tempfile.TemporaryDirectory(prefix="m06-f29-view-deps-") as tmp:
    home = Path(tmp)
    skill = home / "fixture"
    skill.mkdir()
    md = skill / "SKILL.md"
    md.write_text("Synthetic method only\n")
    frontmatter = {"name": "fixture", "description": "synthetic"}
    disabled = False
    ns = dict(skill_lookup_path_error=lambda name: None,
              _LOOKUP_HINT="fixture", _fail=fail, _resolve_plugin_skill=unexpected,
              skill_search_dirs=lambda: ([(0, home)], home),
              locate_skill=lambda *a: (None, skill, md),
              _read_skill_text=lambda p: p.read_text(),
              _log_security_warnings=lambda *a: None,
              _safe_frontmatter=lambda **kw: dict(frontmatter),
              skill_matches_platform=lambda fm: True,
              _owned_relative=lambda *a: "fixture",
              _is_skill_disabled=lambda *a: disabled, _skill_catalog=unexpected,
              _serve_skill_file=lambda *a, **kw: json.dumps({"success": True, "fixture_linked": True}),
              _parse_tags=lambda tags: [], _skill_linked_files=lambda path: {},
              _skill_readiness=lambda *a: ({}, {}), _preprocess_skill=render,
              _mark_background_review_read=lambda *a: None,
              _json=json.dumps, tool_error=fail)
    exec(compile(raw, "skill_view_excerpt.py", "exec"), ns)
    def view(**kw):
        attempts.clear()
        render_calls.clear()
        return json.loads(ns["skill_view"]("fixture", **kw))
    res = view()
    assert res["success"] is True and attempts == [] and render_calls == [True]
    assert allowed_frontmatter(frontmatter)
    print("PASS_NO_DEPS_NO_ENSURE", flush=True)
    frontmatter["deps"] = ["fixture-a", "fixture-b"]
    res = view()
    assert res["success"] is True and attempts == ["fixture-a", "fixture-b"]
    assert "fixture denied" in res["deps_note"] and "hermes pm install" in res["deps_note"]
    print("OBSERVED_LIST_ATTEMPTS_ALL_DENIED_BUT_SUCCESS_TRUE_AND_INSTALL_HINT", flush=True)
    frontmatter["deps"] = "fixture-c"
    res = view(preprocess=False)
    assert res["success"] is True and attempts == ["fixture-c"] and render_calls == []
    print("OBSERVED_PREPROCESS_FALSE_STILL_ENSURES_STRING_DEP", flush=True)
    res = view(file_path="references/fixture.txt")
    assert res["fixture_linked"] is True and attempts == [] and render_calls == []
    print("PASS_LINKED_FILE_BRANCH_NO_ENSURE_IN_FUNCTION", flush=True)
    disabled = True
    res = view()
    assert res["success"] is False and attempts == [] and render_calls == []
    disabled = False
    print("PASS_DISABLED_BRANCH_NO_ENSURE", flush=True)
    for value in ("fixture-c", ["fixture-a"], None, False, 0, {}, "", [""]):
        frontmatter["deps"] = value
        assert not allowed_frontmatter(frontmatter)
    frontmatter["deps"] = []
    assert allowed_frontmatter(frontmatter)
    res = view()
    assert res["success"] is True and attempts == []
    print("PASS_STRICT_PRECHECK_ABSENT_OR_ACTUAL_EMPTY_LIST_ONLY", flush=True)
assert not Path(tmp).exists()
del sys.modules["pm"]
print("OWN_FIXTURE_CLEANUP_TRUE", flush=True)
print("PASS_SCOPE_M06_F29_NATIVE_SKILL_VIEW_DEPS_ADAPTERS_ONLY=6/6", flush=True)
