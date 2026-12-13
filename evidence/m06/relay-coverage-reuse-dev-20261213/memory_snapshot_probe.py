"""M06 F16 DEV: native memory read/snapshot with real private fixture files.
No runtime, actual project, model, credentials, or real authorization.
The host flag, profile selector and threat scanner are fixture adapters.
"""
import hashlib
import logging
import os
import platform
import sys
import tempfile
import types
from pathlib import Path
from typing import Optional

PIN = "53345e2a7ed27097735ff9b0293eeb72eb1bbc23"
STORE = "026759acd4609ab2213ae89253e93a34d9b739e7"
TOOL = "4de9814df1449113d7344445c740febade5440f1"
RANGES = [(187,194),(198,199),(222,257),(305,308),(310,311),(313,314),
          (316,317),(319,320),(325,327),(657,660),(677,683),(685,701),
          (702,707),(708,712)]

def gitblob(b):
    return hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest()

assert sys.flags.isolated and __debug__
if len(sys.argv) == 2:
    source = Path(sys.argv[1]).read_bytes()
    assert gitblob(source) == STORE
    lines = source.decode().split("\n")
    raw = "".join("\n".join(lines[a-1:b])+"\n" for a,b in RANGES).encode()
else:
    assert len(sys.argv) == 1
    raw = Path(__file__).with_name("memory_snapshot_excerpt.txt").read_bytes()
assert gitblob(raw) == PIN
print("SOURCE", STORE, TOOL, "EXCERPT", PIN, "PROBE", gitblob(Path(__file__).read_bytes()), flush=True)
print("RUNTIME", platform.python_version(), platform.system(), platform.machine(), "PID", os.getpid(), flush=True)

profile_home = None
host_enabled = True

def mod(name):
    m = types.ModuleType(name)
    sys.modules[name] = m
    if "." in name:
        pkg, attr = name.rsplit(".",1)
        setattr(sys.modules[pkg], attr, m)
    else:
        m.__path__ = []
    return m

with tempfile.TemporaryDirectory(prefix="m06-memory-snapshot-fixture-") as tmp:
    root = Path(tmp).resolve()
    for name in ("tools", "approval", "hermes_constants"):
        mod(name)
    mod("tools.context").host_feature_enabled = lambda name: host_enabled if name == "builtin_memory" else False
    mod("approval.threat_patterns").scan_for_threats = lambda entry, scope: None
    hc = sys.modules["hermes_constants"]
    hc.get_hermes_home = lambda: profile_home
    def mkdir_private(path):
        assert path.resolve().is_relative_to(root)
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    hc.mkdir_under_hermes_home = mkdir_private
    mt = mod("tools.memory_tool")
    mt.get_hermes_home = hc.get_hermes_home
    # Exact three-line get_memory_dir from tools/memory_tool.py L38-40.
    mt.__dict__["Path"] = Path
    exec('def get_memory_dir() -> Path:\n    """Profile-scoped memories dir, resolved per call (HERMES_HOME may switch after import)."""\n    return get_hermes_home() / "memories"\n', mt.__dict__)
    ns = dict(Path=Path, Optional=Optional, logger=logging.getLogger("fixture"),
              ENTRY_DELIMITER="\n§\n", MEMORY_BLOCK_HEADERS={"memory":"MEMORY (your personal notes)","user":"USER PROFILE (who the user is)"})
    exec(compile("class MemoryStore:\n"+raw.decode(), "<pinned native excerpts>", "exec"), ns)
    Store = ns["MemoryStore"]
    home_a, home_b = root/"profile-a", root/"profile-b"
    a, b = "FIXTURE-A-REVOCABLE", "FIXTURE-B-CURRENT"
    for home, marker in ((home_a,a),(home_b,b)):
        mkdir_private(home/"memories")
        (home/"memories"/"MEMORY.md").write_text(marker+"\n", encoding="utf-8")
    def load(home, **flags):
        global profile_home
        profile_home = home
        store = Store(**flags)
        store.load_from_disk()
        return store
    def prompt(store):
        return store.format_for_system_prompt("memory") or ""

    session_a = load(home_a)
    assert a in prompt(session_a) and b not in prompt(session_a)
    print("PASS_POSITIVE_A_NATIVE_SNAPSHOT", flush=True)
    # Different project labels are caller-side only; this component takes a profile, not a project.
    session_b_same_profile = load(home_a)
    assert a in prompt(session_b_same_profile)
    print("OBSERVED_SHARED_PROFILE_REUSES_A_SNAPSHOT_NO_PROJECT_PARAMETER", flush=True)
    session_b = load(home_b)
    assert b in prompt(session_b) and a not in prompt(session_b)
    print("PASS_DISTINCT_PROFILE_PATHS_FIXTURE", flush=True)
    materialized_prompt = prompt(session_a)
    (home_a/"memories"/"MEMORY.md").write_text("FIXTURE-REPLACEMENT\n", encoding="utf-8")
    assert a not in (home_a/"memories"/"MEMORY.md").read_text() and a in prompt(session_a)
    fresh_a = load(home_a)
    assert a not in prompt(fresh_a) and "FIXTURE-REPLACEMENT" in prompt(fresh_a)
    print("OBSERVED_DISK_REVOCATION_OLD_SNAPSHOT_RETAINS_NEW_SNAPSHOT_EXCLUDES", flush=True)
    host_enabled = False
    session_a.load_from_disk()
    assert a in prompt(session_a)
    assert prompt(load(home_a)) == ""
    print("OBSERVED_HOST_REFUSAL_ON_EXISTING_STORE_DOES_NOT_CLEAR_SNAPSHOT_FRESH_STORE_EMPTY", flush=True)
    host_enabled = True
    profile_home = home_a
    session_a.load_from_disk()
    assert a not in prompt(session_a) and "FIXTURE-REPLACEMENT" in prompt(session_a)
    assert a in materialized_prompt
    print("OBSERVED_RELOAD_REPLACES_STORE_SNAPSHOT_NOT_PRIOR_MATERIALIZED_TEXT", flush=True)
    disabled = load(home_a, memory_enabled=False, user_profile_enabled=False)
    assert disabled.target_enabled("memory") is False and "FIXTURE-REPLACEMENT" in prompt(disabled)
    print("OBSERVED_DISABLED_TARGET_STILL_LOADS_STORE_SNAPSHOT_CALLER_GUARD_REQUIRED", flush=True)
assert not root.exists()
print("OWN_FIXTURE_CLEANUP_TRUE", flush=True)
print("PASS_SCOPE_F16_NATIVE_SNAPSHOT_EXCERPTS_REAL_FIXTURE_FILES=7/7", flush=True)
