"""Proposed, evidence-only guard for M01's external STAGE receipt tree."""
import os
import stat
from pathlib import Path

MAX_RECEIPT_BYTES = 4 * 1024 * 1024


def validate_stage(stage_path):
    stage = Path(stage_path)
    euid = os.geteuid()

    try:
        parent = stage.parent.lstat()
    except OSError as exc:
        raise SystemExit("BLOCK_STAGE_PARENT_STAT") from exc
    parent_mode = stat.S_IMODE(parent.st_mode)
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid not in (0, euid):
        raise SystemExit("BLOCK_STAGE_PARENT_TRUST")
    if (parent_mode & 0o022) and not (parent_mode & stat.S_ISVTX):
        raise SystemExit("BLOCK_STAGE_PARENT_WRITABLE")

    for path, label in ((stage, "ROOT"), (stage / "var", "VAR")):
        try:
            info = path.lstat()
        except OSError as exc:
            raise SystemExit(f"BLOCK_STAGE_{label}_STAT") from exc
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != euid:
            raise SystemExit(f"BLOCK_STAGE_{label}_OWNER_OR_TYPE")
        if stat.S_IMODE(info.st_mode) & 0o022:
            raise SystemExit(f"BLOCK_STAGE_{label}_WRITABLE")

    return stage / "var"


def read_receipt(stage_path, name):
    root = validate_stage(stage_path)
    receipt = root / name
    try:
        info = receipt.lstat()
    except OSError as exc:
        raise SystemExit("BLOCK_STAGE_RECEIPT_STAT") from exc
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.geteuid()
        or (stat.S_IMODE(info.st_mode) & 0o022)
        or info.st_size > MAX_RECEIPT_BYTES
    ):
        raise SystemExit("BLOCK_STAGE_RECEIPT_TRUST")
    return receipt.read_text()
