"""V27 M03 — idempotent non-AI automation runner with AI-savings accounting.

Deterministic pure-Python dispatch of allowlisted maintenance handlers for
PRODUCT:F27 ("replay idempotent et économie IA prouvée", surface
"NATIVE cron/systemd/CLI" per docs/oracle/reuse/CAPABILITES.md). Every
maintenance step that runs here is a local deterministic computation, so each
executed handler is accounted as AI calls avoided.

Two clearly separated layers:

* Pure core — task validation, allowlisted handlers, dispatch, accounting.
  No shell, subprocess, network, filesystem, clock, random or model access.
* CLI boundary (:func:`main` and the load/save helpers) — a native entry
  point meant to be wired by cron/systemd/a pipeline. It performs only
  bounded, caller-designated JSON file I/O: ``--tasks`` (input batch),
  ``--state`` (idempotency ledger, so replay is idempotent across separate
  processes), ``--report`` (machine-readable F27 savings evidence) and
  ``--stop-file`` (STOP flag honored before every step). It never runs a
  shell and never dispatches anything outside the allowlist.

Guarantees (mirrors the F27 acceptance):
  * Only allowlisted handler names dispatch; unknown names, shell-like handler
    names or shell-like command payloads are rejected and never executed.
  * Idempotency: a completed key is skipped deterministically, in the same
    batch, across batches and — when ``--state`` is used — across separate
    CLI runs. A completed key reused for a different task fingerprint is
    rejected (KEY_CONFLICT) and never executed.
  * STOP: while STOP is active any run() attempt raises RunnerError with code
    STOP_ACTIVE. A STOP raised mid-run blocks every remaining step before it
    executes. The CLI checks the flag file first, before reading any input or
    state file, and then before every single step; a mid-run STOP makes the
    run partial and is reported through exit code 3, never rc=0.
  * Accounting: savings are recorded only for handlers that really executed
    and succeeded. Failed handlers, dry runs, duplicates, rejections and
    STOP-blocked steps record zero savings. Dry runs never touch the state
    file.

Stdlib only: argparse, hashlib, json, math, os, re, sys, tempfile.

Stable status tokens: executed, skipped_duplicate, failed, rejected,
dry_run_planned, blocked_stop.
Stable error tokens: TASKS_INVALID, DRY_RUN_INVALID, STOP_ACTIVE,
STOP_CHECK_INVALID, TASK_INVALID, HANDLER_SHELL_LIKE, HANDLER_INVALID_NAME,
HANDLER_UNKNOWN, KEY_SHELL_LIKE, KEY_INVALID, PAYLOAD_INVALID,
PAYLOAD_SHELL_LIKE, KEY_CONFLICT, HANDLER_ERROR, HANDLER_NAME_INVALID,
HANDLER_NOT_CALLABLE, AI_COST_INVALID, HANDLER_DUPLICATE,
EXTRA_HANDLERS_INVALID, HANDLER_SPEC_INVALID, STATE_INVALID,
STATE_UNREADABLE, STATE_WRITE_FAILED, TASKS_FILE_INVALID,
REPORT_WRITE_FAILED.

CLI exit codes (a partial run is never reported as success):
  0 run completed, every step attempted, no failed step, no blocked step;
  1 at least one failed step (every step was still attempted);
  2 usage, task-file or state/report I/O error;
  3 STOP: the flag was active at start (nothing executed) OR STOP tripped
    mid-run, so the run is partial — remaining steps were blocked before
    execution and the partial ledger was persisted for an idempotent replay.
Precedence: 3 wins over 1 (an interrupted run must never look merely
failed), and the STOP flag is checked before any task or state file is
read, so an active STOP wins over corrupt inputs too (rc=3, never rc=2).

Scheduling wiring (F27 native surface): :func:`build_argv`,
:func:`render_crontab` and :func:`render_systemd_unit` emit, from the very
flags this CLI accepts, a ready-to-install crontab line or systemd unit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shlex
import sys
import tempfile

# ---------------------------------------------------------------------------
# Validation bounds and tokens
# ---------------------------------------------------------------------------

# Characters with shell semantics: never legal inside any string we accept.
SHELL_METACHARS = frozenset(";|&`$<>\\\n\r")
# Whitespace in an identifier-like field (handler name, idempotency key)
# signals a command-line style payload.
_SHELL_SPACE_RE = re.compile(r"\s")

_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/#-]{0,127}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

MAX_DEPTH = 8
MAX_STRING = 4096
MAX_ITEMS = 4096
MAX_AI_COST = 1000

STATUS_EXECUTED = "executed"
STATUS_SKIPPED = "skipped_duplicate"
STATUS_FAILED = "failed"
STATUS_REJECTED = "rejected"
STATUS_DRY_RUN = "dry_run_planned"
STATUS_BLOCKED = "blocked_stop"

_COUNT_STATUSES = (STATUS_EXECUTED, STATUS_SKIPPED, STATUS_FAILED,
                   STATUS_REJECTED, STATUS_DRY_RUN, STATUS_BLOCKED)

STATE_SCHEMA = "jarvis.m03.non_ai_runner_state/1"

# CLI exit codes (stable contract for pipelines).
EXIT_OK = 0
EXIT_FAILED_STEP = 1
EXIT_INPUT_ERROR = 2
EXIT_STOP_ACTIVE = 3


class RunnerError(Exception):
    """Raised for whole-run refusals with a stable machine-readable code."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _has_shell_meta(value):
    return any(ch in SHELL_METACHARS for ch in value)


