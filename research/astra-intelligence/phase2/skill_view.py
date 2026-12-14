"""Isolated optional DEV test. Pinned upstream modules; no active Hermes. Python -I -B."""

from contextvars import ContextVar
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types

HERE = Path(__file__).resolve().parent
PINS = {
    "agent/tool_snapshot.py": "7aae4ac424daef1d64a50f887b9d4688942a1722",
    "tools/memory_tool_store.py": "026759acd4609ab2213ae89253e93a34d9b739e7",
    "tools/memory_tool.py": "4de9814df1449113d7344445c740febade5440f1",
    "approval/threat_patterns.py": "adb3b57a606165f205f2dc24a2a8bd8fec9395a6",
    "utils/files.py": "c4124596acebcd0fb0cf4037929997024afc3758",
    "utils/env.py": "5a595dc4f467c67532b225d336df34bfd91ab7af",
    "agent/skill_utils.py": "8b8ef9fe2513bf5a45c59bfcf71c5b0e1f02d71f",
    "agent/skill_preprocessing.py": "12da1e9bf9d8d660c3f03298e51697de87b04c50",
    "agent/compression_marker.py": "56b641956c855b9bcdaec7f7e9aa6b44bcffdc11",
    "tools/skills_tool.py": "1c065f7faa73f27da69441fa7042ad67104f571f",
    "tools/skills_tool_plugin.py": "90393497adc11f4462f458858380436c8ae42f68",
    "tools/skills_tool_setup.py": "c7915e98816bbb4b447674f4661a00c9933496a6",
    "tools/skills_tool_dedup.py": "ee11cf05cd3231d07a3da5b67dbd1b64488eb88d",
    "tools/skill_provenance.py": "4ab73ce25634d642a831a3de4b66283ada19e4e0",
    "utils/path_safety.py": "da76b34bd08e4fd40ff3713a20ba5a59e3c8b641",
    "hermes_yaml.py": "9eeda46bc78b54e3c896bed6b0ba6a08ddfd8470",
}
PIN = "8cdef1e3fff8317077a5b617c76e78245e83dfc8:evidence/m06/relay-coverage-reuse-dev-20261213/receipt-skill-native-candidate/SKILL.md"
SKILL = "m06-receipt-verification"


def checked(raw, pin):
    from hashlib import sha1

    if sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != pin:
        raise ValueError("pin " + pin)
    return raw


def fake(name, **kwargs):
    mod = types.ModuleType(name)
    vars(mod).update(kwargs)
    sys.modules[name] = mod


