"""R08 DEV-only: reproduce the exact V3 test from archived witness bytes."""
import base64
import gzip
import hashlib
import pathlib
import subprocess
import sys
import tempfile

PINS = {
    "witness.py.gz.b64": "049c07837803d0a1419c5fc234ee77344799d9f0748610dbc440e83f03fe738b",
    "witness.py": "fe8ace013a9e05aefad4bc93a61f6b5de639e176d95e8be5274a64239fe82746",
    "provenance_runner_v3.py": "935f4347ff794f5ed9e0559f8edce1d2695bc0ba9d65ddf39bc44b99cada73cf",
    "test_science_input_shape.py": "18c1c2188419afa9c3e580d520131a2c757807f3a27b59448169074a1929e24e",
}


def verify(name, data):
    sha = hashlib.sha256(data).hexdigest()
    if sha != PINS[name]:
        raise ValueError(f"PIN_MISMATCH {name}: {sha}")
    print(f"PIN_OK {name} sha256={sha} bytes={len(data)}", flush=True)
    return data


def main(root):
    archive = verify("witness.py.gz.b64", (root / "witness.py.gz.b64").read_bytes())
    decoded = verify("witness.py", gzip.decompress(base64.b64decode(archive, validate=True)))
    runner = verify("provenance_runner_v3.py", (root / "provenance_runner_v3.py").read_bytes())
    tests = verify("test_science_input_shape.py", (root / "test_science_input_shape.py").read_bytes())
    with tempfile.TemporaryDirectory(prefix="r08-v3-materialized-") as temp:
        scratch = pathlib.Path(temp)
        for name, data in [("witness.py", decoded), ("provenance_runner_v3.py", runner), ("test_science_input_shape.py", tests)]:
            (scratch / name).write_bytes(data)
        print("MATERIALIZED_IN_FRESH_SCRATCH; Python", sys.version.split()[0], flush=True)
        result = subprocess.run([sys.executable, "-I", "-B", "-S", "provenance_runner_v3.py"], cwd=scratch, env={}, timeout=30, check=False)
        print(f"PROCESS_EXIT={result.returncode}", flush=True)
    return result.returncode


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -I -B -S materialize_and_run.py SOURCE_DIRECTORY")
    try:
        raise SystemExit(main(pathlib.Path(sys.argv[1])))
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"REJECTED {exc}", file=sys.stderr)
        raise SystemExit(2)
