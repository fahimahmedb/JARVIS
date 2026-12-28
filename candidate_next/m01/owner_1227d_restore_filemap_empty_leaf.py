"""Empty-leaf-preserving companion to ``qualification_restore.filemap``.

The versioned ``filemap`` walks a private tree and returns SHA-256 digests for
regular files only.  Directories (in particular empty directories) are absent
from that mapping, so a directory cannot be distinguished from a missing path.
This module keeps the original ``filemap(root)`` contract unchanged by default
and adds an explicit directory marker when ``directories=True`` is requested.

Values in the map are:
  * 64 lowercase hex characters -> regular file, SHA-256 of its bytes
    (an empty file is therefore the SHA-256 of b"", not a missing key);
  * ``DIRECTORY`` -> directory entry (including empty directories).

Comparison refuses symlinks, special files, kind substitutions, missing entries,
unexpected entries and any byte difference.  It is read-only: it never copies,
restores, activates or publishes data.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

DIRECTORY = "<directory>"
EMPTY_FILE_SHA256 = hashlib.sha256(b"").hexdigest()
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def require(condition: bool, tag: str) -> None:
    if not condition:
        raise ValueError(tag)


def hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def filemap(root, *, directories: bool = False) -> dict[str, str]:
    """Return a path -> digest mapping for a private tree.

    With the default ``directories=False`` the result is byte-for-byte
    compatible with the versioned ``filemap`` (regular files only).  With
    ``directories=True`` directory entries are recorded as ``DIRECTORY`` so an
    empty directory, an empty file and an absent path remain distinct.
    """
    base = Path(root)
    require(base.is_dir() and not base.is_symlink(), "root missing or not a directory")
    out: dict[str, str] = {}
    for path in base.rglob("*"):
        require(not path.is_symlink(), "unexpected link in private copy inputs")
        relative = path.relative_to(base).as_posix()
        if path.is_dir():
            if directories:
                out[relative] = DIRECTORY
            continue
        require(path.is_file(), "unsupported file in private copy")
        out[relative] = hash_file(path)
    return out


def _validate(path: str, value: str) -> None:
    require(isinstance(path, str) and path != "", "invalid entry path")
    parts = path.split("/")
    require(
        not path.startswith("/") and ".." not in parts and "" not in parts and "." not in parts,
        "invalid entry path: " + path,
    )
    require(
        value == DIRECTORY or (isinstance(value, str) and _HASH_RE.fullmatch(value) is not None),
        "invalid entry value: " + path,
    )


def compare_filemaps(expected: dict[str, str], actual: dict[str, str]) -> None:
    """Require exact equality of two full-tree maps (see ``filemap``).

    Raises ``ValueError`` with a specific tag on any divergence, including a
    missing empty file, a removed empty directory, a directory/file
    substitution or a byte change.  Returns ``None`` on exact equality.
    """
    require(isinstance(expected, dict) and isinstance(actual, dict), "maps must be dicts")
    for mapping in (expected, actual):
        for path, value in mapping.items():
            _validate(path, value)

    missing = sorted(set(expected) - set(actual))
    require(not missing, "missing entry: " + missing[0] if missing else "")
    unexpected = sorted(set(actual) - set(expected))
    require(not unexpected, "unexpected entry: " + unexpected[0] if unexpected else "")

    for path in sorted(expected):
        want, got = expected[path], actual[path]
        if want == got:
            continue
        if (want == DIRECTORY) != (got == DIRECTORY):
            raise ValueError("entry kind mismatch: " + path)
        raise ValueError("file content differs: " + path)


def compare_trees(expected_root, actual_root) -> None:
    """Compare two trees with directory markers included."""
    compare_filemaps(
        filemap(expected_root, directories=True),
        filemap(actual_root, directories=True),
    )
