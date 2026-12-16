#!/usr/bin/env python3
"""R08 G01 isolated witness loader; payload hash checked before execution."""
import base64
import gzip
import hashlib
from pathlib import Path

payload_path = Path(__file__).with_name("witness.py.gz.b64")
payload = gzip.decompress(base64.b64decode(payload_path.read_text(encoding="ascii").strip()))
expected = "4597509dd78637d9aae07f340847b3da572dfa941f68297e092f1fa6e2aa8ee2"
actual = hashlib.sha256(payload).hexdigest()
if actual != expected:
    raise SystemExit("PAYLOAD_SHA256_MISMATCH")
print("PAYLOAD_SHA256_VERIFIED=" + actual)
exec(compile(payload.decode("utf-8"), "embedded_witness.py", "exec"), {"__name__": "__main__"})
