"""Compose already-acquired local source inputs in a NEW private scratch only.
No network, toolchain extraction, sudo, service, or STAGE_PASS publication.
The caller must establish the actual local origin, resource envelope and authority.
"""
import hashlib
import os
import pathlib
import stat
import subprocess
import sys

SLICE_BLOB = 'a9c7c3ad08026dd35d0c023a43e39fdafccee2eb'
OVERLAY_BLOB = 'ce7e09d3c34effc2911538413b8a71acb1799d30'
PINS = {
    'apps/desktop/src/app/chat/index.tsx': ('fe0b30ebf55962c05ca29f1a8b80f9725fde60cc','4a0f70ceabe693a3181643c594d12cc9d3ff994d'),
    'apps/desktop/src/app/chat/runtime-backfill.test.tsx': ('1a04b502c9270ecaaeb9c5c569fe60ac0796ec49','214b2525012be5547284536d551f05f3594c5280'),
    'apps/desktop/src/entry.ts': ('dbd20e5109416b7618fe1f064aa792c3a24d2481','d0f0a4cffdccb901c4428f04d27945bd99b64cf7'),
    'hermes_cli/web_server_dashboard.py': ('d7f276a6d8c14988562025a7b43cce511faeead1','a1ff84bd5dac4cdd3a1c7de9178140fd52d757b3'),
    'apps/desktop/src/app/shell/m05-consultation-core.ts': (None,'a27405c205f2ee66993ca49c2ca33c897a53b888'),
    'apps/desktop/src/app/shell/m05-consultation-view.tsx': (None,'29b28f2e1e67da7512d2a2b55f406efa02ed7488'),
    'apps/desktop/src/app/shell/m05-consultation-view.test.tsx': (None,'1c82e25de821b0bf2d18583c82b6eb4eaf84875a'),
    'apps/desktop/src/app/shell/m05-consultation-projection.fixture.json': (None,'979100eaf07db4b9183ea510e83e01c0e26cbf1e'),
    'scripts/vitest-worker-slots.mjs': ('ea42a1a3611b5113f7d9138a7c8d5652605605b7','ea42a1a3611b5113f7d9138a7c8d5652605605b7'),
}


def blob(data):
    return hashlib.sha1(('blob '+str(len(data))+'\0').encode()+data).hexdigest()


def read_pinned(path, expected, limit=1048576):
    fd = os.open(path, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_size>limit:
            raise ValueError('BLOCK_INPUT_TYPE_OR_SIZE')
        data = f.read(limit+1)
    if len(data)!=s.st_size or blob(data)!=expected:
        raise ValueError('BLOCK_INPUT_PIN '+str(path))
    return data


def check_pins(src, pins, side):
    for rel, pair in pins.items():
        p = src/rel
        if p.resolve()!=p:
            raise ValueError('BLOCK_SOURCE_SYMLINK '+rel)
        expected = pair[side]
        if expected is None:
            if p.exists() or p.is_symlink():
                raise ValueError('BLOCK_NEW_PATH_COLLISION '+rel)
        else:
            read_pinned(p, expected)


def apply_overlay(src, raw, expected, pins):
    if blob(raw)!=expected:
        raise ValueError('BLOCK_OVERLAY_PIN')
    check_pins(src,pins,0)
    env = {'PATH':'/usr/bin:/bin','HOME':str(src.parent),'LC_ALL':'C',
           'GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null',
           'GIT_OPTIONAL_LOCKS':'0','GIT_CEILING_DIRECTORIES':str(src.parent),
           'GIT_TERMINAL_PROMPT':'0','GIT_NO_LAZY_FETCH':'1'}
    args = ['/usr/bin/git','--no-optional-locks','apply','--whitespace=nowarn']
    subprocess.run(args+['--check','-'],cwd=src,env=env,input=raw,timeout=30,check=True)
    subprocess.run(args+['-'],cwd=src,env=env,input=raw,timeout=30,check=True)
    check_pins(src,pins,1)


def inventory(src):
    count=total=0
    for p in src.rglob('*'):
        s=p.lstat()
        if stat.S_ISREG(s.st_mode):
            count+=1;total+=s.st_size
        elif not stat.S_ISDIR(s.st_mode):
            raise ValueError('BLOCK_UNEXPECTED_SOURCE_TYPE')
    return count,total


def prepare(scratch, archive, slicer, overlay):
    scratch=pathlib.Path(scratch)
    if not scratch.is_absolute() or scratch.resolve()!=scratch or os.geteuid()==0:
        raise ValueError('BLOCK_NOT_PRIVATE_NONROOT_STAGE')
    s=scratch.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.geteuid() or stat.S_IMODE(s.st_mode)!=0o700:
        raise ValueError('BLOCK_NOT_PRIVATE_NONROOT_STAGE')
    src=scratch/'src'
    if src.exists() or src.is_symlink():
        raise ValueError('BLOCK_PREEXISTING_SOURCE')
    code=read_pinned(slicer,SLICE_BLOB).decode('utf-8')
    raw=read_pinned(overlay,OVERLAY_BLOB)
    subprocess.run([sys.executable,'-I','-B','-c',code,str(archive),str(src)],
                   cwd=scratch,timeout=90,check=True)
    apply_overlay(src,raw,OVERLAY_BLOB,PINS)
    actual=inventory(src)
    if actual!=(6747,81538600):
        raise ValueError('BLOCK_FINAL_SOURCE_INVENTORY '+repr(actual))
    print('PASS_M05_SOURCE_OVERLAY_ONLY',actual,'PINS',len(PINS),flush=True)


if __name__=='__main__':
    if len(sys.argv)!=5:
        raise SystemExit('usage: m05_prepare_source_only.py NEW_PRIVATE_SCRATCH LOCAL_ARCHIVE PINNED_SLICER PINNED_OVERLAY')
    prepare(*sys.argv[1:])
