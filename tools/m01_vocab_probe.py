#!/usr/bin/env python3
"""Experimental Oracle-only native Qwen vocabulary probe; no inference.

Run only in the explicitly bounded, isolated, transient M01 user unit.
Reads only exact admitted JARVIS historical inputs; no weight tensor load,
external service, arbitrary input, network client or permanent installation.
Counts raw synthetic strings, NOT the formatted Hermes chat or useful context.
"""
import hashlib
import os
import pathlib
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import time

UNIT = 'jarvis-m01-vocab-only-20261213.service'
ARCHIVE = '/home/ubuntu/jarvis-qwen-gate.ydTiI2Dx/runtime.tar.gz'
WEIGHT = '/home/ubuntu/jarvis-reuse.pj6wmLVd/models/Qwen3.5-4B-Q4_K_M.gguf'
ARCHIVE_SHA256 = '263700393b5a0f3547ca313ef6040c25482b569dc6aa387bf5a8ecb9949b159e'
Path = pathlib.Path


def identity(p, size, mtime, ctime):
    s = os.stat(p, follow_symlinks=False)
    assert os.path.realpath(p) == p and stat.S_ISREG(s.st_mode)
    assert s.st_uid == 1001 and s.st_nlink == 1 and stat.S_IMODE(s.st_mode) == 0o600
    assert (s.st_size, s.st_mtime_ns, s.st_ctime_ns) == (size, mtime, ctime)
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def main():
    if not __debug__:
        raise RuntimeError('optimizations must not disable experimental guards')
    assert os.geteuid() == 1001
    assert os.readlink('/proc/self/ns/net') != os.environ['M01_HOST_NET_NS'], 'network namespace not isolated'
    assert re.search(r'^NoNewPrivs:\s+1$', Path('/proc/self/status').read_text(), re.M)
    member = next(l[3:] for l in Path('/proc/self/cgroup').read_text().splitlines() if l.startswith('0::'))
    assert member.rsplit('/', 1)[-1] == UNIT
    cg = Path('/sys/fs/cgroup') / member.lstrip('/')
    for field, expected in (('memory.max', '536870912'), ('memory.swap.max', '0'),
                            ('cpu.max', '10000 100000'), ('pids.max', '8')):
        assert (cg / field).read_text().strip() == expected
    wa = identity(WEIGHT, 3032091584, 1797087362046107612, 1797087475389523509)
    aa = identity(ARCHIVE, 14054733, 1797089566122296560, 1797089566122296560)
    with open(ARCHIVE, 'rb') as f:
        assert hashlib.file_digest(f, 'sha256').hexdigest() == ARCHIVE_SHA256
        f.seek(0)
        with tempfile.TemporaryDirectory(prefix='jarvis-m01-vocab-') as d:
            root = Path(d)
            with tarfile.open(fileobj=f, mode='r:gz') as a:
                members = []
                for m in a:
                    name = m.name.rsplit('/', 1)[-1]
                    if name == 'llama-tokenize' or (name.startswith('lib') and '.so' in name and '-impl.so' not in name):
                        assert m.name == 'llama-b11742/' + name and re.fullmatch(r'[A-Za-z0-9._-]+', name)
                        assert m.isfile() or m.issym()
                        if m.issym():
                            assert re.fullmatch(r'[A-Za-z0-9._-]+', m.linkname) and m.linkname not in ('.', '..')
                        members.append(m)
                assert len({m.name for m in members}) == len(members)
                assert sum(m.size for m in members) <= 32 * 1024**2
                for m in members:
                    if m.isfile():
                        p = root / m.name.rsplit('/', 1)[-1]
                        with a.extractfile(m) as inp, p.open('xb') as out:
                            shutil.copyfileobj(inp, out)
                        p.chmod(0o700 if p.name == 'llama-tokenize' else 0o600)
                for m in members:
                    if m.issym():
                        (root / m.name.rsplit('/', 1)[-1]).symlink_to(m.linkname)
                for m in members:
                    if m.issym():
                        p = root / m.name.rsplit('/', 1)[-1]
                        assert p.resolve().parent == root and p.is_file()
            env = {'PATH': '/usr/bin:/bin', 'HOME': d, 'XDG_CACHE_HOME': d,
                   'LD_LIBRARY_PATH': d, 'LC_ALL': 'C.UTF-8'}
            fixture = 'User: Retrieve the synthetic receipt TEST-042 using lookup_receipt; return its exact value. No other action.\n'
            prompts = {
                'baseline': 'System: Use the one permitted lookup_receipt tool. ' +
                            ('Check the request, use the authorized tool, verify the result, and return the exact receipt. ' * 12) + '\n' + fixture,
                'compact': 'System: Use the permitted tool and verify the exact receipt.\n' + fixture,
            }
            for label, prompt in prompts.items():
                t = time.monotonic()
                r = subprocess.run([str(root / 'llama-tokenize'), '-m', WEIGHT, '--stdin',
                                    '--ids', '--show-count', '--no-escape'],
                                   input=prompt, text=True, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, env=env, timeout=45)
                if r.returncode:
                    print('TOKENIZER_EXIT', r.returncode, r.stderr[-2500:], flush=True)
                    raise SystemExit(2)
                matches = re.findall(r'^Total number of tokens: (\d+)$', r.stdout, re.M)
                assert len(matches) == 1 and int(matches[0]) > 0
                markers = [l for l in r.stderr.splitlines() if
                           'vocab_only' in l or 'vocab only' in l or 'not loading tensors' in l]
                assert any('vocab only - skipping tensors' in line for line in markers), 'native tensor-skip log marker missing'
                print('NATIVE_RAW_QWEN_COUNT', label, 'bytes', len(prompt.encode()),
                      'tokens', matches[0], 'sha256', hashlib.sha256(prompt.encode()).hexdigest(),
                      'elapsed_s', round(time.monotonic()-t, 3), flush=True)
                print('VOCAB_ONLY_MARKERS', markers[:4], flush=True)
            print('CGROUP_PEAK_BYTES', (cg/'memory.peak').read_text().strip(), flush=True)
            print('CGROUP_MEMORY_EVENTS', (cg/'memory.events').read_text().strip(), flush=True)
    assert identity(WEIGHT, 3032091584, 1797087362046107612, 1797087475389523509) == wa
    assert identity(ARCHIVE, 14054733, 1797089566122296560, 1797089566122296560) == aa
    print('PASS_SCOPE_M01_NATIVE_VOCAB_ONLY_RAW_COUNTS_NOT_FORMATTED_CHAT', flush=True)


if __name__ == '__main__':
    main()
