#!/usr/bin/env python3
"""F24 native composition delta; synthetic only; no service, real home or authority."""
import hashlib
import importlib.util
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
PINS = {
    "candidate.py": "2ea86d9b54ae587de25fb22632261933e03532f9",
    "m06_f24_retained_pilot.py": "0294dc4210aefe2e68ab22080bae84903feabc9d",
    "m06_f24_durable_dev.py": "468ea91399da5bc6c0afb168de8c89eb278c86c1",
    "m06_f24_encrypted_dev.py": "4b9bd44cb5cb9ea4a5d20a313e3411355ae76310",
    "m06_f24_owner_pilot.py": "c8b65f2fc05e4f26b9e3bf05831db6e640db5cf2",
    "m06_f24_snapshot_dev.py": "2abb73366e635973ffb1c1a8f2db3ee214bf614f",
    "m06_f24_strict_patch.py": "09daa7cea2a75582d4ac30d497c02db098cafeef",
    "m06_f24_roundtrip_dev.py": "938303e1a90751f4d6693e598bf98e5ae3784063",
    "m06_f24_pilot_assets/atomic_subset.py": "33dea1cffbb5fbe34ccea63f73876c76640c7eae",
    "m06_f24_pilot_assets/backup_subset.py": "583897c1313acb71565bc80703c18e51175ae9cb",
    "m06_f24_pilot_assets/restore_subset.py": "97cf8c190ee5aeb9df3c5dc05a600c17d7e642c3",
    "m06_f24_pilot_assets/m06_f24_restore_guard_excerpt.py": "6aff5c5c9e218343adba200855aec8c9d4533025",
}

def gitblob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def pins():
    for name, expected in PINS.items():
        p = ROOT / name
        assert p.resolve() == p.absolute() and not p.is_symlink()
        assert gitblob(p.read_bytes()) == expected, name

def crash_child(parent):
    spec = importlib.util.spec_from_file_location("m06_candidate", ROOT / "candidate.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    publish = m._publish_noreplace
    def interrupt(stage, final):
        # Independent test observation before rename; not a production receipt protocol.
        print("TEST_PREPUBLICATION_RECEIPT=" + m.sha((stage / "receipt.json").read_bytes()), flush=True)
        publish(stage, final)
        os._exit(73)
    m._publish_noreplace = interrupt
    sys.argv = ["candidate.py", "create", "--output-parent", parent, "--key-stdin"]
    return m.main()

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def state(folder):
    assert set(p.name for p in folder.iterdir()) == {"receipt.json", "backup.gpg"}
    assert folder.stat().st_mode & 0o777 == 0o700
    return (folder.stat().st_ino, {p.name: (digest(p), p.stat().st_ino, p.stat().st_mode & 0o777) for p in folder.iterdir()})

def run_case(argv, key, env, code, markers):
    p = subprocess.run([sys.executable, "-I", "-B", *argv], input=key,
                       capture_output=True, timeout=40, env=env)
    raw = p.stdout + p.stderr
    assert key not in raw
    out = raw.decode()
    assert p.returncode == code, (p.returncode, code, out)
    assert all(marker in out for marker in markers), out
    print("CHILD_EXIT", p.returncode, flush=True)
    print(out, end="", flush=True)
    return dict(line.split("=", 1) for line in p.stdout.decode().splitlines() if "=" in line), out

def main():
    assert sys.flags.isolated and __debug__ and sys.platform.startswith("linux")
    assert all(os.access(p, os.X_OK) for p in ("/usr/bin/gpg", "/usr/bin/gpgconf"))
    pins()
    print("NATIVE_INPUT_PINS=12/12", flush=True)
    if len(sys.argv) == 3 and sys.argv[1] == "--crash-child":
        return crash_child(sys.argv[2])
    assert len(sys.argv) == 1
    key = secrets.token_urlsafe(32).encode()
    candidate = str(ROOT / "candidate.py")
    with tempfile.TemporaryDirectory(prefix="m06-native-delta-") as tmp:
        own = Path(tmp).resolve()
        parent = own / "archives"; parent.mkdir(mode=0o700)
        scratch = own / "scratch"; scratch.mkdir(mode=0o700)
        home = own / "home"; home.mkdir(mode=0o700)
        env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": str(home), "TMPDIR": str(scratch)}
        pstat = (parent.stat().st_ino, parent.stat().st_mode)
        cleanup = "OWN_GPG_AGENT_CLEANUP_EXIT 0"
        ack = "PILOT_CREATED_SYNTHETIC_ONLY"
        restore = "NATIVE_RESTORE_BYTES_EXACT"
        recovered = "PILOT_RECOVERY_VERIFIED_SYNTHETIC_ONLY"
        a, _ = run_case([candidate, "create", "--output-parent", str(parent), "--key-stdin"], key, env, 0,
                        ["PRODUCER", "ARCHIVE_FSYNC", cleanup, ack])
        old = Path(a["ARCHIVE_DIRECTORY"])
        assert old.parent == parent and digest(old / "receipt.json") == a["RECEIPT_SHA256"]
        oldstate = state(old)
        assert all(v[2] == 0o600 for v in oldstate[1].values())
        def recover_args(folder, receipt):
            return [candidate, "recover", "--directory", str(folder), "--receipt-sha256", receipt, "--key-stdin"]
        run_case(recover_args(old, a["RECEIPT_SHA256"]), key, env, 0, [restore, recovered, cleanup])
        assert state(old) == oldstate and list(parent.iterdir()) == [old]
        assert not list(scratch.iterdir())
        print("NATIVE_DELTA_NOMINAL=PASS", flush=True)
        a, out = run_case([str(Path(__file__).resolve()), "--crash-child", str(parent)], key, env, 73,
                          ["PRODUCER", "ARCHIVE_FSYNC", cleanup, "TEST_PREPUBLICATION_RECEIPT="])
        assert ack not in out and "ARCHIVE_DIRECTORY=" not in out
        other = set(parent.iterdir()) - {old}
        assert len(other) == 1
        new = other.pop()
        assert new.name.startswith("jarvis-f24-pilot-")
        newstate = state(new)
        assert all(v[2] == 0o600 for v in newstate[1].values())
        assert digest(new / "receipt.json") == a["TEST_PREPUBLICATION_RECEIPT"]
        _, out = run_case(recover_args(new, "0"*64), key, env, 2, ["INDEPENDENT_RECEIPT_MISMATCH"])
        assert restore not in out and recovered not in out
        run_case(recover_args(new, a["TEST_PREPUBLICATION_RECEIPT"]), key, env, 0, [restore, recovered, cleanup])
        assert state(old) == oldstate and state(new) == newstate
        assert (parent.stat().st_ino, parent.stat().st_mode) == pstat
        print("NATIVE_DELTA_POST_RENAME_NO_ACK=PASS", flush=True)
        print("NATIVE_DELTA_UNTRUSTED_RECEIPT_REFUSAL=PASS", flush=True)
        print("PASS_SCOPE_F24_NATIVE_COMPOSITION_DELTA=3/3", flush=True)
    assert not own.exists()
    print("OWN_TEST_SCRATCH_CLEANED", flush=True)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
