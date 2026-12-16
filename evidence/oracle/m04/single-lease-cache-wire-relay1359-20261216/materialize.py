import base64, hashlib, json
from pathlib import Path
root = Path(__file__).resolve().parent
pins = []
for manifest in ("pins1.json", "pins2.json"):
    pins.extend(json.loads((root / manifest).read_text()))
assert len(pins) == 11 and len({p["path"] for p in pins}) == 11
for p in pins:
    path = root / p["path"]
    raw = base64.b64decode(p["base64"])
    sha = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    assert sha == p["sha"], (p["path"], sha, p["sha"])
    with path.open("xb") as f:
        f.write(raw)
    print("PIN", p["path"], sha, flush=True)
print("PINS=11/11", flush=True)
