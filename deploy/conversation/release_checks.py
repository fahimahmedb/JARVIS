"""Read-only integrity of the staged runtime, not a test of service installation or authority."""
from __future__ import annotations
import hashlib, json, re, stat, tarfile, zipfile
from pathlib import Path, PurePosixPath

def hash_stream(f):
    digest=hashlib.sha256()
    for part in iter(lambda:f.read(1024*1024),b''):digest.update(part)
    return digest.hexdigest()
def hash_file(path):
    with path.open('rb') as f:return hash_stream(f)
def require(cond,tag):
    if not cond: raise ValueError(tag)
def verify_app(root,manifest_sha,commit):
    path=root/'release.json'
    require(re.fullmatch('[0-9a-f]{64}',manifest_sha) and re.fullmatch('[0-9a-f]{40}',commit),'missing independent release pins')
    raw=path.read_bytes();require(hashlib.sha256(raw).hexdigest()==manifest_sha,'manifest mismatch')
    m=json.loads(raw);require(m['schema']==1 and m['commit']==commit,'commit mismatch')
    current={x.relative_to(root).as_posix() for x in (root/'app').rglob('*')}
    require(current=={n for n in m['files'] if n.startswith('app/')} and set(m['files'])-current <= {'observe.py'},'application file set mismatch')
    for n,entry in m['files'].items():
        x=root/n;mode=x.lstat().st_mode
        require(stat.S_ISREG(mode) and stat.S_IMODE(mode)==entry['mode'] and x.stat().st_size==entry['bytes'] and hash_file(x)==entry['sha256'],'application mismatch: '+n)
    return m

def verify_externals(root, manifest):
    # Expensive (incl. weights): no inference and no downloads. Runtime root is private and
    # must stay quiescent/immutable for the whole measurement. Never trust an archive alone.
    for name,pin in manifest['external_archives'].items():
        require(hash_file(root/name)==pin,'external archive mismatch: '+name)
    def safe(n):
        p=PurePosixPath(n)
        require(not p.is_absolute() and '..' not in p.parts,'unexpected archive path')
        return p.parts
    def equal(x,f):
        require(x.is_file() and not x.is_symlink() and hash_file(x)==hash_stream(f),'extracted bytes differ: '+x.name)
    def inventory(base, expected):
        # A transported tree must have no additional runnable files, bytecode, links or data.
        actual={x.relative_to(base).as_posix() for x in base.rglob('*') if x.is_symlink() or not x.is_dir()}
        require(actual==expected,'unexpected or missing files in '+base.name)
    for name, dirname in [('runtime.tgz','llama-b11742'),('hermes.tgz','hermes')]:
        base=root/dirname; expected=set()
        with tarfile.open(root/name,'r:gz') as arc:
            for member in arc:
                parts=safe(member.name)
                if member.isdir():continue
                require(len(parts)>1,'archive layout mismatch')
                n='/'.join(parts[1:]);require(n not in expected,'duplicate archive member');expected.add(n)
                f=base/n
                if member.issym():
                    require(f.is_symlink() and str(f.readlink())==member.linkname and f.resolve().is_relative_to(base.resolve()),'archive link mismatch')
                else:
                    require(member.isfile(),'unexpected archive member type')
                    with arc.extractfile(member) as source:equal(f,source)
        inventory(base,expected)
    base=root/'deps';expected=set()
    with zipfile.ZipFile(root/'yaml.whl') as arc:
        for info in arc.infolist():
            safe(info.filename)
            if info.is_dir():continue
            require(info.filename not in expected,'duplicate wheel member');expected.add(info.filename)
            with arc.open(info) as source:equal(base/info.filename,source)
    inventory(base,expected)