def test(root, src, candidate):
    for path, pin in PINS.items():
        dest = root / path
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes(checked((src / path).read_bytes(), pin))
    for name in ("agent", "tools", "utils", "approval", "hermes_cli", "terminal_backends"):
        (root / name).mkdir(exist_ok=True)
        (root / name / "__init__.py").touch()
    os.environ.clear()
    os.environ.update(HOME=str(root), HERMES_HOME=str(root), LANG="C.UTF-8")
    sys.path[:0] = [str(root), str(HERE), str(HERE.parent)]
    from astra2.evidence import exposure
    from astra2.strategy import require

    blocked = []

    def audit(event, args):
        if event.startswith(("subprocess.", "socket.", "os.system", "os.exec")) or (
            event == "import" and args[0] == "pm"
        ):
            blocked.append(event)
            raise RuntimeError(event)

    sys.addaudithook(audit)
    import ruamel.yaml

    require(ruamel.yaml.__version__ == "0.18.17")
    import utils
    from utils import env, files

    utils.env_var_enabled = env.env_var_enabled
    utils.atomic_write_text = files.atomic_write_text
    utils.is_truthy_value = env.is_truthy_value

    def mkdir(path):
        require(path.resolve().is_relative_to(root))
        path.mkdir(parents=True, exist_ok=True)

    local = root / "skills"
    target = local / SKILL / "SKILL.md"
    target.parent.mkdir(parents=True)
    fake(
        "hermes_constants",
        mkdir_under_hermes_home=mkdir,
        get_hermes_home=lambda: root,
        display_hermes_home=lambda: str(root),
        get_config_path=lambda: root / "config.yaml",
        get_skills_dir=lambda: local,
        get_subprocess_home=lambda: root,
    )
    registered = {}

    def register(**kw):
        registered[kw["name"]] = kw["handler"]

    fake(
        "tools.registry",
        no_cache_check_fn=lambda fn: fn,
        registry=types.SimpleNamespace(register=register),
        tool_error=lambda msg, **kw: json.dumps(dict(kw, error=msg)),
    )
    cfg = {"skills": {"inline_shell": False, "template_vars": True, "disabled": []}}
    fake(
        "hermes_cli.config",
        cfg_get=lambda *args: None,
        load_config=lambda: cfg,
        load_config_readonly=lambda: cfg,
    )
    fake("hermes_cli.profile_env", load_env_file=lambda path: {})
    fake("agent.safe_worker_policy", worker_config_snapshot=lambda: {})
    fake("terminal_backends.terminal_scope", terminal_env=lambda k, d: d)
    fake("hermes_cli._subprocess_compat", IS_WINDOWS=False, windows_hide_flags=lambda: {})
    fake(
        "tools.context",
        host_feature_enabled=lambda name: name == "builtin_memory",
        host_feature_refusal=lambda *args: None,
    )
    call = ContextVar("call", default="one")
    fake("approval.context", _approval_tool_call_id=call)
    usage = []
    fake(
        "tools.skill_usage",
        bump_use=lambda *a, **kw: usage.append("use"),
        bump_view=lambda *a, **kw: usage.append("view"),
    )
    from agent import skill_utils, skill_preprocessing
    from tools import skills_tool, skills_tool_dedup

    # Fresh fixture profile only, never scan real projects or installed skills.
    skill_utils.get_skill_search_roots = lambda path: [(skill_utils.TIER_LOCAL, path)]
    require(skills_tool._skills_dir() == local)
    h = sha256(candidate).hexdigest()
    candidate_text = candidate.decode()
    require(skill_utils.parse_frontmatter(candidate_text)[0].keys() == {"name", "description"})
    trace = []
    real = skill_preprocessing.preprocess_skill_content

    def observed(*args, **kw):
        out = real(*args, **kw)
        trace.append(sha256(out.encode()).hexdigest())
        return out

    skill_preprocessing.preprocess_skill_content = observed

    def view(session):
        raw = registered["skill_view"]({"name": SKILL}, task_id=session)
        return raw, json.loads(raw)

    def full(session):
        count = len(trace)
        raw, row = view(session)
        require(
            row.get("success") is True
            and row.get("content") == candidate_text
            and row.get("setup_needed") is False
            and row.get("name") == SKILL,
            str(row.get("error", "wrong response")),
        )
        require(len(trace) == count + 1 and trace[-1] == h, "fallback rendering")
        return raw

    # Empty B, exact intervention, true tool-level duplicate, then loss and re-read.
    def absent():
        require(not list(local.rglob("SKILL.md")))

    absent()
    target.write_bytes(candidate)
    wire = full("f")
    stub, repeated = view("f")
    require(repeated.get("dedup") is True and repeated["content_returned"] is False)
    skills_tool_dedup.release_replaced_skill_view("f", "one", wire[:50])
    call.set("two")
    require(full("f") == wire)
    skills_tool_dedup.reset_skill_view_dedup("f")
    require(full("f") == wire)
    require(full("new") == wire)
    # Same-length altered text is returned as new by Hermes. Exclude from F29.
    mutated = candidate.replace(b"aucune", b"aucunX", 1)
    require(mutated != candidate and len(mutated) == len(candidate))
    target.write_bytes(mutated)
    _, changed = view("new")
    require(changed.get("content") == mutated.decode())
    changed_pin = sha256(changed["content"].encode()).hexdigest()

    def compare(pin):
        return exposure(
            h, (("b", "fixed", (), ()), ("f", "fixed", (h,), (pin,)), ("r", "fixed", (), ()))
        )

    require(compare(changed_pin) == "DRIFT")
    target.write_bytes(candidate)
    require(full("new") == wire)
    cfg["skills"]["disabled"] = [SKILL]
    require(view("off")[1].get("success") is False)
    target.unlink()
    absent()
    f16 = memory()
    first_turn = schema_comparison()
    require(not blocked)
    return dict(
        memory=f16,
        first_turn=first_turn,
        exact=h,
        body_bytes=len(candidate),
        full_json_bytes=len(wire.encode()),
        stub_bytes=len(stub.encode()),
        dedup=True,
        after_replacement="FULL",
        after_reset="FULL",
        fresh_session="FULL",
        same_size_change=compare(changed_pin),
        restored=compare(h),
        disabled_refused=True,
        empty_profile_before_after=True,
        observed_preprocessing=len(trace),
        counter_double_events=len(usage),
        blocked_events=blocked,
        model=False,
        qualification=False,
    )


