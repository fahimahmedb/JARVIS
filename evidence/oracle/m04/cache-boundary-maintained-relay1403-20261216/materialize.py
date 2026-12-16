import pathlib, json, base64, hashlib
root=pathlib.Path(__file__).resolve().parent
expected={
"jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
"jarvis/core.py":"c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
"jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
"jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56",
"jarvis/github_document.py":"2f217d42895268b0c5db85541fe0c1342349d387",
"tests/test_m04_github_reader.py":"2ef949d8ada1b226f8c357cbaad5feada4faac18",
"tests/test_m04_transport_boundaries.py":"9403c5426c54dcf934203cf04a8487764fc3e7a4"}
verified={}
for p in sorted(root.glob("pin-*.json")):
    row=json.loads(p.read_text())
    path=row["path"]
    assert path in expected and path not in verified and row["sha"]==expected[path]
    raw=base64.b64decode("".join(row["base64"].split()),validate=True)
    sha=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
    assert sha==expected[path],(path,sha)
    (root/path).write_bytes(raw)
    assert (root/path).read_bytes()==raw
    verified[path]=sha
    print("PIN",path,sha,len(raw),flush=True)
assert verified==expected
print("PINS=7/7",flush=True)
