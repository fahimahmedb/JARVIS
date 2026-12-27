from __future__ import annotations

import math
import re

_PASS = "PASS_SCOPE_M01_NATIVE_VOCAB_ONLY_RAW_COUNTS_NOT_FORMATTED_CHAT"
_LABELS = ("baseline", "compact")
_COUNT_RE = re.compile(
    r"^NATIVE_RAW_QWEN_COUNT (baseline|compact) bytes ([1-9][0-9]*) "
    r"tokens ([1-9][0-9]*) sha256 ([0-9a-f]{64}) "
    r"elapsed_s ([0-9]+(?:\.[0-9]+)?)$"
)
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def parse_vocab_evidence(stdout: str, expected_hashes: dict[str, str]) -> dict:
    if not isinstance(stdout, str):
        raise ValueError("stdout must be a string")
    if not isinstance(expected_hashes, dict):
        raise ValueError("expected_hashes must be a dict")
    if set(expected_hashes) != set(_LABELS):
        raise ValueError("expected_hashes must contain exactly baseline and compact")
    for label in _LABELS:
        value = expected_hashes[label]
        if not isinstance(value, str) or not _HASH_RE.fullmatch(value):
            raise ValueError(f"invalid expected hash for {label}")

    lines = stdout.splitlines()
    if not lines or lines[-1] != _PASS:
        raise ValueError("missing exact final PASS_SCOPE marker")
    if sum(1 for line in lines if line == _PASS) != 1:
        raise ValueError("duplicate PASS_SCOPE marker")

    counts: dict[str, dict] = {}
    for line in lines:
        if not line.startswith("NATIVE_RAW_QWEN_COUNT"):
            continue
        match = _COUNT_RE.fullmatch(line)
        if match is None:
            raise ValueError("malformed NATIVE_RAW_QWEN_COUNT line")
        label, byte_text, token_text, sha256, elapsed_text = match.groups()
        if label in counts:
            raise ValueError(f"duplicate count line for {label}")
        if sha256 != expected_hashes[label]:
            raise ValueError(f"sha256 mismatch for {label}")
        elapsed = float(elapsed_text)
        if not math.isfinite(elapsed) or elapsed < 0:
            raise ValueError(f"invalid elapsed_s for {label}")
        counts[label] = {
            "bytes": int(byte_text),
            "tokens": int(token_text),
            "sha256": sha256,
            "elapsed_s": elapsed,
        }

    if set(counts) != set(_LABELS):
        raise ValueError("missing baseline or compact count line")

    return {
        "status": "RAW_STRING_COUNTS_ONLY",
        "baseline": counts["baseline"],
        "compact": counts["compact"],
        "compact_token_difference": (
            counts["baseline"]["tokens"] - counts["compact"]["tokens"]
        ),
    }