def _canonical(obj):
    """Deterministic JSON rendering used for fingerprints and result checks."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _fingerprint(handler, payload):
    blob = _canonical([handler, payload])
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Task validation
# ---------------------------------------------------------------------------

def _validate_value(value, depth):
    """Return None when the value is safe JSON data, else a stable code."""
    if depth > MAX_DEPTH:
        return "DEPTH_EXCEEDED"
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return None
    if isinstance(value, float):
        if not math.isfinite(value):
            return "VALUE_INVALID"
        return None
    if isinstance(value, str):
        if len(value) > MAX_STRING:
            return "VALUE_TOO_LARGE"
        if _has_shell_meta(value):
            return "SHELL_METACHAR"
        return None
    if isinstance(value, (list, tuple)):
        if len(value) > MAX_ITEMS:
            return "CONTAINER_TOO_LARGE"
        for item in value:
            code = _validate_value(item, depth + 1)
            if code:
                return code
        return None
    if isinstance(value, dict):
        if len(value) > MAX_ITEMS:
            return "CONTAINER_TOO_LARGE"
        for key, item in value.items():
            if not isinstance(key, str) or not _NAME_RE.match(key):
                return "KEY_NAME_INVALID"
            code = _validate_value(item, depth + 1)
            if code:
                return code
        return None
    # bytes, callables, sets, arbitrary objects: never accepted as payload.
    return "UNSUPPORTED_TYPE"


def _normalize_value(value):
    """Tuples become lists so the fingerprint and results stay canonical."""
    if isinstance(value, tuple):
        return [_normalize_value(item) for item in value]
    if isinstance(value, list):
        return [_normalize_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _normalize_value(item) for key, item in value.items()}
    return value


def _validate_payload(payload):
    """Return (normalized_payload, None) or (None, stable_error_code)."""
    if not isinstance(payload, dict):
        return None, "PAYLOAD_INVALID"
    code = _validate_value(payload, 1)
    if code == "SHELL_METACHAR":
        return None, "PAYLOAD_SHELL_LIKE"
    if code:
        return None, "PAYLOAD_INVALID"
    return _normalize_value(payload), None


def validate_task(task):
    """Validate one raw task descriptor.

    Returns ({"handler", "idempotency_key", "payload"}, None) on success or
    (None, stable_error_code) on refusal. Registry membership is checked by
    the runner (HANDLER_UNKNOWN), everything else is decided here.
    """
    if not isinstance(task, dict):
        return None, "TASK_INVALID"
    handler = task.get("handler")
    if not isinstance(handler, str):
        return None, "TASK_INVALID"
    if _has_shell_meta(handler) or _SHELL_SPACE_RE.search(handler):
        return None, "HANDLER_SHELL_LIKE"
    if not _NAME_RE.match(handler):
        return None, "HANDLER_INVALID_NAME"
    key = task.get("idempotency_key")
    if not isinstance(key, str):
        return None, "KEY_INVALID"
    if _has_shell_meta(key) or _SHELL_SPACE_RE.search(key):
        return None, "KEY_SHELL_LIKE"
    if not _KEY_RE.match(key):
        return None, "KEY_INVALID"
    if "payload" in task:
        payload, code = _validate_payload(task["payload"])
        if code:
            return None, code
    else:
        payload = {}
    return {"handler": handler, "idempotency_key": key, "payload": payload}, None


# ---------------------------------------------------------------------------
# Built-in allowlisted maintenance handlers (pure, deterministic)
# ---------------------------------------------------------------------------

def _h_prune_expired(payload):
    """Drop records whose expires_at is strictly before payload now."""
    records = payload.get("records", [])
    now = payload.get("now")
    if type(now) is not int:
        raise ValueError("NOW_INVALID")
    kept = []
    pruned = []
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("RECORD_INVALID")
        rid = record.get("id")
        expires_at = record.get("expires_at")
        if not isinstance(rid, str) or not rid or type(expires_at) is not int:
            raise ValueError("RECORD_INVALID")
        if expires_at < now:
            pruned.append(rid)
        else:
            kept.append(rid)
    return {"kept": kept, "pruned": pruned, "pruned_count": len(pruned)}


def _h_dedupe_ids(payload):
    """First-seen-order deduplication of an identifier list."""
    ids = payload.get("ids", [])
    seen = set()
    unique = []
    duplicates = 0
    for rid in ids:
        if not isinstance(rid, str) or not rid:
            raise ValueError("ID_INVALID")
        if rid in seen:
            duplicates += 1
        else:
            seen.add(rid)
            unique.append(rid)
    return {"unique_ids": unique, "duplicates_removed": duplicates}


def _h_checksum_manifest(payload):
    """Stable sha256 over the canonical rendering of ordered entries."""
    entries = payload.get("entries")
    if not isinstance(entries, list):
        raise ValueError("ENTRIES_INVALID")
    digest = hashlib.sha256(_canonical(entries).encode("utf-8")).hexdigest()
    return {"digest": digest, "entries": len(entries)}


def _h_summarize_counters(payload):
    """Total and cardinality of an integer counter map."""
    counters = payload.get("counters", {})
    if not isinstance(counters, dict):
        raise ValueError("COUNTERS_INVALID")
    for name, value in counters.items():
        if type(value) is not int:
            raise ValueError("COUNTER_INVALID")
    return {"entries": len(counters), "total": sum(counters.values())}


# name -> (callable(payload)->dict, ai_calls_avoided per successful run)
BUILTIN_HANDLERS = {
    "prune_expired": (_h_prune_expired, 1),
    "dedupe_ids": (_h_dedupe_ids, 1),
    "checksum_manifest": (_h_checksum_manifest, 1),
    "summarize_counters": (_h_summarize_counters, 1),
}


# ---------------------------------------------------------------------------
# State document (idempotency ledger persisted across separate CLI runs)
# ---------------------------------------------------------------------------

def _initial_state():
    return {"schema": STATE_SCHEMA, "completed": {},
            "ai_calls_avoided_total": 0, "runs_completed": 0}


def _validated_state(raw):
    """Return a normalized state dict or raise RunnerError(STATE_INVALID)."""
    if not isinstance(raw, dict):
        raise RunnerError("STATE_INVALID")
    if raw.get("schema") != STATE_SCHEMA:
        raise RunnerError("STATE_INVALID")
    completed = raw.get("completed")
    if not isinstance(completed, dict):
        raise RunnerError("STATE_INVALID")
    for key, fingerprint in completed.items():
        if not isinstance(key, str) or not _KEY_RE.match(key):
            raise RunnerError("STATE_INVALID")
        if not isinstance(fingerprint, str) or not _HEX64_RE.match(fingerprint):
            raise RunnerError("STATE_INVALID")
    for field in ("ai_calls_avoided_total", "runs_completed"):
        value = raw.get(field)
        if type(value) is not int or value < 0:
            raise RunnerError("STATE_INVALID")
    return {"schema": STATE_SCHEMA, "completed": dict(completed),
            "ai_calls_avoided_total": raw["ai_calls_avoided_total"],
            "runs_completed": raw["runs_completed"]}


def load_state(path):
    """Load the idempotency ledger; a missing file yields the initial state."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except FileNotFoundError:
        return _initial_state()
    except (OSError, ValueError):
        raise RunnerError("STATE_UNREADABLE")
    return _validated_state(raw)


