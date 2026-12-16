import base64, hashlib, json, pathlib
root=pathlib.Path(__file__).resolve().parent
pins={
'jarvis/__init__.py':'0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51',
'jarvis/core.py':'c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601',
'jarvis/model.py':'7bb5dae15b35432b3efdf552f57cdeb5cb0722b4',
'jarvis/memory.py':'74fe8113f3512d58450d3342d33ed8cdaebd8d56',
'jarvis/github_document.py':'2f217d42895268b0c5db85541fe0c1342349d387',
'tests/test_m04_github_reader.py':'2ef949d8ada1b226f8c357cbaad5feada4faac18',
'jarvis/m04_controller.py':'b0c5134c6f6ba021173e894953e874b3056a29ab',
'jarvis/hermes_document.py':'c23e7d688a330862a7617a2e52765e6b1a83c19a',
'tests/test_m04_controller.py':'43f6e9932978bd11615ab3aac63110edcd11d27c',
'tests/test_m04_projection_controller.py':'c866f6f65bff21f01abed3d7513b81d9db1de047',
'tests/test_m04_mission_budget.py':'d121edabb9377af46eea9ad3a157428781b7ae31',
}
for i,(path,pin) in enumerate(pins.items()):
    x=json.loads((root/f'input-{i}.json').read_text())
    assert x['path']==path and x['sha']==pin
    data=base64.b64decode(x['base64'])
    assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==pin
    target=root/path
    if target.exists(): assert target.read_bytes()==data
    else: target.write_bytes(data)
    print('PIN',path,pin,len(data),flush=True)
print('PIN_RESULT=11/11',flush=True)
