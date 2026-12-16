#!/usr/bin/env python3
"""R08 origin-calibration witness loader; verify payload before execution."""
import base64
import gzip
import hashlib
from pathlib import Path

payload_path = Path(__file__).with_name("witness.py.gz.b64")
payload = gzip.decompress(base64.b64decode(payload_path.read_text(encoding="ascii").strip()))
expected = "374bb3c4deca0b9f9ebc22fd7cbc0efcdf4cc653106b0215fd36d2407093767f"
actual = hashlib.sha256(payload).hexdigest()
if actual != expected:
    raise SystemExit("PAYLOAD_SHA256_MISMATCH")
print("PAYLOAD_SHA256_VERIFIED=" + actual)
exec(compile(payload.decode("utf-8"), "embedded_origin_calibration.py", "exec"), {"__name__": "__main__"})
