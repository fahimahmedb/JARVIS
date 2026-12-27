"""M06 F29 DEV: rollback success/partial effect vs independent package pins.
Exact rollback_entry excerpt; all ledger/blob/authority dependencies are doubles.
Private synthetic filesystem only. No actual skill, ledger, or runtime mutation.
"""
import hashlib
import logging
import platform
import tempfile
from pathlib import Path
from unittest.mock import patch

EXCERPT = "5528eb7d44d4d4db759739fb682418c8cbb6af4c"
SOURCE = "d06e5d50cca2c6a979ddde930f2e00150a61bbab"

def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

raw = Path(__file__).with_name("rollback_excerpt.py").read_bytes()
assert blob(raw) == EXCERPT
print("SOURCE_BLOB", SOURCE, "EXCERPT_BLOB", EXCERPT, "PROBE_BLOB", blob(Path(__file__).read_bytes()), flush=True)
print("RUNTIME", platform.python_version(), platform.system(), platform.machine(), flush=True)
BASE = {"SKILL.md": b"baseline method\n", "support.txt": b"baseline support\n"}
CAND = {"SKILL.md": b"candidate method\n", "support.txt": b"candidate support\n", "new.txt": b"added by candidate\n"}

def manifest(files):
    return {k: blob(v) for k, v in files.items()}

# Independent fixture oracle from resolution_probe.py, with its
# expected manifest supplied as the function's global (same logic, no authority).
def pinned(selected,expected):
    # Independent fixture oracle; never a source of authority. Quiescent root only.
    if selected is None or selected!=expected or selected.resolve()!=expected:
        return False
    observed={}
    for path in selected.rglob("*"):
        if path.is_symlink():return False
        if path.is_file():observed[path.relative_to(selected).as_posix()]=blob(path.read_bytes())
        elif not path.is_dir():return False
    return observed==manifest_expected

# The name in the original oracle is `manifest`; this fixture parameterizes it.
# Directly compare the observed bytes too; no ledger-derived expected state.
def pin(root, files):
    global manifest_expected
    manifest_expected = manifest(files)
    return pinned(root, root)

def setup(root):
    root.mkdir()
    for k, v in CAND.items():
        (root/k).write_bytes(v)
    store = {}
    rows = []
    def store_blob(data):
        digest = hashlib.sha256(data).hexdigest()
        store[digest] = data
        return digest
    def entries(files):
        return [{"path": str(root/k), "sha256": store_blob(v)} for k,v in files.items()]
    entry = {"action": "edit", "skill": "fixture", "before": entries(BASE), "after": entries(CAND)}
    def append(action, skill, **kwargs):
        rows.append((action, skill, kwargs))
        return str(len(rows))
    ns = dict(Path=Path, logger=logging.getLogger("fixture"),
              get_entry=lambda eid: entry if eid == "edit" else None,
              _validate_entry_paths=lambda entry: None, # fixture paths preselected
              _PACKAGE_RESTORE_ACTIONS=frozenset({"archive", "delete", "purge"}),
              read_blob=store.get, _store_blob=store_blob, append_entry=append)
    exec(compile(raw, "rollback_excerpt.py", "exec"), ns)
    return ns["rollback_entry"], rows

def run(root, case):
    rollback, rows = setup(root)
    assert pin(root, CAND)
    if case == "later_edit":
        later = b"newer approved fixture method\n"
        (root/"SKILL.md").write_bytes(later)
        assert not pin(root, CAND)
        # Precondition would refuse; execute native excerpt in disposable copy
        # to demonstrate why postcondition alone cannot protect intervening edits.
        ok, _ = rollback("edit")
        assert ok and pin(root, BASE) and (root/"SKILL.md").read_bytes() != later
        assert [x[0] for x in rows] == ["pre-rollback", "rollback"]
        print("OBSERVED_STALE_ROLLBACK_TRUE_EXACT_TARGET_BUT_LATER_EDIT_REPLACED PREPIN_REFUSES", flush=True)
    elif case == "shape_drift":
        (root/"new.txt").unlink()
        (root/"new.txt").mkdir()
        (root/"new.txt"/"later.txt").write_bytes(b"newer fixture content\n")
        assert not pin(root, CAND)
        ok, _ = rollback("edit")
        assert ok and not pin(root, BASE) and (root/"new.txt"/"later.txt").is_file()
        print("OBSERVED_AFTER_ONLY_PATH_BECAME_DIRECTORY_TRUE_NONEXACT PRE_AND_POSTPIN_REFUSE", flush=True)
    elif case == "unlink_failure":
        orig = Path.unlink
        def fail(path, *args, **kwargs):
            if path == root/"new.txt":
                raise PermissionError("fixture unlink failure")
            return orig(path, *args, **kwargs)
        with patch.object(Path, "unlink", fail):
            ok, _ = rollback("edit")
        assert ok and not pin(root, BASE) and (root/"new.txt").is_file()
        assert [x[0] for x in rows] == ["pre-rollback", "rollback"]
        print("OBSERVED_INJECTED_UNLINK_FAILURE_TRUE_NONEXACT POSTPIN_REFUSES", flush=True)
    elif case == "write_failure":
        orig = Path.write_bytes
        def fail(path, data):
            if path == root/"support.txt":
                raise OSError("fixture second write failure")
            return orig(path, data)
        try:
            with patch.object(Path, "write_bytes", fail):
                rollback("edit")
        except OSError as exc:
            assert str(exc) == "fixture second write failure"
        else:
            raise AssertionError("expected injected failure")
        assert not pin(root, BASE) and not pin(root, CAND)
        assert (root/"SKILL.md").read_bytes() == BASE["SKILL.md"]
        assert (root/"support.txt").read_bytes() == CAND["support.txt"]
        assert [x[0] for x in rows] == ["pre-rollback"]
        print("OBSERVED_INJECTED_SECOND_WRITE_FAILURE_PARTIAL_STATE BOTH_PINS_REFUSE", flush=True)
    else:
        raise AssertionError(case)

with tempfile.TemporaryDirectory(prefix="m06-f29-boundary-") as tmp:
    for case in ("later_edit", "shape_drift", "unlink_failure", "write_failure"):
        run(Path(tmp)/case, case)
assert not Path(tmp).exists()
print("OWN_FIXTURE_CLEANUP_TRUE", flush=True)
print("PASS_SCOPE_M06_F29_ROLLBACK_BOUNDARY_EXCERPT_DEV_ONLY=4/4", flush=True)
