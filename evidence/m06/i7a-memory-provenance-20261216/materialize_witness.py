import gzip, hashlib
from pathlib import Path
archive = Path("witness.py.gz")
target = Path("witness.py")
data = gzip.decompress(archive.read_bytes())
expected = "2ab1cdf2129f8ba08395a4e7994146212981e4b5240e41ec4cde1fbc46ad46d5"
actual = hashlib.sha256(data).hexdigest()
if actual != expected:
    raise SystemExit("WITNESS_SHA256_MISMATCH")
target.write_bytes(data)
print("MATERIALIZED_WITNESS_SHA256=" + actual)
