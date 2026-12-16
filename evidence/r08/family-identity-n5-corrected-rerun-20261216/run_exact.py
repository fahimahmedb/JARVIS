from datetime import datetime, timezone
from hashlib import sha1, sha256
from pathlib import Path
import json
import platform
import shutil
import subprocess
import sys
import time

root = Path(__file__).resolve().parent

def pins(path):
    data = path.read_bytes()
    return {
        "bytes": len(data),
        "sha256": sha256(data).hexdigest(),
        "git_blob_sha1": sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest(),
    }

expected = {
    "prereg": {"sha256": "4a39c2183ad1fe3a2f8482465cbf56c3d812df9dfc25582e73acdb01ac43630c", "git_blob_sha1": "3c1eeeddaff6f745bfe8d92f895bdcf3e0ce4d47"},
    "original": {"sha256": "bdbe476d7c7df769db065dee6d8cdee552d1585e2cf1a417391e8703382de897", "git_blob_sha1": "a404cfec44a17f29ac5d61eeca6e2fcecdd86a5f"},
}
source_before = {"prereg": pins(root / "PRE_REGISTERED.md"), "original_runner": pins(root / "original_runner.py")}
corrected_before = pins(root / "family_identity_challenge_n5_corrected.py")
assert source_before["prereg"]["sha256"] == expected["prereg"]["sha256"]
assert source_before["prereg"]["git_blob_sha1"] == expected["prereg"]["git_blob_sha1"]
assert source_before["original_runner"]["sha256"] == expected["original"]["sha256"]
assert source_before["original_runner"]["git_blob_sha1"] == expected["original"]["git_blob_sha1"]
assert not (root / "RESULTS.json").exists()

python = shutil.which("python3")
assert python is not None
command = [python, "-I", "-B", "-S", "family_identity_challenge_n5_corrected.py"]
start_utc = datetime.now(timezone.utc).isoformat(timespec="microseconds")
start_mono = time.monotonic_ns()
proc = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False)
end_mono = time.monotonic_ns()
end_utc = datetime.now(timezone.utc).isoformat(timespec="microseconds")
source_after = {"prereg": pins(root / "PRE_REGISTERED.md"), "original_runner": pins(root / "original_runner.py")}
corrected_after = pins(root / "family_identity_challenge_n5_corrected.py")
result_path = root / "RESULTS.json"
assert source_after == source_before
assert corrected_after == corrected_before
assert proc.returncode == 0, (proc.returncode, proc.stderr, proc.stdout)
assert proc.stderr == "", proc.stderr
assert result_path.exists()
result_data = json.loads(result_path.read_text(encoding="utf-8"))
assert result_data["tests"] == {"passed": 8, "failed": 0}, result_data["tests"]
assert result_data["historical_n5"]["fn"] == 2 and result_data["historical_n5"]["fp"] == 1
assert result_data["corrected_n5"]["fn"] == 3 and result_data["corrected_n5"]["fp"] == 1
assert result_data["corrected_n5"]["false_negatives"] == ["zero-width", "homoglyph", "semantic"]
assert result_data["corrected_n5"]["false_positives"] == ["case-sensitive-distinct"]
assert all(result_data["corrected_scores"][m]["fn"] > 0 or result_data["corrected_scores"][m]["fp"] > 0 for m in ("N0","N1","N2","N3","N4","N5"))

print("STATUS=PASS_SCOPE_N5_PRE_REGISTRATION_ALIGNMENT_REPRODUCED")
print("COMMAND=python3 -I -B -S family_identity_challenge_n5_corrected.py")
print(f"PYTHON={platform.python_version()} EXECUTABLE={python}")
print(f"PLATFORM={platform.platform()}")
print(f"UNICODE={result_data['runtime']['unicode']}")
print(f"START_UTC_PRODUCER={start_utc}")
print(f"END_UTC_PRODUCER={end_utc}")
print(f"ELAPSED_MONOTONIC_NS={end_mono - start_mono}")
print(f"EXIT_CODE={proc.returncode}")
print(f"STDERR_BYTES={len(proc.stderr.encode())}")
print(f"PREREG_BEFORE={source_before['prereg']}")
print(f"PREREG_AFTER={source_after['prereg']}")
print(f"ORIGINAL_RUNNER_BEFORE={source_before['original_runner']}")
print(f"ORIGINAL_RUNNER_AFTER={source_after['original_runner']}")
print(f"CORRECTED_RUNNER_BEFORE={corrected_before}")
print(f"CORRECTED_RUNNER_AFTER={corrected_after}")
print(f"DIFF_SHA256={sha256((root / 'DIFF.patch').read_bytes()).hexdigest()}")
print(f"RESULTS={pins(result_path)}")
print(f"STDOUT_SHA256={sha256(proc.stdout.encode()).hexdigest()}")
print("ASSERTIONS=8 PASSED; 0 FAILED")
print("CLOCK_ATTESTATION=UNKNOWN_HOST_CLOCK_ONLY")
print("MATRIX=6_METHODS_9_SYNTHETIC_PAIRS; NO_CANDIDATE_ZERO_FN_AND_ZERO_FP")
