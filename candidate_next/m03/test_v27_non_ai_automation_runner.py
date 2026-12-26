"""Tests for the V27 M03 non-AI automation runner (PRODUCT:F27).

Nominal dispatch and savings, deterministic idempotency, STOP semantics,
dry-run neutrality, and adversarial refusals (unknown handlers, shell-like
names/keys/payloads, key conflicts, handler failures).

Integration layer: the module is also executed as a real process through its
native CLI (the F27 "NATIVE cron/systemd/CLI" surface), with real task/state/
report files in a scratch directory — cross-process idempotent replay and the
F27 AI-savings evidence are verified from actual runs, not only in-memory.
The scheduler contract is pinned too: exit codes never hide a partial run
(mid-run STOP exits 3), an active STOP outranks corrupt inputs (3, not 2),
and the wiring helpers emit installable crontab/systemd lines from the exact
CLI flags. A structural non-regression suite proves the candidate stays
pure-stdlib, side-effect-free and collision-free for the existing repo.
Zero skipped tests.
"""
import ast
import contextlib
import hashlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import v27_non_ai_automation_runner as runner_module
from v27_non_ai_automation_runner import (
    EXIT_FAILED_STEP,
    EXIT_INPUT_ERROR,
    EXIT_OK,
    EXIT_STOP_ACTIVE,
    STATE_SCHEMA,
    WIRING_SCHEDULES,
    AutomationRunner,
    RunnerError,
    STATUS_BLOCKED,
    STATUS_DRY_RUN,
    STATUS_EXECUTED,
    STATUS_FAILED,
    STATUS_REJECTED,
    STATUS_SKIPPED,
    _exit_code,
    build_argv,
    load_state,
    main,
    render_crontab,
    render_systemd_unit,
    save_state,
    validate_task,
)

RUNNER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "v27_non_ai_automation_runner.py")
# Prefer the approved shared scratch root; fall back to the default temp dir.
_SCRATCH_ROOT = ("/tmp/opencode" if os.path.isdir("/tmp/opencode")
                 else tempfile.gettempdir())


