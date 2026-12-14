import sys, subprocess, hashlib, pathlib, json, os
p=pathlib.Path('.'); print('PYTHON',sys.version.split()[0], 'PID',os.getpid())
def blob(b): return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
assert blob(p.joinpath('baseline.py').read_bytes())=='0c1883c73ccdda879b99e98b65f68dc40e4faf1b'
assert blob(p.joinpath('candidate.py').read_bytes())=='81d557b574e40400064b74b05b1d91d49113bde4'
expect={'cold.log':('876704a4fc8f733312dc3bd224f52d2f6146b3d4',0,0),'prefix-zero.log':('82c0352e6bc38d0415ef86f4a8bce4f45b3c74a9',2,3),'qa-direct.log':('497538d8f034d6b2c9fe1e2046cf9ed959b1bb72',0,0),'compact.log':('87963b694f958df967872625fbd3eb7d4b52f742',0,0)}
for name,(pin,strict,partial) in expect.items():
    assert blob(p.joinpath(name).read_bytes())==pin
    for opt,exp in [(False,strict),(True,partial)]:
        flags=['--expected-blob',pin]+(['--allow-partial-failed'] if opt else [])
        runs=[subprocess.run([sys.executable,'-I','-B',src,name,*flags],capture_output=True,check=False) for src in ('baseline.py','candidate.py')]
        a,b=runs
        print(name,'partial='+str(opt),'exit',a.returncode,b.returncode,'out',blob(b.stdout),'err',blob(b.stderr),flush=True)
        assert (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
        assert b.returncode==exp,(name,opt,b.stderr)
        if b.returncode in (0,3):
            x=json.loads(b.stdout); assert x['source_blob']==pin and x['qualified'] is False
            print('  route',x['route_exit'],'wall_s',x['wall_s'],'http_wall_s',x['http_wall_s'],'native_totals',x['native_totals'],'status',x.get('status'),'model',x['phases'].get('model_child',{}).get('terminal'))
            if name=='cold.log': assert x['route_exit']==0 and len(x['requests'])==2 and x['native_totals'] is not None
            if name=='prefix-zero.log': assert x['route_exit']==55 and x['status']=='PARTIAL_FAILED_ARCHIVE' and x['native_totals'] is None and x['http_wall_s'] is None and x['incomplete_phases']==['model_child','hermes_dev']
            if name=='qa-direct.log': assert x['route_exit']==226 and 'model_child' not in x['phases'] and x['native_totals'] is None
            if name=='compact.log': assert x['route_exit']==41 and x['phases']['model_child']['terminal']=='FAIL' and x['native_totals'] is None
        else: assert not b.stdout and b.stderr.startswith(b'BLOCK_ARCHIVE: ')
print('PASS_SCOPE_M01_TIMING_RAW_ARCHIVE_COMPATIBILITY_4_CASES: 16 CLI; 8 exact comparisons; no new native run')
