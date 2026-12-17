"""Verify staged source before importing it. No owner/config state read."""
import hashlib
import json
from pathlib import Path
import runpy
import stat
import os
import sys

r=Path(__file__).resolve().parent
assert r.parent==Path("/tmp") and r.name.startswith("m05-iphone-ready.")
assert r.stat().st_uid==os.geteuid() and not r.stat().st_mode&0o077
m=r/"fixture-sha256s.json"
assert m.resolve()==m and stat.S_ISREG(m.lstat().st_mode)
b=m.read_bytes()
assert hashlib.sha256(b).hexdigest()==os.environ.get("JARVIS_M05_CODE_SHA256")
n=json.loads(b)
actual={str(f.relative_to(r)) for f in r.rglob("*.py")} - {"verified-bootstrap.py"}
assert actual==set(n)
for k,v in n.items():
    f=r/k
    assert f.resolve()==f and stat.S_ISREG(f.lstat().st_mode) and f.stat().st_uid==os.geteuid()
    assert hashlib.sha256(f.read_bytes()).hexdigest()==v
p=r/"dev/m05/lease-readback"
sys.path[:0]=[str(r),str(p)]
runpy.run_path(str(p/"owner_isolated_iphone_trial.py"),run_name="__main__")