class ScratchTestCase(unittest.TestCase):
    """Base class giving each test a private scratch dir, removed after."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="v27m03-", dir=_SCRATCH_ROOT)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.dir, name)

    def write_json(self, name, obj):
        with open(self.path(name), "w", encoding="utf-8") as handle:
            json.dump(obj, handle)

    def read_json(self, name):
        with open(self.path(name), "r", encoding="utf-8") as handle:
            return json.load(handle)

    def write_raw(self, name, text):
        with open(self.path(name), "w", encoding="utf-8") as handle:
            handle.write(text)

    def read_raw(self, name):
        with open(self.path(name), "r", encoding="utf-8") as handle:
            return handle.read()


def run_cli(args, cwd=None):
    """Invoke the runner as a real subprocess with the harness interpreter."""
    return subprocess.run([sys.executable, RUNNER_PATH] + list(args),
                          capture_output=True, text=True, cwd=cwd)


def nominal_batch():
    """One task per builtin handler, distinct stable idempotency keys."""
    return [
        {"handler": "prune_expired", "idempotency_key": "batch/prune",
         "payload": {"records": [{"id": "a", "expires_at": 10},
                                 {"id": "b", "expires_at": 50}], "now": 20}},
        {"handler": "dedupe_ids", "idempotency_key": "batch/dedupe",
         "payload": {"ids": ["x", "y", "x", "z"]}},
        {"handler": "checksum_manifest", "idempotency_key": "batch/sum",
         "payload": {"entries": ["m1", "m2", "m3"]}},
    ]


def counting_handler(counter, key, ai_cost=1, result=None):
    """Handler factory recording invocations in a shared dict."""

    def handler(payload):
        counter[key] = counter.get(key, 0) + 1
        return dict(result) if result is not None else {"calls": counter[key]}

    return handler


class NominalDispatchTests(unittest.TestCase):
    def setUp(self):
        self.runner = AutomationRunner()

    def test_dispatch_all_builtins_with_savings(self):
        report = self.runner.run([
            {"handler": "prune_expired", "idempotency_key": "k1",
             "payload": {"records": [{"id": "a", "expires_at": 10},
                                     {"id": "b", "expires_at": 50}],
                         "now": 20}},
            {"handler": "dedupe_ids", "idempotency_key": "k2",
             "payload": {"ids": ["x", "y", "x"]}},
            {"handler": "checksum_manifest", "idempotency_key": "k3",
             "payload": {"entries": ["a", "b"]}},
            {"handler": "summarize_counters", "idempotency_key": "k4",
             "payload": {"counters": {"alpha": 2, "beta": 3}}},
        ])
        self.assertEqual(report["counts"][STATUS_EXECUTED], 4)
        self.assertEqual(report["ai_calls_avoided"], 4)
        self.assertEqual(report["total_ai_calls_avoided"], 4)
        results = report["results"]
        self.assertEqual([r["status"] for r in results],
                         [STATUS_EXECUTED] * 4)
        self.assertEqual(results[0]["result"],
                         {"kept": ["b"], "pruned": ["a"], "pruned_count": 1})
        self.assertEqual(results[1]["result"],
                         {"unique_ids": ["x", "y"], "duplicates_removed": 1})
        self.assertEqual(results[3]["result"], {"entries": 2, "total": 5})

    def test_checksum_is_stable_and_canonical(self):
        expected = hashlib.sha256(
            json.dumps(["a", "b"], sort_keys=True,
                       separators=(",", ":")).encode("utf-8")).hexdigest()
        first = AutomationRunner().run([
            {"handler": "checksum_manifest", "idempotency_key": "c1",
             "payload": {"entries": ["a", "b"]}}])
        second = AutomationRunner().run([
            {"handler": "checksum_manifest", "idempotency_key": "c1",
             "payload": {"entries": ["a", "b"]}}])
        self.assertEqual(first["results"][0]["result"]["digest"], expected)
        self.assertEqual(second["results"][0]["result"]["digest"], expected)

    def test_empty_task_list_is_valid_noop(self):
        report = self.runner.run([])
        self.assertEqual(report["results"], [])
        self.assertEqual(report["ai_calls_avoided"], 0)
        self.assertEqual(report["counts"][STATUS_EXECUTED], 0)
        self.assertEqual(self.runner.metrics()["ai_calls_avoided"], 0)

    def test_missing_payload_defaults_to_empty(self):
        report = self.runner.run([
            {"handler": "dedupe_ids", "idempotency_key": "empty-payload"}])
        self.assertEqual(report["counts"][STATUS_EXECUTED], 1)
        self.assertEqual(report["results"][0]["result"],
                         {"unique_ids": [], "duplicates_removed": 0})

    def test_custom_handler_savings_use_declared_cost(self):
        counter = {}
        runner = AutomationRunner(extra_handlers={
            "count_logs": (counting_handler(counter, "logs", 3), 3)})
        report = runner.run([
            {"handler": "count_logs", "idempotency_key": "cust1"}])
        self.assertEqual(report["counts"][STATUS_EXECUTED], 1)
        self.assertEqual(report["ai_calls_avoided"], 3)
        self.assertEqual(counter["logs"], 1)
        self.assertEqual(runner.metrics()["ai_calls_avoided"], 3)

    def test_handler_receives_detached_payload_copy(self):
        seen = {}

        def mutator(payload):
            payload["mutated"] = True
            seen["payload"] = payload
            return {"ok": True}

        runner = AutomationRunner(extra_handlers={"mutator": (mutator, 1)})
        original = {"entries": ["a"]}
        runner.run([{"handler": "mutator", "idempotency_key": "m1",
                     "payload": original}])
        self.assertIn("mutated", seen["payload"])
        self.assertEqual(original, {"entries": ["a"]})


class IdempotencyTests(unittest.TestCase):
    def setUp(self):
        self.counter = {}
        self.runner = AutomationRunner(extra_handlers={
            "count": (counting_handler(self.counter, "n"), 2)})

    def _tasks(self):
        return [{"handler": "count", "idempotency_key": "same-key"}]

    def test_second_run_skips_without_reexecution(self):
        first = self.runner.run(self._tasks())
        second = self.runner.run(self._tasks())
        self.assertEqual(first["counts"][STATUS_EXECUTED], 1)
        self.assertEqual(second["counts"][STATUS_SKIPPED], 1)
        self.assertEqual(second["counts"][STATUS_EXECUTED], 0)
        self.assertEqual(second["ai_calls_avoided"], 0)
        self.assertEqual(self.counter["n"], 1)
        self.assertEqual(self.runner.metrics()["ai_calls_avoided"], 2)

    def test_duplicate_key_inside_same_batch(self):
        report = self.runner.run(self._tasks() + self._tasks())
        self.assertEqual([r["status"] for r in report["results"]],
                         [STATUS_EXECUTED, STATUS_SKIPPED])
        self.assertEqual(report["ai_calls_avoided"], 2)
        self.assertEqual(self.counter["n"], 1)

    def test_skip_is_deterministic_across_reordered_batches(self):
        self.runner.run([
            {"handler": "count", "idempotency_key": "a"},
            {"handler": "count", "idempotency_key": "b"},
        ])
        report = self.runner.run([
            {"handler": "count", "idempotency_key": "b"},
            {"handler": "count", "idempotency_key": "a"},
        ])
        self.assertEqual([r["status"] for r in report["results"]],
                         [STATUS_SKIPPED, STATUS_SKIPPED])
        self.assertEqual(self.counter["n"], 2)

    def test_completed_key_with_different_payload_is_rejected(self):
        self.runner.run([{"handler": "count", "idempotency_key": "k",
                          "payload": {"entries": ["one"]}}])
        report = self.runner.run([{"handler": "count", "idempotency_key": "k",
                                   "payload": {"entries": ["two"]}}])
        self.assertEqual(report["results"][0]["status"], STATUS_REJECTED)
        self.assertEqual(report["results"][0]["error"], "KEY_CONFLICT")
        self.assertEqual(self.counter["n"], 1)  # never executed the conflict
        self.assertEqual(report["ai_calls_avoided"], 0)

    def test_same_key_same_payload_different_order_field_is_same_fingerprint(self):
        self.runner.run([{"handler": "count", "idempotency_key": "k",
                          "payload": {"counters": {"a": 1, "b": 2}}}])
        report = self.runner.run([{"handler": "count", "idempotency_key": "k",
                                   "payload": {"counters": {"b": 2, "a": 1}}}])
        self.assertEqual(report["results"][0]["status"], STATUS_SKIPPED)

    def test_failed_handler_leaves_key_retriable(self):
        def flaky(payload):
            if self.counter.get("boom", 0) == 0:
                self.counter["boom"] = 1
                raise RuntimeError("transient")
            return {"recovered": True}

        runner = AutomationRunner(extra_handlers={"flaky": (flaky, 5)})
        task = [{"handler": "flaky", "idempotency_key": "retry"}]
        first = runner.run(task)
        self.assertEqual(first["results"][0]["status"], STATUS_FAILED)
        self.assertEqual(first["ai_calls_avoided"], 0)
        self.assertEqual(runner.metrics()["ai_calls_avoided"], 0)
        self.assertEqual(runner.metrics()["completed_keys"], 0)
        second = runner.run(task)
        self.assertEqual(second["results"][0]["status"], STATUS_EXECUTED)
        self.assertEqual(second["ai_calls_avoided"], 5)


class StopTests(unittest.TestCase):
    def setUp(self):
        self.counter = {}
        self.runner = AutomationRunner()

    def _counting_runner(self, ai_cost=1):
        self.runner = AutomationRunner(extra_handlers={
            "count": (counting_handler(self.counter, "n", ai_cost), ai_cost)})
        return self.runner

    def test_run_attempt_while_stopped_is_refused(self):
        runner = self._counting_runner(4)
        runner.request_stop()
        with self.assertRaises(RunnerError) as ctx:
            runner.run([{"handler": "count", "idempotency_key": "s1"}])
        self.assertEqual(ctx.exception.code, "STOP_ACTIVE")
        self.assertEqual(self.counter.get("n", 0), 0)
        self.assertEqual(runner.metrics()["ai_calls_avoided"], 0)

    def test_dry_run_attempt_while_stopped_is_also_refused(self):
        runner = self._counting_runner()
        runner.request_stop()
        with self.assertRaises(RunnerError) as ctx:
            runner.run([{"handler": "count", "idempotency_key": "s1"}],
                       dry_run=True)
        self.assertEqual(ctx.exception.code, "STOP_ACTIVE")
        self.assertEqual(runner.metrics()["completed_keys"], 0)

    def test_repeated_run_attempts_stay_refused(self):
        runner = self._counting_runner()
        runner.request_stop()
        for _ in range(3):
            with self.assertRaises(RunnerError):
                runner.run([{"handler": "count", "idempotency_key": "s1"}])
        self.assertEqual(self.counter.get("n", 0), 0)

    def test_stop_mid_run_blocks_every_remaining_step(self):
        holder = {}

        def stopper(payload):
            holder["runner"].request_stop()
            return {"ok": True}

        runner = AutomationRunner(extra_handlers={
            "stopper": (stopper, 1),
            "count": (counting_handler(self.counter, "n", 2), 2),
        })
        holder["runner"] = runner
        report = runner.run([
            {"handler": "stopper", "idempotency_key": "z1"},
            {"handler": "count", "idempotency_key": "z2"},
            {"handler": "count", "idempotency_key": "z3"},
        ])
        self.assertEqual([r["status"] for r in report["results"]],
                         [STATUS_EXECUTED, STATUS_BLOCKED, STATUS_BLOCKED])
        self.assertEqual(report["results"][1]["error"], "STOP_ACTIVE")
        self.assertEqual(self.counter.get("n", 0), 0)
        self.assertEqual(report["ai_calls_avoided"], 1)  # only the stopper
        self.assertTrue(report["stopped"])

    def test_resume_after_reset_stop_skips_completed(self):
        runner = self._counting_runner(2)
        runner.run([{"handler": "count", "idempotency_key": "done"}])
        runner.request_stop()
        with self.assertRaises(RunnerError):
            runner.run([{"handler": "count", "idempotency_key": "fresh"}])
        runner.reset_stop()
        report = runner.run([
            {"handler": "count", "idempotency_key": "done"},
            {"handler": "count", "idempotency_key": "fresh"},
        ])
        self.assertEqual([r["status"] for r in report["results"]],
                         [STATUS_SKIPPED, STATUS_EXECUTED])
        self.assertEqual(self.counter["n"], 2)


class DryRunTests(unittest.TestCase):
    def setUp(self):
        self.counter = {}
        self.runner = AutomationRunner(extra_handlers={
            "count": (counting_handler(self.counter, "n", 3), 3)})

    def test_dry_run_executes_nothing_and_records_no_savings(self):
        report = self.runner.run(
            [{"handler": "count", "idempotency_key": "d1"}], dry_run=True)
        self.assertEqual(report["counts"][STATUS_DRY_RUN], 1)
        self.assertEqual(report["counts"][STATUS_EXECUTED], 0)
        self.assertEqual(report["ai_calls_avoided"], 0)
        self.assertEqual(self.runner.metrics()["ai_calls_avoided"], 0)
        self.assertEqual(self.runner.metrics()["completed_keys"], 0)
        self.assertEqual(self.counter.get("n", 0), 0)
        self.assertIsNone(report["results"][0]["result"])

    def test_dry_run_does_not_complete_keys(self):
        task = [{"handler": "count", "idempotency_key": "d2"}]
        self.runner.run(task, dry_run=True)
        report = self.runner.run(task)
        self.assertEqual(report["results"][0]["status"], STATUS_EXECUTED)
        self.assertEqual(self.runner.metrics()["ai_calls_avoided"], 3)

    def test_dry_run_still_skips_completed_keys_without_savings(self):
        task = [{"handler": "count", "idempotency_key": "d3"}]
        self.runner.run(task)
        self.counter["n"] = 0
        report = self.runner.run(task, dry_run=True)
        self.assertEqual(report["results"][0]["status"], STATUS_SKIPPED)
        self.assertEqual(report["ai_calls_avoided"], 0)
        self.assertEqual(self.counter["n"], 0)


class RejectionTests(unittest.TestCase):
    def setUp(self):
        self.counter = {}
        self.runner = AutomationRunner(extra_handlers={
            "count": (counting_handler(self.counter, "n"), 1)})

    def _reject(self, task, code):
        report = self.runner.run([task])
        self.assertEqual(report["results"][0]["status"], STATUS_REJECTED,
                         "expected rejection for %r" % (task,))
        self.assertEqual(report["results"][0]["error"], code)
        self.assertEqual(report["ai_calls_avoided"], 0)
        self.assertEqual(self.counter.get("n", 0), 0)

    def test_unknown_handler_name_is_rejected(self):
        self._reject({"handler": "defrost_freezer", "idempotency_key": "u1"},
                     "HANDLER_UNKNOWN")

    def test_shell_like_handler_name_is_rejected(self):
        for name in ("cleanup; rm -rf /", "run && curl http://x",
                     "drop `whoami`", "job\nreboot", "send > /dev/tcp/x/1"):
            self._reject({"handler": name, "idempotency_key": "sl1"},
                         "HANDLER_SHELL_LIKE")

    def test_malformed_handler_name_is_rejected(self):
        for name in ("Cleanup", "9lives", "bad-name", ""):
            self._reject({"handler": name, "idempotency_key": "mn1"},
                         "HANDLER_INVALID_NAME")

    def test_non_string_handler_is_invalid_task(self):
        self._reject({"handler": 42, "idempotency_key": "t1"}, "TASK_INVALID")
        self._reject({"idempotency_key": "t2"}, "TASK_INVALID")
        self._reject("not-a-dict", "TASK_INVALID")
        self._reject(None, "TASK_INVALID")

    def test_shell_like_idempotency_key_is_rejected(self):
        self._reject({"handler": "count", "idempotency_key": "k; rm -rf /"},
                     "KEY_SHELL_LIKE")
        self._reject({"handler": "count", "idempotency_key": "step one"},
                     "KEY_SHELL_LIKE")

    def test_malformed_idempotency_key_is_rejected(self):
        for key in ("", 123, "_leading", "x" * 129, "kéy-unicode"):
            self._reject({"handler": "count", "idempotency_key": key},
                         "KEY_INVALID")

    def test_shell_like_payload_value_is_rejected(self):
        self._reject({"handler": "checksum_manifest",
                      "idempotency_key": "p1",
                      "payload": {"entries": ["a; rm -rf /"]}},
                     "PAYLOAD_SHELL_LIKE")
        self._reject({"handler": "checksum_manifest",
                      "idempotency_key": "p2",
                      "payload": {"entries": [["$(curl http://x)"]]}},
                     "PAYLOAD_SHELL_LIKE")

    def test_shell_named_payload_key_is_rejected(self):
        self._reject({"handler": "summarize_counters",
                      "idempotency_key": "p3",
                      "payload": {"counters": {"rm -rf": 1}}},
                     "PAYLOAD_INVALID")

    def test_non_dict_payload_is_rejected(self):
        self._reject({"handler": "count", "idempotency_key": "p4",
                      "payload": "rm -rf /"}, "PAYLOAD_INVALID")
        self._reject({"handler": "count", "idempotency_key": "p5",
                      "payload": None}, "PAYLOAD_INVALID")
        self._reject({"handler": "count", "idempotency_key": "p6",
                      "payload": ["exec"]}, "PAYLOAD_INVALID")

    def test_unsupported_payload_types_are_rejected(self):
        for bad in (b"bytes", {1, 2}, lambda: None, object()):
            self._reject({"handler": "count", "idempotency_key": "t7",
                          "payload": {"entries": [bad]}}, "PAYLOAD_INVALID")

    def test_non_finite_float_payload_is_rejected(self):
        self._reject({"handler": "count", "idempotency_key": "t8",
                      "payload": {"entries": [float("nan"), 1]}},
                     "PAYLOAD_INVALID")

    def test_rejected_tasks_do_not_stop_the_batch(self):
        report = self.runner.run([
            {"handler": "nope", "idempotency_key": "r1"},
            {"handler": "count", "idempotency_key": "r2"},
        ])
        self.assertEqual([r["status"] for r in report["results"]],
                         [STATUS_REJECTED, STATUS_EXECUTED])
        self.assertEqual(report["ai_calls_avoided"], 1)

    def test_whole_run_argument_errors(self):
        with self.assertRaises(RunnerError) as ctx:
            self.runner.run("not-a-list")
        self.assertEqual(ctx.exception.code, "TASKS_INVALID")
        with self.assertRaises(RunnerError) as ctx:
            self.runner.run([], dry_run=1)
        self.assertEqual(ctx.exception.code, "DRY_RUN_INVALID")


class HandlerFailureTests(unittest.TestCase):
    def setUp(self):
        self.runner = AutomationRunner()

    def _fail_with(self, func, key):
        runner = AutomationRunner(extra_handlers={"bad": (func, 4)})
        report = runner.run([{"handler": "bad", "idempotency_key": key}])
        self.assertEqual(report["results"][0]["status"], STATUS_FAILED)
        self.assertEqual(report["results"][0]["error"], "HANDLER_ERROR")
        self.assertEqual(report["ai_calls_avoided"], 0)
        self.assertEqual(runner.metrics()["ai_calls_avoided"], 0)
        self.assertEqual(runner.metrics()["completed_keys"], 0)
        return report

    def test_raising_handler_fails_without_savings(self):
        def boom(payload):
            raise ValueError("bad input")

        report = self._fail_with(boom, "f1")
        self.assertEqual(report["results"][0]["detail"], "ValueError")

    def test_non_dict_result_fails_without_savings(self):
        report = self._fail_with(lambda payload: "not-a-dict", "f2")
        self.assertEqual(report["results"][0]["detail"], "TypeError")

    def test_non_json_result_fails_without_savings(self):
        report = self._fail_with(
            lambda payload: {"obj": object()}, "f3")
        self.assertEqual(report["results"][0]["detail"], "TypeError")

    def test_builtin_semantic_error_fails_cleanly(self):
        report = self.runner.run([
            {"handler": "prune_expired", "idempotency_key": "f4",
             "payload": {"records": [{"id": "a"}], "now": 5}}])
        self.assertEqual(report["results"][0]["status"], STATUS_FAILED)
        self.assertEqual(report["ai_calls_avoided"], 0)


class RegistryGuardTests(unittest.TestCase):
    def test_cannot_shadow_builtin_handler(self):
        with self.assertRaises(RunnerError) as ctx:
            AutomationRunner(extra_handlers={
                "prune_expired": (lambda payload: {}, 1)})
        self.assertEqual(ctx.exception.code, "HANDLER_DUPLICATE")

    def test_bad_handler_name_is_refused(self):
        for name in ("Bad-Name", "9bad", "a b", ""):
            with self.assertRaises(RunnerError) as ctx:
                AutomationRunner(extra_handlers={name: (lambda p: {}, 1)})
            self.assertEqual(ctx.exception.code, "HANDLER_NAME_INVALID")

    def test_non_callable_handler_is_refused(self):
        with self.assertRaises(RunnerError) as ctx:
            AutomationRunner(extra_handlers={"ok_name": ("not-callable", 1)})
        self.assertEqual(ctx.exception.code, "HANDLER_NOT_CALLABLE")

    def test_invalid_ai_cost_is_refused(self):
        for cost in (0, -1, 1001, "2", 1.5, True):
            with self.assertRaises(RunnerError) as ctx:
                AutomationRunner(extra_handlers={"ok_name": (
                    lambda payload: {}, cost)})
            self.assertEqual(ctx.exception.code, "AI_COST_INVALID")

    def test_bad_extra_handlers_container_is_refused(self):
        with self.assertRaises(RunnerError) as ctx:
            AutomationRunner(extra_handlers=[("a", 1)])
        self.assertEqual(ctx.exception.code, "EXTRA_HANDLERS_INVALID")

    def test_allowed_handlers_exposes_registry(self):
        runner = AutomationRunner()
        self.assertEqual(runner.allowed_handlers,
                         frozenset({"prune_expired", "dedupe_ids",
                                    "checksum_manifest", "summarize_counters"}))


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.runner = AutomationRunner()

    def _run_checksum(self, key, entries):
        return self.runner.run([
            {"handler": "checksum_manifest", "idempotency_key": key,
             "payload": {"entries": entries}}])

    def test_max_length_key_and_string_are_accepted(self):
        report = self._run_checksum("k" * 128, ["x" * 4096])
        self.assertEqual(report["results"][0]["status"], STATUS_EXECUTED)

    def test_oversized_string_is_rejected(self):
        report = self._run_checksum("over", ["x" * 4097])
        self.assertEqual(report["results"][0]["status"], STATUS_REJECTED)
        self.assertEqual(report["results"][0]["error"], "PAYLOAD_INVALID")

    def test_nesting_depth_boundary(self):
        def nest(levels):
            value = "leaf"
            for _ in range(levels):
                value = [value]
            return value

        # payload=1, entries=2, element=3 ... a 5-level list puts its leaf
        # exactly at depth 8 (accepted); 6 levels reach depth 9 (refused).
        self.assertEqual(self._run_checksum("d5", [nest(5)])["results"][0]["status"],
                         STATUS_EXECUTED)
        report = self._run_checksum("d6", [nest(6)])
        self.assertEqual(report["results"][0]["status"], STATUS_REJECTED)
        self.assertEqual(report["results"][0]["error"], "PAYLOAD_INVALID")

    def test_tuples_are_normalized_and_fingerprint_stable(self):
        first = self.runner.run([
            {"handler": "checksum_manifest", "idempotency_key": "tp",
             "payload": {"entries": ("a", "b")}}])
        second = self.runner.run([
            {"handler": "checksum_manifest", "idempotency_key": "tp",
             "payload": {"entries": ["a", "b"]}}])
        self.assertEqual(first["results"][0]["status"], STATUS_EXECUTED)
        self.assertEqual(second["results"][0]["status"], STATUS_SKIPPED)

    def test_negative_and_zero_ints_are_accepted(self):
        report = self.runner.run([
            {"handler": "summarize_counters", "idempotency_key": "neg",
             "payload": {"counters": {"a": -5, "b": 5, "c": 0}}}])
        self.assertEqual(report["results"][0]["result"],
                         {"entries": 3, "total": 0})

    def test_validate_task_exported_contract(self):
        good, code = validate_task({"handler": "dedupe_ids",
                                    "idempotency_key": "v1"})
        self.assertIsNone(code)
        self.assertEqual(good["payload"], {})
        bad, code = validate_task({"handler": "dedupe; x",
                                   "idempotency_key": "v2"})
        self.assertIsNone(bad)
        self.assertEqual(code, "HANDLER_SHELL_LIKE")


class AccountingLedgerTests(unittest.TestCase):
    def test_cumulative_metrics_mix_all_outcomes(self):
        counter = {}
        holder = {}

        def stopper(payload):
            holder["runner"].request_stop()
            return {"ok": True}

        runner = AutomationRunner(extra_handlers={
            "count": (counting_handler(counter, "n", 2), 2),
            "stopper": (stopper, 1),
            "boom": (lambda payload: (_ for _ in ()).throw(
                RuntimeError("nope")), 5),
        })
        holder["runner"] = runner
        runner.run([{"handler": "count", "idempotency_key": "m1"}])       # +2
        runner.run([{"handler": "count", "idempotency_key": "m1"}])       # skip
        runner.run([{"handler": "boom", "idempotency_key": "m2"}])        # fail
        runner.run([{"handler": "count", "idempotency_key": "m3"}],
                   dry_run=True)                                          # dry
        runner.run([{"handler": "ghost", "idempotency_key": "m4"}])       # rej
        runner.reset_stop() if runner.stopped else None
        report = runner.run([
            {"handler": "stopper", "idempotency_key": "m5"},
            {"handler": "count", "idempotency_key": "m6"},
        ])
        self.assertEqual(report["counts"][STATUS_BLOCKED], 1)
        metrics = runner.metrics()
        self.assertEqual(metrics["counts"][STATUS_EXECUTED], 2)
        self.assertEqual(metrics["counts"][STATUS_SKIPPED], 1)
        self.assertEqual(metrics["counts"][STATUS_FAILED], 1)
        self.assertEqual(metrics["counts"][STATUS_DRY_RUN], 1)
        self.assertEqual(metrics["counts"][STATUS_REJECTED], 1)
        self.assertEqual(metrics["counts"][STATUS_BLOCKED], 1)
        # savings only from two real successes: 2 + 1 (stopper)
        self.assertEqual(metrics["ai_calls_avoided"], 3)
        self.assertEqual(metrics["completed_keys"], 2)


class StopCheckHookTests(unittest.TestCase):
    """External STOP flag (polled before every step) blocks remaining work."""

    def setUp(self):
        self.counter = {}
        self.runner = AutomationRunner(extra_handlers={
            "count": (counting_handler(self.counter, "n", 2), 2)})

    def _tasks(self):
        return [{"handler": "count", "idempotency_key": "h%d" % i}
                for i in range(3)]

    def test_hook_true_from_start_blocks_every_step_before_execution(self):
        report = self.runner.run(self._tasks(), stop_check=lambda: True)
        self.assertEqual([r["status"] for r in report["results"]],
                         [STATUS_BLOCKED] * 3)
        self.assertEqual(self.counter.get("n", 0), 0)
        self.assertEqual(report["ai_calls_avoided"], 0)
        self.assertTrue(report["stopped"])
        self.assertEqual(self.runner.metrics()["completed_keys"], 0)

    def test_hook_flipping_mid_run_blocks_only_remaining_steps(self):
        polls = []

        def flag():
            polls.append(1)
            return len(polls) >= 2  # flag appears after the first step ran

        report = self.runner.run(self._tasks(), stop_check=flag)
        self.assertEqual([r["status"] for r in report["results"]],
                         [STATUS_EXECUTED, STATUS_BLOCKED, STATUS_BLOCKED])
        self.assertEqual(self.counter["n"], 1)  # only the first step executed
        self.assertEqual(report["ai_calls_avoided"], 2)

    def test_non_callable_stop_check_is_refused(self):
        with self.assertRaises(RunnerError) as ctx:
            self.runner.run(self._tasks(), stop_check="yes")
        self.assertEqual(ctx.exception.code, "STOP_CHECK_INVALID")
        self.assertEqual(self.counter.get("n", 0), 0)


class StatePersistenceTests(ScratchTestCase):
    """The idempotency ledger survives across separate runner instances."""

    def _executed_runner(self):
        runner = AutomationRunner()
        runner.run(nominal_batch())
        return runner

    def test_export_state_shape(self):
        state = self._executed_runner().export_state()
        self.assertEqual(state["schema"], STATE_SCHEMA)
        self.assertEqual(len(state["completed"]), 3)
        self.assertEqual(state["ai_calls_avoided_total"], 3)
        self.assertEqual(state["runs_completed"], 1)

    def test_load_missing_file_returns_initial_state(self):
        state = load_state(self.path("never-written.json"))
        self.assertEqual(state, {"schema": STATE_SCHEMA, "completed": {},
                                 "ai_calls_avoided_total": 0,
                                 "runs_completed": 0})

    def test_state_roundtrip_preserves_ledger(self):
        exported = self._executed_runner().export_state()
        save_state(self.path("state.json"), exported)
        self.assertEqual(load_state(self.path("state.json")), exported)

    def test_resume_in_new_runner_skips_completed_and_keeps_totals(self):
        save_state(self.path("state.json"),
                   self._executed_runner().export_state())
        resumed = AutomationRunner(state=load_state(self.path("state.json")))
        report = resumed.run(nominal_batch() + [
            {"handler": "summarize_counters", "idempotency_key": "batch/new",
             "payload": {"counters": {"a": 1}}}])
        self.assertEqual([r["status"] for r in report["results"]],
                         [STATUS_SKIPPED] * 3 + [STATUS_EXECUTED])
        self.assertEqual(report["ai_calls_avoided"], 1)  # only the new task
        self.assertEqual(report["total_ai_calls_avoided"], 4)
        # Ledger is cumulative: the seeded run plus this resumed run.
        self.assertEqual(resumed.metrics()["runs_completed"], 2)

    def test_save_state_is_atomic_and_leaves_no_temp_residue(self):
        save_state(self.path("state.json"), self._executed_runner().export_state())
        self.assertEqual(os.listdir(self.dir), ["state.json"])

    def test_corrupt_states_are_refused_never_written(self):
        bad_states = (
            "not-a-dict",
            {"schema": "wrong/schema/1", "completed": {},
             "ai_calls_avoided_total": 0, "runs_completed": 0},
            {"schema": STATE_SCHEMA, "completed": {"k": "not-hex"},
             "ai_calls_avoided_total": 0, "runs_completed": 0},
            {"schema": STATE_SCHEMA, "completed": {},
             "ai_calls_avoided_total": -1, "runs_completed": 0},
            {"schema": STATE_SCHEMA, "completed": {"bad key": "0" * 64},
             "ai_calls_avoided_total": 0, "runs_completed": 0},
        )
        for bad in bad_states:
            with self.assertRaises(RunnerError) as ctx:
                save_state(self.path("state.json"), bad)
            self.assertEqual(ctx.exception.code, "STATE_INVALID")
            with self.assertRaises(RunnerError) as ctx:
                AutomationRunner(state=bad)
            self.assertEqual(ctx.exception.code, "STATE_INVALID")
        self.assertEqual(os.listdir(self.dir), [])  # nothing partially written


class CliEndToEndTests(ScratchTestCase):
    """Real integrated execution: the runner launched as a CLI subprocess.

    This is the F27 proof in operating conditions: cron/systemd/pipelines
    invoke the module as a process over JSON files; idempotent replay and the
    AI-savings evidence are read back from the produced state and report.
    """

    def setUp(self):
        super().setUp()
        self.write_json("tasks.json", nominal_batch())
        self.base_args = ["--tasks", self.path("tasks.json"),
                          "--state", self.path("state.json")]

    def _report(self, args, expected_rc):
        proc = run_cli(args, cwd=self.dir)
        self.assertEqual(proc.returncode, expected_rc,
                         "stderr was %r" % proc.stderr)
        return proc, json.loads(proc.stdout)

    def test_real_run_executes_batch_writes_report_and_state(self):
        proc, report = self._report(
            self.base_args + ["--report", self.path("report.json")], 0)
        self.assertEqual(report["counts"][STATUS_EXECUTED], 3)
        self.assertEqual(report["ai_calls_avoided"], 3)
        self.assertEqual(report["results"][0]["result"],
                         {"kept": ["b"], "pruned": ["a"], "pruned_count": 1})
        self.assertEqual(self.read_json("report.json"), report)
        state = self.read_json("state.json")
        self.assertEqual(len(state["completed"]), 3)
        self.assertEqual(state["ai_calls_avoided_total"], 3)
        self.assertEqual(state["runs_completed"], 1)
        # Only the caller-designated files were created, in the scratch dir.
        self.assertEqual(sorted(os.listdir(self.dir)),
                         ["report.json", "state.json", "tasks.json"])

    def test_cross_process_replay_is_idempotent_with_zero_new_savings(self):
        first_proc, first = self._report(self.base_args, 0)
        second_proc, second = self._report(self.base_args, 0)
        self.assertEqual(second["counts"][STATUS_EXECUTED], 0)
        self.assertEqual(second["counts"][STATUS_SKIPPED], 3)
        self.assertEqual(second["ai_calls_avoided"], 0)
        # F27 evidence: savings booked exactly once, across two real runs.
        self.assertEqual(first["ai_calls_avoided"], 3)
        self.assertEqual(second["total_ai_calls_avoided"], 3)
        state = self.read_json("state.json")
        self.assertEqual(state["ai_calls_avoided_total"], 3)
        self.assertEqual(state["runs_completed"], 2)

    def test_dry_run_executes_nothing_and_never_creates_state(self):
        _, report = self._report(self.base_args + ["--dry-run"], 0)
        self.assertEqual(report["counts"][STATUS_DRY_RUN], 3)
        self.assertEqual(report["ai_calls_avoided"], 0)
        self.assertFalse(os.path.exists(self.path("state.json")))
        # The planned batch is still fully executable afterwards.
        _, real = self._report(self.base_args, 0)
        self.assertEqual(real["counts"][STATUS_EXECUTED], 3)

    def test_stop_flag_file_refuses_the_whole_run(self):
        self.write_raw("STOP", "")
        proc = run_cli(self.base_args + ["--stop-file", self.path("STOP")],
                       cwd=self.dir)
        self.assertEqual(proc.returncode, 3)
        self.assertEqual(proc.stderr.strip(), "STOP_ACTIVE")
        self.assertEqual(proc.stdout, "")
        self.assertFalse(os.path.exists(self.path("state.json")))

    def test_unknown_handler_is_rejected_and_never_executed(self):
        self.write_json("tasks.json", nominal_batch() + [
            {"handler": "curl | sh", "idempotency_key": "evil-1"}])
        _, report = self._report(self.base_args, 0)
        self.assertEqual(report["results"][-1]["status"], STATUS_REJECTED)
        self.assertEqual(report["results"][-1]["error"], "HANDLER_SHELL_LIKE")
        self.assertEqual(report["counts"][STATUS_EXECUTED], 3)
        self.assertEqual(report["ai_calls_avoided"], 3)

    def test_shell_like_payload_is_rejected_without_execution(self):
        self.write_json("tasks.json", [
            {"handler": "checksum_manifest", "idempotency_key": "evil-2",
             "payload": {"entries": ["ok", "a; rm -rf /"]}}])
        _, report = self._report(self.base_args, 0)
        self.assertEqual(report["results"][0]["status"], STATUS_REJECTED)
        self.assertEqual(report["results"][0]["error"], "PAYLOAD_SHELL_LIKE")
        self.assertEqual(report["ai_calls_avoided"], 0)
        self.assertEqual(self.read_json("state.json")["completed"], {})

    def test_malformed_and_missing_task_files_exit_2(self):
        self.write_raw("bad.json", "{not json")
        proc = run_cli(["--tasks", self.path("bad.json")], cwd=self.dir)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stderr.strip(), "TASKS_FILE_INVALID")
        proc = run_cli(["--tasks", self.path("absent.json")], cwd=self.dir)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stderr.strip(), "TASKS_FILE_INVALID")

    def test_failed_step_exits_1_and_replay_retries_only_the_failure(self):
        self.write_json("tasks.json", [
            {"handler": "dedupe_ids", "idempotency_key": "ok-1",
             "payload": {"ids": ["a", "a"]}},
            {"handler": "prune_expired", "idempotency_key": "bad-1",
             "payload": {"records": [{"id": "a", "expires_at": 1}]}}])
        proc, report = self._report(self.base_args, 1)
        self.assertEqual(report["counts"][STATUS_EXECUTED], 1)
        self.assertEqual(report["counts"][STATUS_FAILED], 1)
        self.assertEqual(report["ai_calls_avoided"], 1)
        # Replay: the success is skipped, only the failed key runs again.
        proc, replay = self._report(self.base_args, 1)
        self.assertEqual([r["status"] for r in replay["results"]],
                         [STATUS_SKIPPED, STATUS_FAILED])
        self.assertEqual(replay["ai_calls_avoided"], 0)
        self.assertEqual(replay["total_ai_calls_avoided"], 1)
        state = self.read_json("state.json")
        self.assertEqual(list(state["completed"]), ["ok-1"])

    def test_corrupt_state_is_refused_before_any_execution(self):
        self.write_raw("state.json", "{corrupt")
        proc = run_cli(self.base_args, cwd=self.dir)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stderr.strip(), "STATE_UNREADABLE")


class ExitCodeMappingTests(unittest.TestCase):
    """Pure contract behind the CLI exit codes: a partial run is never 0."""

    @staticmethod
    def _report(blocked=0, failed=0):
        return {"counts": {STATUS_BLOCKED: blocked, STATUS_FAILED: failed}}

    def test_clean_run_exits_0(self):
        self.assertEqual(_exit_code(self._report()), EXIT_OK)

    def test_failed_step_exits_1(self):
        self.assertEqual(_exit_code(self._report(failed=1)), EXIT_FAILED_STEP)

    def test_blocked_steps_exit_3_never_0(self):
        # Regression: STOP tripped mid-run used to exit 0 and could mask a
        # partial run from cron/systemd.
        self.assertEqual(_exit_code(self._report(blocked=1)),
                         EXIT_STOP_ACTIVE)

    def test_stop_precedence_over_failed(self):
        self.assertEqual(_exit_code(self._report(blocked=2, failed=1)),
                         EXIT_STOP_ACTIVE)


class CliStopPrecedenceTests(ScratchTestCase):
    """STOP always answers rc=3: at start it outranks corrupt inputs, and a
    mid-run STOP exits 3 with a persisted partial ledger."""

    def setUp(self):
        super().setUp()
        self.write_json("tasks.json", nominal_batch())
        self.base_args = ["--tasks", self.path("tasks.json"),
                          "--state", self.path("state.json")]

    def _inproc(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = main(args)
        return rc, out.getvalue(), err.getvalue()

    @staticmethod
    def _flip_factory():
        """Stop predicate that turns true on its second poll (deterministic)."""
        polls = []

        def factory(path):
            def check():
                polls.append(1)
                return len(polls) >= 2
            return check
        return factory

    def test_corrupt_state_with_active_stop_reports_stop_not_io_error(self):
        # Regression: corrupt state + STOP used to exit 2 (STATE_UNREADABLE).
        self.write_raw("state.json", "{corrupt")
        self.write_raw("STOP", "")
        proc = run_cli(self.base_args + ["--stop-file", self.path("STOP")],
                       cwd=self.dir)
        self.assertEqual(proc.returncode, EXIT_STOP_ACTIVE)
        self.assertEqual(proc.stderr.strip(), "STOP_ACTIVE")
        self.assertEqual(proc.stdout, "")
        # STOP refuses before any input is touched: corrupt files untouched.
        self.assertEqual(self.read_raw("state.json"), "{corrupt")

    def test_unreadable_tasks_with_active_stop_reports_stop_first(self):
        self.write_raw("tasks.json", "{not json")
        self.write_raw("STOP", "")
        proc = run_cli(["--tasks", self.path("tasks.json"),
                        "--stop-file", self.path("STOP")], cwd=self.dir)
        self.assertEqual(proc.returncode, EXIT_STOP_ACTIVE)
        self.assertEqual(proc.stderr.strip(), "STOP_ACTIVE")

    def test_mid_run_stop_exits_3_and_persists_partial_ledger(self):
        with mock.patch.object(runner_module, "_stop_flag_predicate",
                               self._flip_factory()):
            rc, out, err = self._inproc(
                self.base_args + ["--report", self.path("report.json"),
                                  "--stop-file", self.path("STOP")])
        self.assertEqual(rc, EXIT_STOP_ACTIVE, "stderr was %r" % err)
        report = json.loads(out)
        self.assertEqual([r["status"] for r in report["results"]],
                         [STATUS_EXECUTED, STATUS_BLOCKED, STATUS_BLOCKED])
        self.assertEqual(report["ai_calls_avoided"], 1)
        self.assertTrue(report["stopped"])
        self.assertEqual(self.read_json("report.json"), report)
        state = self.read_json("state.json")
        self.assertEqual(list(state["completed"]), ["batch/prune"])
        self.assertEqual(state["ai_calls_avoided_total"], 1)
        self.assertEqual(state["runs_completed"], 1)
        # Replay (STOP flag file never created) resumes idempotently from the
        # partial ledger and completes the batch cleanly at rc=0.
        proc, replay = None, None
        proc = run_cli(self.base_args, cwd=self.dir)
        self.assertEqual(proc.returncode, EXIT_OK, "stderr %r" % proc.stderr)
        replay = json.loads(proc.stdout)
        self.assertEqual([r["status"] for r in replay["results"]],
                         [STATUS_SKIPPED, STATUS_EXECUTED, STATUS_EXECUTED])
        self.assertEqual(replay["ai_calls_avoided"], 2)
        self.assertEqual(replay["total_ai_calls_avoided"], 3)

    def test_mid_run_stop_dry_run_never_writes_state(self):
        with mock.patch.object(runner_module, "_stop_flag_predicate",
                               self._flip_factory()):
            rc, out, err = self._inproc(
                self.base_args + ["--dry-run",
                                  "--stop-file", self.path("STOP")])
        self.assertEqual(rc, EXIT_STOP_ACTIVE, "stderr was %r" % err)
        report = json.loads(out)
        self.assertEqual(report["counts"][STATUS_DRY_RUN], 1)
        self.assertEqual(report["counts"][STATUS_BLOCKED], 2)
        self.assertEqual(report["ai_calls_avoided"], 0)
        self.assertFalse(os.path.exists(self.path("state.json")))

    def test_failed_step_then_stop_still_exits_3(self):
        # STOP precedence over a failed step: an interrupted run reports 3.
        self.write_json("tasks.json", [
            {"handler": "prune_expired", "idempotency_key": "p-fail",
             "payload": {"records": [{"id": "a", "expires_at": 1}]}},
            {"handler": "dedupe_ids", "idempotency_key": "p-ok",
             "payload": {"ids": ["a", "a"]}},
            {"handler": "checksum_manifest", "idempotency_key": "p-next",
             "payload": {"entries": ["z"]}},
        ])
        with mock.patch.object(runner_module, "_stop_flag_predicate",
                               self._flip_factory()):
            rc, out, err = self._inproc(
                self.base_args + ["--stop-file", self.path("STOP")])
        self.assertEqual(rc, EXIT_STOP_ACTIVE, "stderr was %r" % err)
        report = json.loads(out)
        self.assertEqual([r["status"] for r in report["results"]],
                         [STATUS_FAILED, STATUS_BLOCKED, STATUS_BLOCKED])
        self.assertEqual(report["ai_calls_avoided"], 0)
        self.assertEqual(self.read_json("state.json")["completed"], {})

    def test_missing_tasks_argument_exits_2(self):
        proc = run_cli([], cwd=self.dir)
        self.assertEqual(proc.returncode, EXIT_INPUT_ERROR)
        self.assertIn("--tasks is required", proc.stderr)


class WiringHelperTests(unittest.TestCase):
    """build_argv / render_crontab / render_systemd_unit pure contract."""

    def test_build_argv_contains_exact_flags_in_order(self):
        argv = build_argv("/srv/tasks.json", "/srv/state.json",
                          report="/srv/report.json", stop_file="/srv/STOP",
                          dry_run=True, python="/usr/bin/python3")
        self.assertEqual(argv, [
            "/usr/bin/python3", RUNNER_PATH,
            "--tasks", "/srv/tasks.json", "--state", "/srv/state.json",
            "--report", "/srv/report.json", "--stop-file", "/srv/STOP",
            "--dry-run",
        ])

    def test_build_argv_minimal_and_explicit_script(self):
        argv = build_argv("t.json", "s.json", script="/opt/runner.py")
        self.assertEqual(argv, ["python3", "/opt/runner.py",
                                "--tasks", "t.json", "--state", "s.json"])

    def test_build_argv_rejects_multiline_or_empty_tokens(self):
        for bad in ("", "a\nb", "a\rb", 42, None, ["x"]):
            with self.assertRaises(ValueError) as ctx:
                build_argv(bad, "/srv/state.json")
            self.assertEqual(str(ctx.exception), "WIRING_TOKEN_INVALID")
            with self.assertRaises(ValueError):
                build_argv("/srv/tasks.json", "/srv/state.json", python=bad)

    def test_crontab_lines_are_exact_for_every_schedule(self):
        argv = ["python3", "/srv/runner.py"]
        for schedule, cron in sorted(WIRING_SCHEDULES.items()):
            self.assertEqual(render_crontab(schedule, argv),
                             "%s python3 /srv/runner.py\n" % cron)

    def test_crontab_shell_quotes_dangerous_paths(self):
        line = render_crontab("hourly", ["/usr/bin/python3", "/srv/run me.py",
                                         "--tasks", "/srv/a; rm -rf /"])
        self.assertEqual(
            line,
            "0 * * * * /usr/bin/python3 '/srv/run me.py' --tasks "
            "'/srv/a; rm -rf /'\n")

    def test_unknown_schedule_is_refused(self):
        with self.assertRaises(ValueError) as ctx:
            render_crontab("weekly", ["python3", "r.py"])
        self.assertEqual(str(ctx.exception), "WIRING_SCHEDULE_UNKNOWN")

    def test_systemd_unit_shape_and_execstart(self):
        argv = build_argv("/srv/t.json", "/srv/s.json",
                          script="/srv/runner.py", python="/usr/bin/python3")
        unit = render_systemd_unit(argv)
        self.assertTrue(unit.startswith(
            "[Unit]\nDescription=JARVIS V27 M03 idempotent non-AI "
            "automation runner (PRODUCT:F27)\n"))
        self.assertIn("Type=oneshot\n", unit)
        self.assertIn("ExecStart=" + shlex.join(argv) + "\n", unit)
        self.assertTrue(unit.endswith("WantedBy=multi-user.target\n"))

    def test_systemd_bad_description_is_refused(self):
        argv = ["python3", "r.py"]
        for bad in ("", "   ", "a\nb", 42, None):
            with self.assertRaises(ValueError) as ctx:
                render_systemd_unit(argv, description=bad)
            self.assertEqual(str(ctx.exception),
                             "WIRING_DESCRIPTION_INVALID")


class CliWiringTests(ScratchTestCase):
    """The --wiring flag emits installable cron/systemd config from the
    real CLI flags, without executing or creating anything else."""

    def test_cli_wiring_emits_installable_config_without_running(self):
        self.write_json("tasks.json", nominal_batch())
        proc = run_cli(["--wiring", "daily",
                        "--tasks", self.path("tasks.json"),
                        "--state", self.path("state.json"),
                        "--stop-file", self.path("STOP")], cwd=self.dir)
        self.assertEqual(proc.returncode, EXIT_OK,
                         "stderr was %r" % proc.stderr)
        self.assertIn("0 4 * * *", proc.stdout)
        self.assertIn("[Service]", proc.stdout)
        self.assertIn("Type=oneshot", proc.stdout)
        self.assertIn(RUNNER_PATH, proc.stdout)
        self.assertIn(self.path("tasks.json"), proc.stdout)
        self.assertIn("--stop-file " + self.path("STOP"), proc.stdout)
        # Nothing ran: no state, no report, only the input file exists.
        self.assertEqual(sorted(os.listdir(self.dir)), ["tasks.json"])

    def test_cli_wiring_without_tasks_exits_2(self):
        proc = run_cli(["--wiring", "hourly"], cwd=self.dir)
        self.assertEqual(proc.returncode, EXIT_INPUT_ERROR)
        self.assertIn("--tasks is required with --wiring", proc.stderr)

    def test_cli_unknown_wiring_schedule_exits_2(self):
        self.write_json("tasks.json", nominal_batch())
        proc = run_cli(["--wiring", "weekly",
                        "--tasks", self.path("tasks.json")], cwd=self.dir)
        self.assertEqual(proc.returncode, EXIT_INPUT_ERROR)


class NonRegressionSurfaceTests(unittest.TestCase):
    """Structural non-regression proof: the candidate is pure stdlib, calls
    no shell/process/network/dynamic-execution API, and its module names do
    not shadow any file already in the repository — so the addition cannot
    change the behavior of existing repo code or the existing test suite."""

    OWNED_BASENAMES = ("v27_non_ai_automation_runner.py",
                       "test_v27_non_ai_automation_runner.py")

    @classmethod
    def setUpClass(cls):
        with open(RUNNER_PATH, "r", encoding="utf-8") as handle:
            cls.tree = ast.parse(handle.read(), filename=RUNNER_PATH)

    def _imported_roots(self):
        roots = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0]
                             for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 \
                    and node.module:
                roots.add(node.module.split(".")[0])
        return roots

    def test_module_imports_only_stdlib(self):
        roots = self._imported_roots()
        self.assertTrue(roots)
        self.assertEqual(roots - set(sys.stdlib_module_names), set())

    def test_no_shell_network_or_state_service_imports(self):
        forbidden_roots = {
            "subprocess", "socket", "ssl", "urllib", "http", "ftplib",
            "smtplib", "telnetlib", "multiprocessing", "ctypes", "asyncio",
            "shelve", "sqlite3", "dbm", "tkinter", "importlib",
        }
        self.assertEqual(self._imported_roots() & forbidden_roots, set())

    def test_no_dynamic_execution_or_process_apis_called(self):
        forbidden_calls = {"eval", "exec", "compile", "__import__"}
        forbidden_attrs = {"system", "popen", "execv", "execve", "execvp",
                           "execvpe", "spawnl", "spawnle", "spawnv", "fork",
                           "forkpty", "kill", "killpg"}
        for node in ast.walk(self.tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Name):
                self.assertNotIn(func.id, forbidden_calls, ast.dump(node))
            elif isinstance(func, ast.Attribute):
                self.assertNotIn(func.attr, forbidden_attrs, ast.dump(node))

    def test_module_names_shadow_no_existing_file(self):
        repo_root = os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))))
        hits = []
        for current, dirs, files in os.walk(repo_root):
            dirs[:] = [d for d in dirs
                       if d not in (".git", "node_modules", "__pycache__")]
            for name in files:
                if name in self.OWNED_BASENAMES:
                    hits.append(os.path.join(current, name))
        self.assertEqual(sorted(hits),
                         sorted([RUNNER_PATH, os.path.abspath(__file__)]))


if __name__ == "__main__":
    unittest.main()
