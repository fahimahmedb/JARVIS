"""Offline source-only staging candidate. No downloads, privileges or service launch."""
import hashlib, os, pathlib, stat, sys, tarfile

COMMIT = '750c82d8c6ea29fe0d431cd71d4baef86692eb64'
PREFIX = 'hermes-agent-'+COMMIT
TREES = {
    'apps/desktop':'7a0d09b88755d402872742604ce4459c23914601',
    'apps/shared':'953dbcc9ef16361e51e30e06aa0fc8d01739e5f3',
    'scripts/build':'784882e606e7cd2ddadca1f37e45885a6e8fa7bc',
}
FILES = {
    'package.json':'ebc8b4c834a6e571a9fbb08f54ff124b31feeafd',
    'pnpm-lock.yaml':'53bac5be9a3c0a489db78b92190923c03735937d',
    'pnpm-workspace.yaml':'086ee1e91c0084de4e18b19b68dc02f825474655',
    '.npmrc':'c1519f67911da01be2a4bc4d43dd74d17bf5e45e',
    'pm/lock.json':'aebdcea15058750a7eb82f92b0c16e479fe474ac',
    'scripts/vitest-worker-slots.mjs':'ea42a1a3611b5113f7d9138a7c8d5652605605b7',
    'hermes_cli/web_server_dashboard.py':'d7f276a6d8c14988562025a7b43cce511faeead1',
    'hermes_cli/dashboard_auth/routes.py':'309d84f4c723cc3a838b028af668f71062c55705',
    'hermes_cli/dashboard_auth/middleware.py':'d3178caf4a6073211e63bbca012712f6702227f9',
    'hermes_cli/web_server_surface.py':'9d16817952d0e4e95a19bdcda94690bb17d2fabe',
    'hermes_cli/dashboard_auth/cookies.py':'4e3bfee0f5e090f0f502ac2e079e9f633a1a6a5e',
    'hermes_cli/dashboard_auth/refresh_singleflight.py':'ce37a6c1e8ea20076f9f14876365174131f282b6',
    'hermes_cli/dashboard_auth/request_utils.py':'aa4085c9b64efb56fbdd04c62e28f38c44e7995c',
}
# Historical export differences: normalize only these names and only to exact Git blobs.
NORMALIZE = {
    'apps/desktop/scripts/stage-msix-update.ps1':('18336503ed0b15e7a39409859b91a8eff511c03b',7077),
    'apps/desktop/scripts/update-relaunch-waiter.ps1':('7aadc326c41bcf954c58d5896a860843d185bfa6',7294),
    'apps/desktop/scripts/verify-signed-payloads.ps1':('fc486d119cbb6946c9824f89709acdad8b406aa6',1651),
    'scripts/build/windows-deps.ps1':('35c5c171937ce54260a6eb2176c3d4096d317682',1999),
}
FILE_COUNT = 6749
SOURCE_BYTES = 81612468
ACQUISITION_CAP = 95000000


def object_id(kind, data):
    return hashlib.sha1((kind+' '+str(len(data))+'\0').encode()+data).hexdigest()


def tree_id(root):
    rows = []
    for p in root.iterdir():
        st = p.lstat()
        name = os.fsencode(p.name)
        if stat.S_ISDIR(st.st_mode):
            mode, digest, key = b'40000', tree_id(p), name+b'/'
        elif stat.S_ISREG(st.st_mode) and not st.st_mode&0o111:
            mode, digest, key = b'100644', object_id('blob',p.read_bytes()), name
        else:
            raise ValueError('NONCANONICAL_SOURCE_TYPE')
        rows.append((key,mode+b' '+name+b'\0'+bytes.fromhex(digest)))
    return object_id('tree',b''.join(row for _,row in sorted(rows)))


def source_slice(archive, dest, *, prefix, trees, files, normalize, count, size):
    archive, dest = pathlib.Path(archive), pathlib.Path(dest)
    a = archive.lstat()
    if not stat.S_ISREG(a.st_mode) or a.st_size>ACQUISITION_CAP:
        raise ValueError('SOURCE_ARCHIVE_TYPE_OR_CAP')
    if not stat.S_ISDIR(dest.parent.lstat().st_mode):
        raise ValueError('DEST_PARENT_TYPE')
    dest.mkdir(mode=0o700)  # fresh only; never overwrite or adopt a previous stage
    seen = set(); written = 0; normalized = []
    with tarfile.open(archive,mode='r|gz') as tar:
        for member in tar:
            parts = member.name.rstrip('/').split('/')
            if not parts or parts[0]!=prefix or any(x in ('','.','..') or '\\' in x for x in parts):
                raise ValueError('ARCHIVE_PATH_OR_PREFIX')
            if len(parts)==1:
                if not member.isdir():raise ValueError('ARCHIVE_ROOT_TYPE')
                continue
            rel = '/'.join(parts[1:])
            if rel not in files and not any(rel==root or rel.startswith(root+'/') for root in trees):
                continue
            if rel in seen:raise ValueError('DUPLICATE_SELECTED_ENTRY')
            seen.add(rel)
            target = dest.joinpath(*parts[1:])
            if member.isdir():
                if rel in files:raise ValueError('FILE_IS_DIRECTORY')
                target.mkdir(mode=0o700,parents=True,exist_ok=True)
                continue
            if not member.isreg() or member.mode&0o111:
                raise ValueError('NONCANONICAL_SOURCE_TYPE')
            allowance = normalize.get(rel,('',0))[1]
            if member.size<0 or member.size>size-written+allowance:
                raise ValueError('SELECTED_SOURCE_CAP')
            if rel in normalize and member.size>2*allowance:
                raise ValueError('NORMALIZATION_SIZE')
            with tar.extractfile(member) as f:
                data = f.read(member.size+1)
            if len(data)!=member.size:raise ValueError('SHORT_ARCHIVE_MEMBER')
            if rel in normalize:
                expected,n = normalize[rel]
                if object_id('blob',data)!=expected:
                    data = data.replace(b'\r\n',b'\n')
                    if len(data)!=n or object_id('blob',data)!=expected:
                        raise ValueError('NORMALIZATION_PIN')
                    normalized.append(rel)
            if rel in files and object_id('blob',data)!=files[rel]:
                raise ValueError('LOOSE_FILE_PIN')
            written += len(data)
            if written>size:raise ValueError('SELECTED_SOURCE_CAP')
            target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            with target.open('xb') as f:f.write(data)
    actual = [p for p in dest.rglob('*') if p.is_file()]
    if len(actual)!=count or written!=size or sum(p.stat().st_size for p in actual)!=size:
        raise ValueError('SOURCE_COUNT_OR_BYTES')
    for rel,expected in trees.items():
        if tree_id(dest/rel)!=expected:raise ValueError('TREE_PIN '+rel)
    for rel,expected in files.items():
        if object_id('blob',(dest/rel).read_bytes())!=expected:raise ValueError('LOOSE_FILE_PIN '+rel)
    return {'files':count,'bytes':size,'normalized':normalized,'trees':trees,'loose_files':files}


if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('usage: source_slice.py ARCHIVE NEW_SOURCE_DIR')
    result=source_slice(sys.argv[1],sys.argv[2],prefix=PREFIX,trees=TREES,files=FILES,normalize=NORMALIZE,count=FILE_COUNT,size=SOURCE_BYTES)
    print('PASS_SOURCE_SLICE_BASE_ONLY',result,flush=True)
