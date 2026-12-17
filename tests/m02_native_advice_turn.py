"""M02 pinned Hermes component witness.

Usage: python3 -I -S -B tests/m02_native_advice_turn.py /path/to/offline/hermes
The Hermes subtree must already be present, pinned to the commit in UPSTREAM.
No discovery, plugin, agent, model, provider, board file or hosted backend.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import platform
import sqlite3
import sys
import threading
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "750c82d8c6ea29fe0d431cd71d4baef86692eb64"
PINS = {
    "hermes_constants.py": "6440f9a8d3b7b474a4adb17c48a1272b184ee1ac",
    "hermes_scope.py": "caa32072c026e7e796c3b261ab3a150416821be0",
    "utils/env.py": "5a595dc4f467c67532b225d336df34bfd91ab7af",
    "terminal_backends/hosted_scope.py": "96d299f7828a08fb5baaa719e72203a8f0fa85d9",
    "tools/__init__.py": "db946d0e2bc62d468804968c074f844b5fa0cbb3",
    "tools/context.py": "c2dc13f0a12946b2cdfcc0045548dfb14aafdba4",
    "tools/registry.py": "cdb33762d9fdf370ddba65d7f7445e7403ab9d7f",
    "tools/arg_validation.py": "d1084f91c1c7c5f24e129d0b8a407d164aa27288",
    "hermes_cli/kanban_workflow.py": "8f3ca6badbe5c01bca98f693e0b084ef3deeaf98"
}


def pinned(root, path):
    with (root / path).open("rb") as stream:
        raw = stream.read(102401)
    sha = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    if sha != PINS[path]:
        raise ValueError("unexpected upstream blob: " + path)
    return raw


def namespace(name):
    runtime = types.ModuleType(name)
    runtime.__path__ = []
    sys.modules[name] = runtime
    return runtime


def activate(name, path, source, package=False):
    runtime = namespace(name)
    if not package:
        del runtime.__path__
    runtime.__file__ = str(path)
    exec(compile(source, str(path), "exec"), runtime.__dict__)
    return runtime


def load_hermes(root):
    # Check every source before executing any. Only reviewed modules are loaded.
    src = {path: pinned(root, path) for path in PINS}

    def load(name, path, package=False):
        return activate(name, root / path, src[path], package=package)

    realm = load("hermes_scope", "hermes_scope.py")
    load("hermes_constants", "hermes_constants.py")
    # Same env export as upstream utils/__init__.py; omit unrelated YAML/files.
    namespace("utils").env_var_enabled = load("utils.env", "utils/env.py").env_var_enabled
    namespace("terminal_backends")
    load("terminal_backends.hosted_scope", "terminal_backends/hosted_scope.py")
    load("tools", "tools/__init__.py", package=True)
    load("tools.context", "tools/context.py")
    native = load("tools.registry", "tools/registry.py")
    load("tools.arg_validation", "tools/arg_validation.py")
    namespace("hermes_cli")
    load("hermes_cli.kanban_workflow", "hermes_cli/kanban_workflow.py")
    return native, realm


def synthetic_capture(conn, *, running=True, changed=("B",)):
    facts = fixture.facts()
    facts["running"] = running
    before = conn.total_changes
    conn.execute("PRAGMA query_only=ON")
    conn.execute("BEGIN")
    try:
        # Exact upstream status vocabulary via the native workflow module.
        return advice.read_m03_pair(
            conn, facts=facts, scope_attested=True, changed=changed,
            project_graph=fixture.m03["project_graph"], impact_fn=fixture.astra["impact"])
    finally:
        if before != conn.total_changes:
            raise AssertionError("M02 must never modify the synthetic board")
        conn.rollback()
        conn.execute("PRAGMA query_only=OFF")


class ExactRegistryTests(unittest.TestCase):
    def setUp(self):
        self.read_count = 0
        self.running = True
        self.changed = ("B",)
        self.profile = "/m02-native-dev-fixture/profile"
        self.root_scope = self.enterContext(realm.push_state(home=self.profile))
        self.conn = self.enterContext(fixture.memory_board())
        self.registry = native.registry
        self.assertIsNone(self.registry.get_entry(advice.NAME))

    def tearDown(self):
        self.assertIsNone(self.registry.get_entry(advice.NAME))
        self.assertIsNone(self.registry.snapshot_registration(advice.NAME))

    def read(self):
        self.read_count += 1
        return synthetic_capture(self.conn, running=self.running, changed=self.changed)

    def bind(self, reader=None):
        return advice.bind_hermes_turn(native, self.read if reader is None else reader)

    def call(self, candidate, scope=None):
        return json.loads(self.registry.dispatch(advice.NAME, {"candidate": candidate}, scope=scope))

    def test_native_dispatch_and_no_entry_after_exit(self):
        with self.bind() as binding:
            slot = native.current_session_tool_scope()
            self.assertEqual(binding.alternatives, (("A", "C"), ("B", "D")))
            defs = self.registry.get_definitions({binding.name})
            self.assertEqual(len(defs), 1)
            schema = defs[0]["function"]["parameters"]
            self.assertEqual(schema["properties"], {"candidate": {
                "type": "string", "enum": ["A", "B", "PARK"]}})
            self.assertFalse(schema["additionalProperties"])
            self.assertIsNone(self.registry.snapshot_registration(advice.NAME))
            raw = self.call("B")
            self.assertEqual(raw["reference"], "B")
            self.assertEqual(raw["subject_sha256"], binding.subject_sha256)
            self.assertEqual(set(raw["reasons"]), {"A", "B"})
            self.assertEqual(raw["verdict"], "MATCH_REFERENCE_ONLY")
            self.assertFalse(raw["execution_authorized"])
            self.assertFalse(raw["promotion"])
            self.assertNotIn("missing_parents", raw)
            self.assertEqual(self.call("A")["verdict"], "BLOCK_MODEL_MISMATCH")
            entry = self.registry.snapshot_registration(advice.NAME, scope=slot)
            self.assertIsNotNone(entry)
        self.assertIsNone(self.registry.snapshot_registration(advice.NAME, scope=slot))
        self.assertIn("Unknown tool", self.call("B")["error"])
        self.assertEqual(json.loads(entry.handler({"candidate": "B"}))["verdict"],
                         "TURN_UNAVAILABLE")

    def test_native_argument_rejection_cannot_read_or_supply_facts(self):
        with self.bind():
            initial_reads = self.read_count
            for extra in ("permitted", "projection", "arguments"):
                raw = json.loads(self.registry.dispatch(
                    advice.NAME, {"candidate": "B", extra: True}))
                self.assertIn("not a parameter", raw["error"])
            for candidate in ("C", "D", None, True, 1, []):
                self.assertEqual(self.call(candidate)["verdict"], "INVALID_TOOL_ARGUMENTS")
            self.assertEqual(self.read_count, initial_reads)

    def test_priority_change_then_same_subject_id_requires_new_turn(self):
        self.changed = ()
        with self.bind():
            self.assertEqual(self.call("A")["status"], "ADVICE")
            self.conn.executemany("UPDATE tasks SET priority=? WHERE id=?", [(1, "C"), (3, "D")])
            self.conn.commit()
            self.assertEqual(self.call("A")["verdict"], "SUBJECT_CHANGED")
            self.assertEqual(self.call("B")["verdict"], "REBIND_REQUIRED")
        with self.bind():
            self.assertEqual(self.call("B")["status"], "ADVICE")

    def test_nested_sessions_and_changed_profile_refuse_old_callback(self):
        with self.bind():
            outer = native.current_session_tool_scope()
            outer_entry = self.registry.snapshot_registration(advice.NAME, scope=outer)
            with self.bind(lambda: synthetic_capture(self.conn, changed=())):
                self.assertNotEqual(native.current_session_tool_scope(), outer)
                self.assertEqual(self.call("A")["status"], "ADVICE")
                self.assertEqual(self.call("B", scope=outer)["verdict"], "TURN_UNAVAILABLE")
            with realm.push_state(home="/m02-native-dev-fixture/different-profile"):
                read_count = self.read_count
                self.assertEqual(self.call("B")["verdict"], "TURN_UNAVAILABLE")
                self.assertEqual(json.loads(outer_entry.handler({"candidate": "B"}))["verdict"],
                                 "TURN_UNAVAILABLE")
                self.assertEqual(self.read_count, read_count)
            self.assertEqual(self.call("B")["status"], "ADVICE")

    def test_hosted_refusal_occurs_before_any_controller_read(self):
        actor = realm.Principal("fixture-owner")
        scope = realm.Scope("synthetic-hosted", "synthetic-agent", actor,
                            owner=actor, can_administer=False)
        with realm.push_state(scope=scope):
            with self.assertRaisesRegex(RuntimeError, "^M02_HOSTED_TOOL_REFUSED$"):
                with self.bind():
                    self.fail("unexpected hosted bind")
        self.assertEqual(self.read_count, 0)
        with self.bind():
            reads = self.read_count
            with realm.push_state(scope=scope):
                self.assertIn("not available to a hosted agent", self.call("B")["error"])
            self.assertEqual(self.read_count, reads)

    def test_no_global_registration_and_collision_does_not_read(self):
        with self.assertRaisesRegex(RuntimeError, "^NATIVE_HERMES_SCOPED_BINDING_REQUIRED$"):
            advice.register(self.registry, self.read)
        schema = {"name": advice.NAME, "parameters": {}}
        self.registry.register(advice.NAME, "other_fixture", schema, lambda _: "{}")
        entry = self.registry.snapshot_registration(advice.NAME)
        try:
            with self.assertRaisesRegex(RuntimeError, "^M02_TOOL_COLLISION_OR_SCOPE_CHANGED$"):
                with self.bind():
                    self.fail("unexpected collision override")
            self.assertIs(self.registry.snapshot_registration(advice.NAME), entry)
            self.assertEqual(self.read_count, 0)
        finally:
            self.registry.restore_registration(advice.NAME, entry, None)

    def test_cleanup_if_body_raises_and_read_error_does_not_echo(self):
        slot = None
        with self.assertRaisesRegex(RuntimeError, "^synthetic error$"):
            with self.bind():
                slot = native.current_session_tool_scope()
                raise RuntimeError("synthetic error")
        self.assertIsNotNone(slot)
        self.assertIsNone(self.registry.snapshot_registration(advice.NAME, scope=slot))

        with self.assertRaisesRegex(ValueError, "^NO_CURRENT_SUBJECT$"):
            def unavailable():
                raise OSError("private controller detail")

            with self.bind(unavailable):
                self.fail("unexpected binding")

    def test_cas_cleanup_preserves_new_entry_and_revokes_old_handle(self):
        newer = None
        slot = None
        try:
            with self.bind():
                slot = native.current_session_tool_scope()
                old = self.registry.snapshot_registration(advice.NAME, scope=slot)
                self.registry.register(advice.NAME, advice.TOOLSET, old.schema,
                                       lambda _: '{"fixture":"newer"}', scope=slot)
                newer = self.registry.snapshot_registration(advice.NAME, scope=slot)
                self.assertIsNot(newer, old)
                data = json.loads(old.handler({"candidate": "B"}))
                self.assertEqual(data["verdict"], "TURN_UNAVAILABLE")
            self.assertIs(self.registry.snapshot_registration(advice.NAME, scope=slot), newer)
            self.assertEqual(json.loads(old.handler({"candidate": "B"}))["verdict"],
                             "TURN_UNAVAILABLE")
        finally:
            if newer is not None:
                self.registry.restore_registration(advice.NAME, newer, None, scope=slot)

    def test_cleanup_race_after_the_precheck_does_not_remove_replacement(self):
        real_restore = self.registry.restore_registration
        captured = {}

        def race_replace(name, current, previous, *, scope=None):
            # Arrange the same-toolset replacement *after* binder's precheck.
            self.registry.register(name, advice.TOOLSET, current.schema,
                                   lambda _: '{"fixture":"newer"}', scope=scope)
            captured["slot"] = scope
            captured["entry"] = self.registry.snapshot_registration(name, scope=scope)
            captured["restored"] = real_restore(name, current, previous, scope=scope)
            return captured["restored"]

        try:
            with patch.object(self.registry, "restore_registration", side_effect=race_replace):
                with self.bind():
                    self.assertEqual(self.call("B")["status"], "ADVICE")
            self.assertIs(captured["restored"], False)
            self.assertIs(self.registry.snapshot_registration(advice.NAME, scope=captured["slot"]),
                          captured["entry"])
        finally:
            if "entry" in captured:
                real_restore(advice.NAME, captured["entry"], None, scope=captured["slot"])

    def test_scope_revocation_during_reader_discards_late_result(self):
        actor = realm.Principal("fixture-owner")
        hosted = realm.Scope("synthetic-hosted", "synthetic-agent", actor,
                             owner=actor, can_administer=False)
        token = None

        def read():
            nonlocal token
            current = self.read()
            if self.read_count == 2:
                token = realm.push_state(scope=hosted)
            return current

        with self.bind(read):
            try:
                result = self.call("B")
                self.assertEqual(result["verdict"], "TURN_UNAVAILABLE")
                self.assertNotIn("reference", result)
            finally:
                if token is not None:
                    token.reset()
            self.assertEqual(self.call("B")["verdict"], "REBIND_REQUIRED")
            self.assertEqual(self.read_count, 2)

    def test_stop_does_not_resume_old_native_handle(self):
        with self.bind():
            self.running = False
            self.assertEqual(self.call("B")["status"], "STOP")
            self.running = True
            self.assertEqual(self.call("B")["verdict"], "REBIND_REQUIRED")
        with self.bind():
            self.assertEqual(self.call("B")["status"], "ADVICE")

    def test_two_simultaneous_consumers_keep_their_own_slots(self):
        barrier = threading.Barrier(2, timeout=4)

        def one(label, changes, candidate):
            with realm.push_state(home=self.profile + "-" + label):
                with fixture.memory_board() as conn:
                    with self.bind(lambda: synthetic_capture(conn, changed=changes)):
                        barrier.wait()
                        return native.current_session_tool_scope(), self.call(candidate)

        with ThreadPoolExecutor(max_workers=2) as pool:
            left = pool.submit(one, "left", ("B",), "B")
            right = pool.submit(one, "right", (), "A")
            slot_a, result_a = left.result(timeout=6)
            slot_b, result_b = right.result(timeout=6)
        self.assertNotEqual(slot_a, slot_b)
        self.assertEqual((result_a["reference"], result_b["reference"]), ("B", "A"))
        self.assertEqual(result_a["verdict"], result_b["verdict"])
        self.assertIsNone(self.registry.snapshot_registration(advice.NAME, scope=slot_a))
        self.assertIsNone(self.registry.snapshot_registration(advice.NAME, scope=slot_b))


def main(argv):
    if len(argv) != 1:
        raise SystemExit(__doc__)
    global native, realm, fixture, advice
    native, realm = load_hermes(Path(argv[0]))
    sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
    import test_m02_mission_advice as fixture
    import m02_mission_advice as advice

    print("M02 / pinned registry DEV /", platform.python_version(), platform.system(),
          platform.machine(), "SQLite", sqlite3.sqlite_version, flush=True)
    print("Hermes commit", UPSTREAM, "verified modules", len(PINS), flush=True)
    tests = unittest.defaultTestLoader.loadTestsFromTestCase(ExactRegistryTests)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(tests)
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