def _write_json_atomic(path, obj, prefix):
    """Write canonical JSON via a same-directory temp file and a rename."""
    blob = _canonical(obj) + "\n"
    directory = os.path.dirname(os.path.abspath(path)) or "."
    try:
        fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=prefix,
                                        suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(blob)
            os.replace(tmp_path, path)
        except OSError:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
    except OSError:
        return False
    return True


def save_state(path, state):
    """Persist the ledger atomically; corrupt input is refused, never written."""
    validated = _validated_state(state)
    if not _write_json_atomic(path, validated, ".v27-state-"):
        raise RunnerError("STATE_WRITE_FAILED")


def write_report(path, report):
    """Persist the JSON run report atomically at a caller-designated path."""
    try:
        _canonical(report)  # reports must stay JSON-canonical before writing
    except (TypeError, ValueError):
        raise RunnerError("REPORT_INVALID")
    if not _write_json_atomic(path, report, ".v27-report-"):
        raise RunnerError("REPORT_WRITE_FAILED")


def load_tasks_file(path):
    """Load a task batch from JSON: a list, or {"tasks": [...]}."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        raise RunnerError("TASKS_FILE_INVALID")
    if isinstance(data, dict) and isinstance(data.get("tasks"), list):
        return list(data["tasks"])
    if isinstance(data, list):
        return list(data)
    raise RunnerError("TASKS_FILE_INVALID")


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

class AutomationRunner:
    """Allowlisting, idempotent, STOP-aware dispatcher with savings ledger."""

    def __init__(self, extra_handlers=None, state=None):
        self._registry = {}
        for name, (func, ai_cost) in BUILTIN_HANDLERS.items():
            self._register(name, func, ai_cost)
        if extra_handlers is not None:
            if not isinstance(extra_handlers, dict):
                raise RunnerError("EXTRA_HANDLERS_INVALID")
            for name, spec in extra_handlers.items():
                if isinstance(spec, dict):
                    func = spec.get("handler")
                    ai_cost = spec.get("ai_calls_avoided", 1)
                elif isinstance(spec, tuple) and len(spec) == 2:
                    func, ai_cost = spec
                else:
                    raise RunnerError("HANDLER_SPEC_INVALID")
                self._register(name, func, ai_cost)
        self._completed = {}
        self._stopped = False
        self._total_savings = 0
        self._runs_completed = 0
        self._total_counts = {status: 0 for status in _COUNT_STATUSES}
        if state is not None:
            seeded = _validated_state(state)
            self._completed = dict(seeded["completed"])
            self._total_savings = seeded["ai_calls_avoided_total"]
            self._runs_completed = seeded["runs_completed"]

    # -- registry ----------------------------------------------------------

    def _register(self, name, func, ai_cost):
        if not isinstance(name, str) or not _NAME_RE.match(name):
            raise RunnerError("HANDLER_NAME_INVALID")
        if name in self._registry:
            raise RunnerError("HANDLER_DUPLICATE")
        if not callable(func):
            raise RunnerError("HANDLER_NOT_CALLABLE")
        if type(ai_cost) is not int or not 1 <= ai_cost <= MAX_AI_COST:
            raise RunnerError("AI_COST_INVALID")
        self._registry[name] = (func, ai_cost)

    @property
    def allowed_handlers(self):
        return frozenset(self._registry)

    # -- STOP --------------------------------------------------------------

    def request_stop(self):
        """Activate STOP: honored before every step and for every run()."""
        self._stopped = True

    def reset_stop(self):
        self._stopped = False

    @property
    def stopped(self):
        return self._stopped

    # -- accounting --------------------------------------------------------

    def metrics(self):
        """Cumulative ledger; savings only ever grew on successful runs."""
        return {
            "counts": dict(self._total_counts),
            "ai_calls_avoided": self._total_savings,
            "runs_completed": self._runs_completed,
            "completed_keys": len(self._completed),
            "stopped": self._stopped,
        }

    @property
    def completed_keys(self):
        return dict(self._completed)

    def export_state(self):
        """Serializable ledger for persisting idempotency across processes."""
        return {"schema": STATE_SCHEMA,
                "completed": dict(self._completed),
                "ai_calls_avoided_total": self._total_savings,
                "runs_completed": self._runs_completed}

    # -- dispatch ----------------------------------------------------------

    def run(self, tasks, dry_run=False, stop_check=None):
        """Dispatch tasks in the given order with full refusal semantics.

        ``stop_check`` is an optional predicate polled before every step;
        when it turns true, STOP activates and every remaining step is
        blocked before execution.
        """
        if not isinstance(dry_run, bool):
            raise RunnerError("DRY_RUN_INVALID")
        if not isinstance(tasks, (list, tuple)):
            raise RunnerError("TASKS_INVALID")
        if stop_check is not None and not callable(stop_check):
            raise RunnerError("STOP_CHECK_INVALID")
        if self._stopped:
            # Any execution attempt while STOP is active is refused outright.
            raise RunnerError("STOP_ACTIVE")

        results = []
        counts = {status: 0 for status in _COUNT_STATUSES}
        savings = 0
        tasks = list(tasks)
        index = 0
        while index < len(tasks):
            if stop_check is not None and stop_check():
                self.request_stop()
            if self._stopped:
                # STOP honored before each remaining step: nothing executes.
                for blocked_index in range(index, len(tasks)):
                    results.append(self._blocked_result(blocked_index,
                                                        tasks[blocked_index]))
                    counts[STATUS_BLOCKED] += 1
                break
            task = tasks[index]
            result, run_saving = self._run_one(index, task, dry_run)
            results.append(result)
            counts[result["status"]] += 1
            savings += run_saving
            index += 1

        self._total_savings += savings
        self._runs_completed += 1
        for status, delta in counts.items():
            self._total_counts[status] += delta
        return {
            "results": results,
            "counts": counts,
            "ai_calls_avoided": savings,
            "total_ai_calls_avoided": self._total_savings,
            "completed_keys": len(self._completed),
            "runs_completed": self._runs_completed,
            "stopped": self._stopped,
        }

    def _blank_result(self, index, task):
        handler = task.get("handler") if isinstance(task, dict) else None
        key = (task.get("idempotency_key") if isinstance(task, dict) else None)
        return {"index": index, "handler": handler, "idempotency_key": key,
                "status": None, "error": None, "ai_calls_avoided": 0,
                "result": None}

    def _blocked_result(self, index, task):
        result = self._blank_result(index, task)
        result["status"] = STATUS_BLOCKED
        result["error"] = "STOP_ACTIVE"
        return result

    def _rejected(self, index, task, code):
        result = self._blank_result(index, task)
        result["status"] = STATUS_REJECTED
        result["error"] = code
        return result

    def _run_one(self, index, task, dry_run):
        normalized, code = validate_task(task)
        if code:
            return self._rejected(index, task, code), 0
        handler = normalized["handler"]
        if handler not in self._registry:
            return self._rejected(index, task, "HANDLER_UNKNOWN"), 0
        key = normalized["idempotency_key"]
        fingerprint = _fingerprint(handler, normalized["payload"])
        result = self._blank_result(index, task)
        result["handler"] = handler
        result["idempotency_key"] = key

        if key in self._completed:
            if self._completed[key] == fingerprint:
                # Deterministic skip: same key, same task fingerprint.
                result["status"] = STATUS_SKIPPED
                result["error"] = None
                return result, 0
            # Completed key pointed at a different task: refuse, never execute.
            result["status"] = STATUS_REJECTED
            result["error"] = "KEY_CONFLICT"
            return result, 0

        if dry_run:
            result["status"] = STATUS_DRY_RUN
            return result, 0

        func, ai_cost = self._registry[handler]
        try:
            value = func(dict(normalized["payload"]))
            if not isinstance(value, dict):
                raise TypeError("RESULT_INVALID")
            _canonical(value)  # results must stay JSON-canonical
        except Exception as exc:
            # Failed handler: key stays open for retry, zero savings recorded.
            result["status"] = STATUS_FAILED
            result["error"] = "HANDLER_ERROR"
            result["detail"] = type(exc).__name__
            return result, 0
        self._completed[key] = fingerprint
        result["status"] = STATUS_EXECUTED
        result["result"] = value
        result["ai_calls_avoided"] = ai_cost
        return result, ai_cost


# ---------------------------------------------------------------------------
# Native CLI entry point (F27 surface: cron / systemd / pipeline invocation)
# ---------------------------------------------------------------------------

def _exit_code(report):
    """Map one finished run report onto the stable CLI exit-code contract.

    A STOP that blocked any step means the batch was only partially run:
    that must be visible to cron/systemd (rc=3), with precedence over a
    plain failed-step code, so a partial run can never exit 0.
    """
    counts = report["counts"]
    if counts[STATUS_BLOCKED]:
        return EXIT_STOP_ACTIVE
    if counts[STATUS_FAILED]:
        return EXIT_FAILED_STEP
    return EXIT_OK


# Ready-to-install schedules for the cron/systemd F27 native surface.
WIRING_SCHEDULES = {
    "every5min": "*/5 * * * *",
    "every15min": "*/15 * * * *",
    "hourly": "0 * * * *",
    "daily": "0 4 * * *",
}


def build_argv(tasks, state, report=None, stop_file=None, dry_run=False,
               python="python3", script=None):
    """Exact argv (interpreter + this CLI + given flags) for schedulers.

    Every token must be a non-empty single-line string; anything else raises
    ValueError("WIRING_TOKEN_INVALID") so a malformed unit is never emitted.
    """
    argv = [python, os.path.abspath(__file__) if script is None else script,
            "--tasks", tasks, "--state", state]
    if report:
        argv += ["--report", report]
    if stop_file:
        argv += ["--stop-file", stop_file]
    if dry_run:
        argv.append("--dry-run")
    for token in argv:
        if not isinstance(token, str) or not token or "\n" in token \
                or "\r" in token:
            raise ValueError("WIRING_TOKEN_INVALID")
    return argv


def render_crontab(schedule, argv):
    """One crontab line: the schedule token expanded, argv shell-quoted."""
    try:
        when = WIRING_SCHEDULES[schedule]
    except KeyError:
        raise ValueError("WIRING_SCHEDULE_UNKNOWN")
    return "%s %s\n" % (when, shlex.join(argv))


def render_systemd_unit(argv, description="JARVIS V27 M03 idempotent "
                                          "non-AI automation runner "
                                          "(PRODUCT:F27)"):
    """Oneshot systemd service unit text running exactly the given argv."""
    if not isinstance(description, str) or not description.strip() \
            or "\n" in description or "\r" in description:
        raise ValueError("WIRING_DESCRIPTION_INVALID")
    return "\n".join([
        "[Unit]",
        "Description=%s" % description.strip(),
        "",
        "[Service]",
        "Type=oneshot",
        "ExecStart=%s" % shlex.join(argv),
        "",
        "[Install]",
        "WantedBy=multi-user.target",
        "",
    ])


def _stop_flag_predicate(path):
    def check():
        return os.path.exists(path)
    return check


def main(argv=None):
    """Run one batch from JSON files; print the canonical report on stdout."""
    parser = argparse.ArgumentParser(
        prog="v27_non_ai_automation_runner",
        description="Idempotent non-AI maintenance runner (PRODUCT:F27).")
    parser.add_argument("--tasks",
                        help="JSON file: task list or {\"tasks\": [...]}")
    parser.add_argument("--state",
                        help="JSON ledger file persisting idempotency "
                             "across runs (created on first real run)")
    parser.add_argument("--report",
                        help="also write the canonical JSON report here")
    parser.add_argument("--dry-run", action="store_true",
                        help="plan only: execute nothing, record no savings, "
                             "never touch the state file")
    parser.add_argument("--stop-file",
                        help="STOP flag file: refuse to start while present, "
                             "then honored before every step")
    parser.add_argument("--wiring", metavar="SCHEDULE",
                        choices=sorted(WIRING_SCHEDULES),
                        help="print ready-to-install crontab + systemd unit "
                             "lines for these flags, then exit 0")
    args = parser.parse_args(argv)

    if args.wiring:
        if not args.tasks:
            parser.error("--tasks is required with --wiring")
        try:
            argv_line = build_argv(args.tasks, args.state or "state.json",
                                   report=args.report,
                                   stop_file=args.stop_file,
                                   dry_run=args.dry_run)
            crontab = render_crontab(args.wiring, argv_line)
            unit = render_systemd_unit(argv_line)
        except ValueError as exc:
            sys.stderr.write("%s\n" % exc)
            return EXIT_INPUT_ERROR
        sys.stdout.write("# crontab line:\n%s" % crontab)
        sys.stdout.write("\n# systemd oneshot unit:\n%s" % unit)
        return EXIT_OK

    try:
        if args.stop_file and os.path.exists(args.stop_file):
            # STOP is checked first, before any input or state file is read:
            # an active STOP always answers rc=3, never a lower I/O error.
            sys.stderr.write("STOP_ACTIVE\n")
            return EXIT_STOP_ACTIVE
        if not args.tasks:
            parser.error("--tasks is required")
        tasks = load_tasks_file(args.tasks)
        state = load_state(args.state) if args.state else None
        runner = AutomationRunner(state=state)
        stop_check = (_stop_flag_predicate(args.stop_file)
                      if args.stop_file else None)
        report = runner.run(tasks, dry_run=args.dry_run,
                            stop_check=stop_check)
        if args.state and not args.dry_run:
            # Persist even a mid-run-STOPPED partial ledger: replay resumes
            # idempotently from the completed keys once STOP is cleared.
            save_state(args.state, runner.export_state())
        if args.report:
            write_report(args.report, report)
    except RunnerError as exc:
        sys.stderr.write("%s\n" % exc.code)
        return EXIT_INPUT_ERROR
    sys.stdout.write(_canonical(report) + "\n")
    return _exit_code(report)


if __name__ == "__main__":
    raise SystemExit(main())
