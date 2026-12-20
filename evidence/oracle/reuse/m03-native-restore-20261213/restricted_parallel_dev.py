"""M03 DEV: two fixed independent comparisons, no new dispatcher or admission.
Local SSH client cleanup is NOT proof that the remote worker stopped.
No remote retry, task completion, model, or permission to resume.
"""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import time
import types

BASE_PIN = '6f5f4eb7c2cafcaaf1d2092b006018264496cefc'
LIMIT = 8192  # bytes per stream; no unbounded capture on the ARM


def bounded_capture(argv, timeout=35):
    deadline = time.monotonic() + timeout
    with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as proc:
        buffers = {proc.stdout: bytearray(), proc.stderr: bytearray()}
        try:
            with selectors.DefaultSelector() as selector:
                for stream in buffers:
                    selector.register(stream, selectors.EVENT_READ)
                while selector.get_map():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError('BLOCK_LOCAL_CLIENT_DEADLINE')
                    for key, _ in selector.select(remaining):
                        stream = key.fileobj
                        data = os.read(stream.fileno(), min(4096, LIMIT + 1 - len(buffers[stream])))
                        if not data:
                            selector.unregister(stream)
                            continue
                        if len(buffers[stream]) + len(data) > LIMIT:
                            raise ValueError('BLOCK_STREAM_LIMIT')
                        buffers[stream].extend(data)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('BLOCK_LOCAL_CLIENT_DEADLINE')
            rc = proc.wait(timeout=remaining)
            return rc, buffers[proc.stdout].decode('utf-8'), buffers[proc.stderr].decode('utf-8')
        finally:
            # Reap only the direct local child. No statement about remote quiescence.
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def two_reports(jobs, check, timeout=35):
    if len(jobs) != 2 or len({alias for alias, _ in jobs}) != 2:
        raise ValueError('BLOCK_TWO_DISTINCT_TARGETS_REQUIRED')

    def one(job):
        alias, argv = job
        return {'target': alias, **check(*bounded_capture(argv, timeout))}

    # Fixed pair only. No queue, retries or partial success publication.
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(one, job) for job in jobs]
        results = [future.result() for future in futures]
    return results


def live(sources):
    path = Path(__file__).with_name('restricted_receipt_dev.py')
    data = path.read_bytes()
    pin = hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
    if pin != BASE_PIN:
        raise ValueError('BLOCK_BASE_PIN')
    base = types.ModuleType('pinned_m03_restricted_receipt')
    exec(compile(data, str(path), 'exec'), base.__dict__)
    base.need(os.getuid() == 994 and os.getgid() == 987, 'BLOCK_SOURCE_IDENTITY')
    jobs = []
    # Verify both effective configurations before launching either client.
    for alias in base.HOSTS:
        argv = base.argv_for(alias, *sources)
        base.verify_effective(argv)
        jobs.append((alias, argv + [base.COMMAND]))
    results = two_reports(jobs, base.checked_report)
    for report in results:
        print(json.dumps(report, sort_keys=True), flush=True)
    print('PASS_SCOPE_M03_PARALLEL_RESTRICTED_COMPARISON_ONLY', flush=True)


if __name__ == '__main__':
    if sys.argv[1:] != ['--live']:
        raise SystemExit('BLOCK_MODE')
    live(json.load(sys.stdin))
