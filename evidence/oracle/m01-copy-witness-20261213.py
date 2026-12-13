"""M01 bounded local witness; candidate only, never touches project stock."""
import errno
import hashlib
import json
import os
import pathlib
import platform
import resource
import shutil
import statistics
import tempfile
import time
from unittest.mock import patch

BLOCK = 16 * 1024**2
SIZE = 64 * 1024**2
UNSUPPORTED = {errno.ENOSYS, errno.EINVAL, errno.EOPNOTSUPP, errno.EXDEV}


def identity(st):
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def kernel_copy(src, dst, size):
    """Fresh regular fds, caller retains exclusive destination and hash pin."""
    before = os.fstat(src.fileno())
    if before.st_size != size or src.tell() != 0 or dst.tell() != 0:
        raise ValueError('COPY_PRECONDITION')
    offset = 0
    while offset < size:
        try:
            count = os.sendfile(dst.fileno(), src.fileno(), offset,
                                min(BLOCK, size - offset))
        except OSError as exc:
            if offset or exc.errno not in UNSUPPORTED:
                raise
            if os.lseek(dst.fileno(), 0, os.SEEK_CUR) != 0:
                raise RuntimeError('PARTIAL_DESTINATION') from exc
            shutil.copyfileobj(src, dst, 1 << 20)
            dst.flush()
            offset = dst.tell()
            route = 'fallback'
            break
        if count <= 0 or count > min(BLOCK, size - offset):
            raise RuntimeError('SHORT_OR_INVALID_COPY')
        offset += count
    else:
        route = 'sendfile'
    dst.flush()
    if (offset != size or os.fstat(dst.fileno()).st_size != size
            or identity(os.fstat(src.fileno())) != identity(before)):
        raise RuntimeError('SOURCE_OR_LENGTH_CHANGED')
    return route


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def copy(src, dst, candidate):
    start = time.monotonic_ns()
    cpu = time.process_time_ns()
    with src.open('rb') as i:
        fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
        with os.fdopen(fd, 'wb') as o:
            if candidate:
                route = kernel_copy(i, o, src.stat().st_size)
            else:
                shutil.copyfileobj(i, o, 1 << 20)
                o.flush()
                route = 'baseline'
    return {'route': route, 'wall_s': (time.monotonic_ns()-start)/1e9,
            'cpu_s': (time.process_time_ns()-cpu)/1e9}


def refuse(fn, exc):
    try:
        fn()
    except exc:
        return
    raise AssertionError('EXPECTED_REFUSAL')


def main():
    with tempfile.TemporaryDirectory(prefix='m01-copy-witness-') as tmp:
        root = pathlib.Path(tmp)
        src = root/'source'
        with src.open('wb') as f:
            for _ in range(SIZE // (1 << 20)):
                f.write(os.urandom(1 << 20))
        pin = digest(src)
        rows = []
        for pair in range(5):
            for candidate in ([False, True] if pair % 2 == 0 else [True, False]):
                dst = root/'copy'
                row = copy(src, dst, candidate)
                assert digest(dst) == pin and dst.stat().st_mode & 0o777 == 0o400
                assert dst.stat().st_ino != src.stat().st_ino
                rows.append(dict(pair=pair+1, **row))
                dst.unlink()
        assert len(rows) == 10
        # All benchmark copies must take the actual native route.
        assert sum(r['route'] == 'sendfile' for r in rows) == 5
        small = root/'small'; small.write_bytes(b'ABCD')
        dst = root/'probe'
        with patch('os.sendfile', side_effect=OSError(errno.EOPNOTSUPP, 'fixture')):
            assert copy(small, dst, True)['route'] == 'fallback'
        assert digest(small) == digest(dst)
        refuse(lambda: copy(small, dst, True), FileExistsError)
        dst.unlink()
        with patch('os.sendfile', return_value=0):
            refuse(lambda: copy(small, dst, True), RuntimeError)
        dst.unlink()
        real = os.sendfile
        def partial(outfd, infd, offset, count):
            if offset:
                raise OSError(errno.EOPNOTSUPP, 'fixture after partial')
            return real(outfd, infd, offset, 1)
        with patch('os.sendfile', side_effect=partial):
            refuse(lambda: copy(small, dst, True), OSError)
        assert dst.stat().st_size == 1
        dst.unlink()
        def mutate(outfd, infd, offset, count):
            n = real(outfd, infd, offset, count)
            small.write_bytes(b'WXYZ')
            return n
        with patch('os.sendfile', side_effect=mutate):
            refuse(lambda: copy(small, dst, True), RuntimeError)
        dst.unlink()
        copy(small, dst, True)
        old = digest(dst); small.write_bytes(b'1234')
        assert digest(dst) == old and digest(small) != old
        assert digest(src) == pin
        print(json.dumps({'python':platform.python_version(), 'machine':platform.machine(),
                          'pid':os.getpid(), 'bytes':SIZE, 'fixture_sha256':pin,
                          'rows':rows, 'rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}, sort_keys=True))
        for route in ['baseline','sendfile']:
            r=[x for x in rows if x['route']==route]
            print('MEDIAN',route,statistics.median(x['wall_s'] for x in r),statistics.median(x['cpu_s'] for x in r))
        print('PASS 6/6: fallback, exclusive destination, zero progress, partial failure, source mutation, private-copy independence')
    assert not pathlib.Path(tmp).exists()
    print('PASS_SCOPE_M01_LOCAL_KERNEL_COPY_WITNESS_ONLY cleanup=True')


if __name__ == '__main__':
    main()
