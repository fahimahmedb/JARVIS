"""Reduce a trusted, isolated llama-server log to generation evidence.

The caller supplies separately verified server PID/socket/model provenance. This module
does not run, contact, or authenticate a server and it cannot qualify Hermes on its own.
Do not pass logs from shared services: a rejected or mixed session is not evidence.
"""
from collections import defaultdict
from decimal import Decimal
import re

LAUNCH = re.compile(r"\bslot launch_slot_:\s+id\s+(\d+)\s*\|\s*task\s+(\d+)\s*\|\s*processing task,\s*is_child = ([01])$")
RELEASE = re.compile(r"\bslot\s+release:\s+id\s+(\d+)\s*\|\s*task\s+(\d+)\s*\|\s*stop processing: n_tokens = \d+, truncated = ([01])$")
TIMING = re.compile(r"\bslot print_timing:\s+id\s+(\d+)\s*\|\s*task\s+(\d+)\s*\|\s*(prompt eval time|eval time|total time)\s*=\s*(\d+\.\d+) ms\s*/\s*(\d+) tokens(?:\s*\(.*\))?$")
MAX_LOG_BYTES = 1 << 20

def reduce_generation(log, expected_count):
    """Raise instead of exposing optimistic partial data; expected_count is one or two."""
    if type(expected_count) is not int or expected_count not in (1, 2):
        raise ValueError("unexpected expected-count contract")
    if type(log) is not bytes or len(log) > MAX_LOG_BYTES:
        raise ValueError("missing or oversized server log")
    events = defaultdict(dict)
    order = []
    completed = []
    active = None
    for line in log.decode("utf-8").splitlines():
        if match := LAUNCH.search(line):
            slot, task, child = map(int, match.groups())
            key = slot, task
            if child or active is not None or key in order or len(order) >= expected_count:
                raise ValueError("ambiguous or unexpected generation")
            active = key
            order.append(key)
        elif match := TIMING.search(line):
            slot, task, label, millis, tokens = match.groups()
            key = int(slot), int(task)
            tokens, millis = int(tokens), Decimal(millis)
            if key != active or label in events[key] or tokens <= 0 or millis <= 0:
                raise ValueError("unexpected timing")
            events[key][label] = millis, tokens
        elif match := RELEASE.search(line):
            slot, task, truncated = map(int, match.groups())
            key = slot, task
            if key != active or truncated:
                raise ValueError("uncorrelated or truncated generation")
            timing = events[key]
            if set(timing) != {"prompt eval time", "eval time", "total time"}:
                raise ValueError("incomplete server timings")
            prompt_ms, prompt_tokens = timing["prompt eval time"]
            generation_ms, generation_tokens = timing["eval time"]
            total_ms, total_tokens = timing["total time"]
            if prompt_tokens + generation_tokens != total_tokens or abs((prompt_ms + generation_ms) - total_ms) > Decimal("0.03"):
                raise ValueError("inconsistent server timings")
            completed.append({"slot": slot, "task": task,
                              "prompt_tokens": prompt_tokens, "generated_tokens": generation_tokens,
                              "prompt_ms": str(prompt_ms), "generation_ms": str(generation_ms),
                              "total_ms": str(total_ms), "truncated": False})
            active = None
        elif any(fragment in line for fragment in ("| processing task, is_child", "| stop processing:",
                                                     " eval time =", "|       total time =")):
            raise ValueError("unsupported event format")
    if active is not None or len(completed) != len(order) or len(completed) != expected_count:
        raise ValueError("generation count mismatch")
    return {"scope": "server generation observations only", "completed_tasks": len(completed),
            "generations": completed}
