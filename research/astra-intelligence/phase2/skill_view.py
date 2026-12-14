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
    "hermes_dir_acl.py": "6e5407ddc1605bcbb111ba3b8db08597f5632be3",
    "tools/registry.py": "cdb33762d9fdf370ddba65d7f7445e7403ab9d7f",
    "tools/context.py": "c2dc13f0a12946b2cdfcc0045548dfb14aafdba4",
    "tools/arg_validation.py": "d1084f91c1c7c5f24e129d0b8a407d164aa27288",
    "hermes_constants.py": "6440f9a8d3b7b474a4adb17c48a1272b184ee1ac",
    "hermes_scope.py": "caa32072c026e7e796c3b261ab3a150416821be0",
    "terminal_backends/hosted_scope.py": "96d299f7828a08fb5baaa719e72203a8f0fa85d9",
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
    for path, pin in {
        "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
        "jarvis/core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
        "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
        "jarvis/memory.py": "d2082b3e6d81836a878d6eea5275d28a628ce542",
        "tools/m01_context_fixture.py": "37c146af8aa0d811e33010e9d373363abba3054b",
        "jarvis/hermes_document.py": "4857a3b005410efa0966114c4c3d4b968278a6fc",
    }.items():
        ref = (
            "8480f771924b92b7b098ba5fe3086d753c7c2e64"
            if path.endswith("hermes_document.py")
            else "HEAD"
        )
        data = subprocess.check_output(
            ["git", "--no-lazy-fetch", "show", ref + ":" + path], cwd=HERE
        )
        (root / path).parent.mkdir(exist_ok=True, parents=True)
        (root / path).write_bytes(checked(data, pin))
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

    local = root / "skills"
    target = local / SKILL / "SKILL.md"
    target.parent.mkdir(parents=True)
    from hermes_constants import get_hermes_home
    from tools.registry import registry

    require(get_hermes_home().resolve() == root.resolve() and registry.get_all_entries() == [])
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
        raw = registry.dispatch("skill_view", {"name": SKILL}, task_id=session)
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
    contrast = document_contrast(root, json.loads(wire)["content"])
    require(not blocked)
    return dict(
        registry="UPSTREAM_MODULE_DISPATCH",
        M01_M04_F29=contrast,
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


def document_contrast(root, rendered):
    """Three separate native scopes on one immutable synthetic document.
    Full registry and M04 dispatch, no service. Chat requests are doubles.
    """
    from astra2.protocol import skill_preamble, first_body
    from astra2.domain import interpret
    from astra2.strategy import require
    from jarvis.hermes_document import bind_document_tool
    from jarvis.memory import DocumentGrant, pinned_document_from_bytes
    from tools import registry as native
    from tools.m01_context_fixture import compare_chat_preambles
    from tests.transfer import projection

    case = next(c for c in projection() if c["id"] == "D05")
    path = "receipt.md"
    grant = DocumentGrant("fixture", "b" * 40, ((path, case["blob"]),))
    content = case["document"].encode()
    calls = []

    def reader(g, p):
        require(g == grant and p == path)
        calls.append(p)
        return pinned_document_from_bytes(g, p, case["blob"], content)

    registry = native.registry
    baseline = registry.get_all_tool_names()
    h = sha256(rendered.encode()).hexdigest()
    bodies, frames, pins, results = [], [], [], []
    prefix = "Synthetic DEV only.\n"

    def encode(body):
        return json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()

    for i, active in enumerate((False, True, False)):
        sid = "case-" + str(i)
        scope = str(root / sid)
        require(native.current_session_tool_scope() is None)
        with bind_document_tool(
            native, scope=scope, grant=grant, reader=reader, is_running=lambda: True
        ) as name:
            defs = registry.get_definitions({name})
            require(len(defs) == 1 and defs[0]["function"]["name"] == name)
            schema = defs[0]["function"]["parameters"]["properties"]
            require(schema["commit"]["enum"] == [grant.commit] and schema["path"]["enum"] == [path])
            body = dict(
                model="DEV",
                max_tokens=80,
                stream=False,
                tools=defs,
                messages=[
                    dict(role="system", content=prefix + (rendered if active else "")),
                    dict(role="user", content=case["question"]),
                ],
            )
            bodies.append(body)
            pins.append(sha256(encode(body)).hexdigest())
            frames.append((sid, "fixed", (h,) if active else (), True, encode(body)))
            result = registry.dispatch(
                name, dict(path=path, commit=grant.commit, find=case["literal"])
            )
            parsed = json.loads(result)
            require(parsed["source_blob"] == case["blob"])
            require(
                interpret(parsed, contract="F-3:EUR:integer:unique:v1", current=True)["amount"]
                == (10, 1)
            )
            results.append(sha256(result.encode()).hexdigest())
        require(
            native.current_session_tool_scope() is None
            and registry.get_all_tool_names() == baseline
        )
        require(registry.snapshot_registration(name, scope=scope) is None)
    require(len(calls) == 3 and len(set(results)) == 1)
    tools = bodies[0]["tools"]
    audit = skill_preamble(
        tuple(frames),
        h,
        expected_body=tuple(pins),
        tools=tools,
        prefix=prefix,
        suffix="",
        section=rendered,
    )
    require(audit["status"] == "EXPOSURE_ONLY")

    # Size counter double. Never infer tokens from this probe.
    def proxy(_, b):
        return dict(object="response.input_tokens", input_tokens=len(encode(b)))

    def compare(body):
        return compare_chat_preambles(
            proxy,
            bodies[0],
            body,
            prompt=case["question"],
            expected_model="DEV",
            output_budget=80,
            tool_value="never-sent-oracle",
        )

    contrast = compare(bodies[1])
    require(
        contrast["baseline_body_sha256"] == pins[0] == pins[2]
        and contrast["candidate_body_sha256"] == pins[1]
    )
    # Additional system text slips through M01 alone by design.
    drift = json.loads(encode(bodies[1]))
    drift["messages"][0]["content"] += "unrelated"
    require(compare(drift)["qualified"] is False)
    changed = encode(drift)
    invalid = skill_preamble(
        (frames[0], (*frames[1][:-1], changed), frames[2]),
        h,
        expected_body=(pins[0], sha256(changed).hexdigest(), pins[2]),
        tools=tools,
        prefix=prefix,
        suffix="",
        section=rendered,
    )
    require(invalid["status"] == "INCOMPARABLE")
    stale = json.loads(encode(bodies[1]))
    stale["tools"][0]["function"]["parameters"]["properties"]["commit"]["enum"] = ["a" * 40]
    changed = encode(stale)
    require(
        first_body(
            changed, sha256(changed).hexdigest(), pristine=True, expected_tools=tools, dispatched=0
        )
        == "TOOL_DRIFT"
    )
    return dict(
        views=results,
        scope_cleanup=True,
        reader_calls=len(calls),
        ordered_tool_sha256=sha256(encode(tools)).hexdigest(),
        rendered_system_double=True,
        body_pins=pins,
        body_bytes=[len(encode(b)) for b in bodies],
        contrast=audit["status"],
        additional_system=invalid["status"],
        stale_schema="TOOL_DRIFT",
        exact_tokens=None,
        model=False,
        native_admission=False,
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
