import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage_receipt_guard import read_receipt


def tree(root: Path, *, stage_uid=0, stage_mode=0o700, var_uid=0, var_mode=0o700, file_uid=0, file_mode=0o600, content="trusted\n"):
    stage = root / "jarvis-stage.fixture"
    stage.mkdir(mode=stage_mode)
    stage.chmod(stage_mode)
    os.chown(stage, stage_uid, stage_uid)
    var = stage / "var"
    var.mkdir(mode=var_mode)
    var.chmod(var_mode)
    os.chown(var, var_uid, var_uid)
    receipt = var / "oracle-stage.log"
    receipt.write_text(content)
    os.chown(receipt, file_uid, file_uid)
    receipt.chmod(file_mode)
    return stage, receipt


def attacker_write(path: Path) -> int:
    code = "from pathlib import Path; import sys; Path(sys.argv[1]).write_text('tampered\\n')"
    return subprocess.run(
        ["setpriv", "--reuid=1001", "--regid=1001", "--clear-groups", sys.executable, "-c", code, str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    ).returncode


def rejects(stage: Path, expected: str) -> None:
    try:
        read_receipt(stage, "oracle-stage.log")
    except SystemExit as exc:
        assert str(exc) == expected, (str(exc), expected)
    else:
        raise AssertionError(f"expected {expected}")


with tempfile.TemporaryDirectory(prefix="m01-stage-guard-") as temp:
    base = Path(temp)
    os.chmod(base, 0o755)
    # Nominal private stage: accepted; a foreign UID cannot mutate its receipt.
    nominal_parent = base / "nominal"
    nominal_parent.mkdir(mode=0o700)
    stage, receipt = tree(nominal_parent)
    assert read_receipt(stage, "oracle-stage.log") == "trusted\n"
    assert attacker_write(receipt) != 0
    print("PASS_PRIVATE_STAGE_ACCEPTED_AND_FOREIGN_WRITE_REFUSED")

    # Foreign-owned stage is mutable by that UID, but must be refused by the reader.
    foreign_stage_parent = base / "foreign-stage-parent"
    foreign_stage_parent.mkdir(mode=0o755)
    foreign_stage, foreign_receipt = tree(foreign_stage_parent, stage_uid=1001, stage_mode=0o755,
                                          var_uid=1001, var_mode=0o755, file_uid=1001, file_mode=0o644)
    assert attacker_write(foreign_receipt) == 0
    rejects(foreign_stage, "BLOCK_STAGE_ROOT_OWNER_OR_TYPE")
    print("PASS_FOREIGN_OWNED_MUTABLE_STAGE_REFUSED")

    # Foreign-owned var under a caller-owned stage is independently refused.
    foreign_var_parent = base / "foreign-var-parent"
    foreign_var_parent.mkdir(mode=0o755)
    foreign_var_stage, foreign_var_receipt = tree(foreign_var_parent, stage_mode=0o755,
                                                  var_uid=1001, var_mode=0o700,
                                                  file_uid=1001, file_mode=0o600)
    assert attacker_write(foreign_var_receipt) == 0
    rejects(foreign_var_stage, "BLOCK_STAGE_VAR_OWNER_OR_TYPE")
    print("PASS_FOREIGN_OWNED_VAR_REFUSED")

    # The stage's parent must be controlled by root/current EUID, or sticky if writable.
    foreign_parent = base / "foreign-parent"
    foreign_parent.mkdir(mode=0o755)
    os.chown(foreign_parent, 1001, 1001)
    stage_under_foreign_parent, _ = tree(foreign_parent)
    rejects(stage_under_foreign_parent, "BLOCK_STAGE_PARENT_TRUST")
    print("PASS_FOREIGN_STAGE_PARENT_REFUSED")

    unsafe_parent = base / "unsafe-parent"
    unsafe_parent.mkdir(mode=0o777)
    os.chmod(unsafe_parent, 0o777)
    unsafe_stage, _ = tree(unsafe_parent)
    rejects(unsafe_stage, "BLOCK_STAGE_PARENT_WRITABLE")
    print("PASS_NONSTICKY_WRITABLE_STAGE_PARENT_REFUSED")

    sticky_parent = base / "sticky-parent"
    sticky_parent.mkdir(mode=0o1777)
    os.chmod(sticky_parent, 0o1777)
    sticky_stage, _ = tree(sticky_parent)
    assert read_receipt(sticky_stage, "oracle-stage.log") == "trusted\n"
    print("PASS_ROOT_STICKY_STAGE_PARENT_ACCEPTED")

    writable_var_parent = base / "writable-var-parent"
    writable_var_parent.mkdir(mode=0o700)
    writable_stage, _ = tree(writable_var_parent, var_mode=0o770)
    rejects(writable_stage, "BLOCK_STAGE_VAR_WRITABLE")
    print("PASS_GROUP_WRITABLE_STAGE_VAR_REFUSED")

    foreign_file_parent = base / "foreign-file-parent"
    foreign_file_parent.mkdir(mode=0o700)
    foreign_file_stage, _ = tree(foreign_file_parent, file_uid=1001, file_mode=0o600)
    rejects(foreign_file_stage, "BLOCK_STAGE_RECEIPT_TRUST")
    print("PASS_FOREIGN_OWNED_RECEIPT_REFUSED")

    writable_file_parent = base / "writable-file-parent"
    writable_file_parent.mkdir(mode=0o700)
    writable_file_stage, _ = tree(writable_file_parent, file_mode=0o666)
    rejects(writable_file_stage, "BLOCK_STAGE_RECEIPT_TRUST")
    print("PASS_GROUP_WORLD_WRITABLE_RECEIPT_REFUSED")

    symlink_parent = base / "symlink-parent"
    symlink_parent.mkdir(mode=0o700)
    symlink_stage = symlink_parent / "jarvis-stage.fixture"
    symlink_stage.mkdir(mode=0o700)
    (symlink_stage / "var").symlink_to(base, target_is_directory=True)
    rejects(symlink_stage, "BLOCK_STAGE_VAR_OWNER_OR_TYPE")
    print("PASS_STAGE_VAR_SYMLINK_REFUSED")

    oversized_parent = base / "oversized-parent"
    oversized_parent.mkdir(mode=0o700)
    oversized_stage, _ = tree(oversized_parent, content="x" * (4 * 1024 * 1024 + 1))
    rejects(oversized_stage, "BLOCK_STAGE_RECEIPT_TRUST")
    print("PASS_OVERSIZED_RECEIPT_REFUSED")

print("PASS_STAGE_RECEIPT_GUARD=10/10")
