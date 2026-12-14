import hashlib, os, stat

def mirror_test_helper(src, ws, expected):
    rel = 'scripts/vitest-worker-slots.mjs'
    source = src/rel
    target = ws/rel
    for folder in (src, src/'scripts', ws, ws/'scripts'):
        if not stat.S_ISDIR(folder.lstat().st_mode):
            raise ValueError('BLOCK_HELPER_PARENT')
    def read_exact(path):
        fd = os.open(path, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                raise ValueError('BLOCK_HELPER_TYPE')
            b = f.read(65537)
        if len(b)>65536 or hashlib.sha1(('blob '+str(len(b))+'\0').encode()+b).hexdigest()!=expected:
            raise ValueError('BLOCK_HELPER_PIN')
        return b
    source_bytes = read_exact(source)
    try:
        read_exact(target)
        return 'REUSE_PINNED_TEST_HELPER'
    except FileNotFoundError:
        pass
    fd = os.open(target, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(source_bytes)
    read_exact(target)
    return 'PASS_STAGED_PINNED_TEST_HELPER'
