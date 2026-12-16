import base64, hashlib, json, pathlib
root = pathlib.Path(__file__).resolve().parent
pins = {
    'jarvis/__init__.py':'0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51',
    'jarvis/core.py':'c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601',
    'jarvis/model.py':'7bb5dae15b35432b3efdf552f57cdeb5cb0722b4',
    'jarvis/memory.py':'74fe8113f3512d58450d3342d33ed8cdaebd8d56',
    'jarvis/github_document.py':'2f217d42895268b0c5db85541fe0c1342349d387',
    'jarvis/hermes_document.py':'c23e7d688a330862a7617a2e52765e6b1a83c19a',
    'jarvis/m04_controller.py':'b0c5134c6f6ba021173e894953e874b3056a29ab',
    'tests/test_m04_controller_scope.py':'5dd42cf924c594c129e59500ac64426c13f14d71',
    'tests/test_m04_supervisor_scope_composition.py':'3f69ac128909f9af09475f331a3a9ebdf8a8c971',
}
for i,(path,pin) in enumerate(pins.items()):
    x=json.loads((root/f'input-{i}.json').read_text())
    assert x['path']==path and x['sha']==pin
    data=base64.b64decode(''.join(x['base64'].split()), validate=True)
    actual=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
    assert actual==pin,(path,actual,pin)
    target=root/path
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('xb') as f:
        f.write(data)
    assert target.read_bytes()==data
    print('PIN',path,pin,len(data),flush=True)
print('PIN_RESULT=9/9',flush=True)
