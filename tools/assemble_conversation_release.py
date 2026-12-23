"""Rebuild one private candidate from exact Git blobs. Never deploys, follows a ref or downloads."""
from __future__ import annotations
import argparse, gzip, hashlib, io, json, os, re, subprocess, tarfile
from pathlib import Path

HISTORICAL = '7f8706f5cbc5a4fd4dcab570ac5964370821c656'  # historical source, not a live-state fingerprint
REQUIRED = {'chat.py','app.js','style.css','index.html','install','bootstrap','ctl','p0_missions.py','p0_core.py','qualify_oracle_agentic.py','release_checks.py'}
def encoded(x): return (json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode()
def h(b): return hashlib.sha256(b).hexdigest()
def git(repo,*args):
    return subprocess.check_output(['git','--no-replace-objects','-C',str(repo),*args],env={**os.environ,'GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':os.devnull})
def build(repo, commit, out):
    if not re.fullmatch('[0-9a-f]{40}',commit) or git(repo,'cat-file','-t',commit).strip()!=b'commit': raise ValueError('full commit required')
    prefix='deploy/conversation/'
    entries={}
    for row in git(repo,'ls-tree','-rz',commit,'--',prefix).split(b'\0'):
        if not row: continue
        meta,p=row.decode().split('\t',1); mode,kind,oid=meta.split()
        name=p.removeprefix(prefix)
        if p==name or '/' in name or kind!='blob' or mode not in ('100644','100755'): raise ValueError('unsupported application member: '+p)
        entries['app/'+name]=(0o755 if mode=='100755' else 0o644,git(repo,'cat-file','blob',oid))
    if not REQUIRED.issubset({n.removeprefix('app/') for n in entries}): raise ValueError('missing application members')
    if entries['app/p0_core.py'][1] != git(repo,'show',commit+':jarvis/core.py'): raise ValueError('canonical core mismatch')
    entries['observe.py']=(0o644,git(repo,'show',commit+':evidence/oracle/conversation-2026-12-23/ops/observe.py'))
    lock = {
      'qwen.gguf':'217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14',
      'runtime.tgz':'263700393b5a0f3547ca313ef6040c25482b569dc6aa387bf5a8ecb9949b159e',
      'hermes.tgz':'c971defd8955161b63197c7b24b775c63b339630572416ea4ebb5baa46737803',
      'yaml.whl':'048f26d64245bae57a4f9ef6feb5b552a386830ef7a826f235ffb804c59efbba'}
    for d in lock.values():
        if not all(d.encode() in entries['app/'+n][1] for n in ('install','bootstrap')): raise ValueError('external pins disagree')
    manifest={'schema':1,'commit':commit,'tree':git(repo,'rev-parse',commit+'^{tree}').decode().strip(),'historical_reference':HISTORICAL,'external_archives':lock,'files':{n:{'mode':m,'bytes':len(b),'sha256':h(b)} for n,(m,b) in sorted(entries.items())}}
    raw=encoded(manifest); entries['release.json']=(0o644,raw)
    with out.open('xb') as f, gzip.GzipFile(filename='',mode='wb',mtime=0,fileobj=f) as gz, tarfile.open(fileobj=gz,mode='w',format=tarfile.USTAR_FORMAT) as tar:
        for name,(mode,data) in sorted(entries.items()):
            member=tarfile.TarInfo(name); member.mode=mode;member.size=len(data);member.mtime=0;member.uid=member.gid=0
            tar.addfile(member,io.BytesIO(data))
    return {'commit':commit,'tree':manifest['tree'],'files':len(manifest['files']),'archive_sha256':h(out.read_bytes()),'manifest_sha256':h(raw),'status':'BUILT_OFFLINE_NOT_DEPLOYED','builder_python':__import__('sys').version.split()[0],'zlib':__import__('zlib').ZLIB_RUNTIME_VERSION}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('repo',type=Path);p.add_argument('commit');p.add_argument('output',type=Path);a=p.parse_args()
    print(json.dumps(build(a.repo,a.commit,a.output),sort_keys=True))