def schema_comparison():
    from astra2.strategy import require
    from astra2.protocol import first_body

    def never(*args, **kwargs):
        raise AssertionError("no discovery")

    fake("tools.user_device.schema", apply_device_parameter=never)
    from agent.tool_snapshot import agent_tool_names, _tool_defs_content_changed

    def schema(unit):
        return [
            {
                "type": "function",
                "function": {
                    "name": "estimate",
                    "parameters": {
                        "type": "object",
                        "properties": {"rate": {"type": "integer", "description": unit}},
                    },
                },
            }
        ]

    expected, changed = schema("basis points"), schema("percent")
    base = types.SimpleNamespace(tools=expected)
    require(agent_tool_names(base) == agent_tool_names(types.SimpleNamespace(tools=changed)))
    require(
        _tool_defs_content_changed(base, changed) and not _tool_defs_content_changed(base, expected)
    )

    def body(defs):
        return json.dumps(
            dict(model="DEV", messages=[dict(role="user", content="DEV")], tools=defs)
        ).encode()

    pin = sha256(body(expected)).hexdigest()

    def compare(defs):
        return first_body(body(defs), pin, pristine=True, expected_tools=expected, dispatched=0)

    require(compare(expected) == "FIRST_BODY_ONLY" and compare(changed) == "TOOL_DRIFT")
    return dict(
        same_name=True,
        upstream_content_changed=True,
        altered=compare(changed),
        exact=compare(expected),
        dispatch=False,
        body_double=True,
    )


def memory():
    """Only on temporary synthetic store. No operational memory tool invocation."""
    from tools.memory_tool import MemoryStore, get_memory_dir
    from astra2.strategy import require
    from astra2.evidence import snapshot_status

    def load():
        store = MemoryStore()
        store.load_from_disk()
        return store

    def prompt(store):
        return (store.format_for_system_prompt("memory") or "").encode()

    first = load()
    old = "DEV project A v1 | evidence 17 | estimate 25"
    new = old.replace("v1", "v2").replace("25", "18")
    other = "DEV project B | unrelated verified receipt"
    require(not prompt(first) and first.add("memory", old)["success"])
    require(first.add("memory", other)["success"])
    path = get_memory_dir() / "MEMORY.md"
    initial = path.read_bytes()
    warm = load()
    baseline = prompt(warm)
    require(old.encode() in baseline and not prompt(first))
    require(warm.replace("memory", old, new, matched_entry=old)["success"])
    changed = load()
    candidate = prompt(changed)
    require(
        len(initial) == len(path.read_bytes())
        and candidate != baseline
        and new.encode() in candidate
    )
    require(not warm.replace("memory", "DEV project A", "stale", matched_entry=old)["success"])
    status = snapshot_status(
        candidate, prompt(warm), current_scope="A:v2", expected_scope="A:v2", admitted=True
    )
    require(status == "STALE_RENDER")
    require(changed.replace("memory", new, old, matched_entry=new)["success"])
    restored = load()
    require(
        path.read_bytes() == initial and prompt(restored) == baseline and other.encode() in baseline
    )
    require(
        snapshot_status(
            baseline,
            prompt(restored),
            current_scope="revoked",
            expected_scope="A:v1",
            admitted=False,
        )
        == "BLOCK"
    )
    return dict(
        same_size=status,
        stale_replacement_refused=True,
        unrelated_preserved=True,
        restored_disk=sha256(initial).hexdigest(),
        restored_prompt=sha256(baseline).hexdigest(),
        fresh_load_equal=True,
        revoked="BLOCK",
        policy_test=False,
    )


if __name__ == "__main__":
    if not (sys.flags.isolated and sys.dont_write_bytecode and __debug__):
        raise SystemExit("use -I -B")
    candidate = checked(
        subprocess.check_output(["git", "--no-lazy-fetch", "show", PIN], cwd=HERE),
        "486d74b7c5712d8c886bd9a8dfe87f3d5599a795",
    )
    src = Path(sys.argv[1]).resolve()
    if len(sys.argv) > 2:
        sys.path.append(str(Path(sys.argv[2]).resolve()))
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(test(Path(tmp), src, candidate), indent=2))
