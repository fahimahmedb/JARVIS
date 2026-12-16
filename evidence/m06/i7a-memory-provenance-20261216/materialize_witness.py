import gzip, hashlib
from pathlib import Path
archive = Path("witness.py.gz")
target = Path("witness.py")
data = gzip.decompress(archive.read_bytes())
expected = "f7b7858e2a3d77df31fa612b63bb1e4b4ff3bfafcfb8f4e42a8afd42af5e0aa2"
actual = hashlib.sha256(data).hexdigest()
if actual != expected:
    raise SystemExit("WITNESS_SHA256_MISMATCH")
target.write_bytes(data)
print("MATERIALIZED_WITNESS_SHA256=" + actual)
