import ast,base64,hashlib,json,pathlib
root=pathlib.Path(__file__).resolve().parent
tree=ast.parse((root/'materialize.py').read_text())
pins=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='pins' for t in n.targets))
extra={'tests/test_m04_controller.py':'43f6e9932978bd11615ab3aac63110edcd11d27c','tests/test_m04_github_reader.py':'2ef949d8ada1b226f8c357cbaad5feada4faac18'}
for i,(path,pin) in enumerate(extra.items(),9):
    x=json.loads((root/f'input-{i}.json').read_text())
    assert x['path']==path and x['sha']==pin
    b=base64.b64decode(''.join(x['base64'].split()),validate=True)
    assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==pin
    with (root/path).open('xb') as f:f.write(b)
pins.update(extra)
for path,pin in pins.items():
    b=(root/path).read_bytes()
    assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==pin
    print('PIN',path,pin,len(b),flush=True)
print('PIN_RESULT=11/11',flush=True)
