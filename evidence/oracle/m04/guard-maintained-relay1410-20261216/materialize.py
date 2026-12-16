import base64, hashlib, json
from pathlib import Path
root=Path(__file__).resolve().parent
pins=[json.loads((root/f"pin-{i}.json").read_text()) for i in range(7)]
assert len({p["path"] for p in pins})==7
for p in pins:
    raw=base64.b64decode("".join(p["base64"].split()),validate=True)
    sha=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
    assert sha==p["sha"], (p["path"],sha,p["sha"])
    with (root/p["path"]).open("xb") as f:f.write(raw)
    print("PIN",p["path"],sha,len(raw),flush=True)
print("PINS=7/7",flush=True)
