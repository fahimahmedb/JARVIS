import base64, hashlib, json, pathlib, sys
root=pathlib.Path(__file__).resolve().parent
pins={
'jarvis/__init__.py':'0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51',
'jarvis/core.py':'c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601',
'jarvis/model.py':'7bb5dae15b35432b3efdf552f57cdeb5cb0722b4',
'jarvis/memory.py':'74fe8113f3512d58450d3342d33ed8cdaebd8d56',
'jarvis/github_document.py':'2f217d42895268b0c5db85541fe0c1342349d387',
'tests/test_m04_github_reader.py':'2ef949d8ada1b226f8c357cbaad5feada4faac18',
}
for i,(path,expected) in enumerate(pins.items()):
    x=json.loads((root/f'input-{i}.json').read_text())
    assert x['path']==path and x['sha']==expected
    data=base64.b64decode(x['base64'])
    actual=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
    assert actual==expected,(path,actual,expected)
    target=root/path
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(data)
    print('PIN',path,actual,len(data),flush=True)
for path in ('home','tmp'):
    (root/path).mkdir(exist_ok=True)
print('PIN_RESULT=6/6',flush=True)
