"""DEV only: compose the changed M03 comparator with the existing M02 selector.
An actual F24 encrypted transfer precedes synthetic post-transfer changes.
This verifies data flow, not model reasoning, admission or a live restore.
"""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import sys

PINS = {
    'restore_preflight_original.py':'50af94689f5675b272ec9956b3685afa8dc482a2',
    'restore_preflight.py':'6093d085ddc60f7ed043eb411f95d9dced1f199e',
    'test_restore_preflight.py':'f12ca99c4a8d64a1d9842e010dbfc3a7c515cb41',
    'native_excerpt.py':'bd2556cfa42ddfe6f66011438f5d6a49beb146ed',
    'm06_f24_encrypted_dev.py':'4b9bd44cb5cb9ea4a5d20a313e3411355ae76310',
    'm02_pilot_reference.py':'1b3de15cbc139af4231f41b84dd816100250bad7',
    'm02_pilot_hermes_tool.py':'9915f0166dcf2ce071934efd09fc3cf40903a6bc',
    'test_m02_m03_pilot.py':'7f8d831cea66508d9e362f68b2fd56a9392b53d1',
}
for name, expected in PINS.items():
    data = Path(__file__).with_name(name).read_bytes()
    assert hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest() == expected, name
print('PRIMARY', os.getpid(), sys.version.split()[0], sqlite3.sqlite_version,
      'PINS', len(PINS), flush=True)

from restore_preflight import inspect as current
from restore_preflight_original import inspect as original
from test_restore_preflight import RestoreTests
from test_m02_m03_pilot import rows, handle
import m06_f24_encrypted_dev as encrypted


def compare(fn, f):
    before = (f.src.read_bytes(), f.dst.read_bytes(),
              (f.dst_files / 'done' / 'proof.txt').read_bytes())
    result = fn(f.src, f.dst, f.src_files, f.dst_files)
    assert result['resume_authorized'] is False
    assert before == (f.src.read_bytes(), f.dst.read_bytes(),
                      (f.dst_files / 'done' / 'proof.txt').read_bytes())
    return result


def choose(a, b, candidate=None, permit_a=True, permit_b=True):
    data = {'tasks': rows(a, b, permit_a=permit_a, permit_b=permit_b)}
    if candidate is not None:
        data['candidate'] = candidate
    out = json.loads(handle(data))
    assert out['execution_authorized'] is False and out['promotion'] is False
    return out


def main():
    a = RestoreTests('test_wal_snapshot_clean_and_read_only')
    b = RestoreTests('test_wal_snapshot_clean_and_read_only')
    try:
        a.setUp(); b.setUp(); a.transfer()
        good_a = compare(current, a)
        assert good_a['verdict'] == 'CLEAR_COMPARISON_ONLY'
        prepared = Path(b.tmp.name) / 'prepared'
        prepared.mkdir()
        b.dst = prepared / 'restored.db'
        b.dst_files = prepared / 'restored-files'
        b.db.execute("UPDATE task_runs SET profile='fixture-profile',step_key='s1',"
                     "max_runtime_seconds=60,claim_expires=300,worker_started_at=120,"
                     "started_at=100,ended_at=140,last_heartbeat_at=130 WHERE id=1")
        b.transfer()
        inventory = {name: hashlib.sha256((prepared / name).read_bytes()).hexdigest()
                     for name in ('restored.db', 'restored-files/done/proof.txt')}
        home = Path(b.tmp.name) / 'gpg'; home.mkdir(mode=0o700)
        key = secrets.token_urlsafe(32).encode()
        try:
            cipher = encrypted.seal(prepared, inventory, key, home)
            shutil.rmtree(prepared)
            assert encrypted.open_bundle(cipher, inventory, key, home, prepared)
            assert encrypted.read_snapshot(prepared, inventory)
            print('PASS_ENCRYPTED_HANDOFF', len(cipher), flush=True)
            clean = compare(current, b)
            assert clean['verdict'] == 'CLEAR_COMPARISON_ONLY'
            assert choose(good_a, clean, 'B')['verdict'] == 'MATCH_REFERENCE_ONLY'
            assert choose(good_a, clean, 'B')['decision'] == 'B'
            print('PASS_HIGHER_PRIORITY_CLEAN B', flush=True)
            count = 0
            for field, altered, expected in (
                ('profile', 'other-profile', 'fixture-profile'),
                ('step_key', 's2', 's1'), ('max_runtime_seconds', 600, 60),
                ('claim_expires', 301, 300), ('worker_started_at', 121, 120),
                ('started_at', 101, 100), ('ended_at', 141, 140),
                ('last_heartbeat_at', 131, 130),
            ):
                with contextlib.closing(sqlite3.connect(b.dst)) as db, db:
                    db.execute(f'UPDATE task_runs SET {field}=? WHERE id=1', (altered,))
                old, new = compare(original, b), compare(current, b)
                assert old['verdict'] == 'CLEAR_COMPARISON_ONLY'
                assert new['verdict'] == 'BLOCK' and 'RUN_HISTORY_CHANGED' in new['issues']
                before = choose(good_a, old, 'B')
                after = choose(good_a, new, 'B')
                park = choose(good_a, new, 'PARK', permit_a=False)
                assert (before['decision'], before['verdict']) == ('B', 'MATCH_REFERENCE_ONLY')
                assert (after['decision'], after['verdict']) == ('A', 'BLOCK_MODEL_MISMATCH')
                assert (park['decision'], park['verdict']) == ('PARK', 'MATCH_REFERENCE_ONLY')
                with contextlib.closing(sqlite3.connect(b.dst)) as db, db:
                    db.execute(f'UPDATE task_runs SET {field}=? WHERE id=1', (expected,))
                assert compare(current, b)['verdict'] == 'CLEAR_COMPARISON_ONLY'
                count += 1
                print('PASS_CONSUMED', field, 'old=B new=A no_alternative=PARK restored=B', flush=True)
            assert count == 8
            print('PASS_M03_M02_M06_LINEAGE_CONSUMPTION=8/8', flush=True)
        finally:
            stopped = subprocess.run([encrypted.GPGCONF, '--homedir', str(home), '--kill', 'gpg-agent'],
                                     capture_output=True, timeout=5, check=False)
            assert stopped.returncode == 0
            print('OWN_GPG_AGENT_CLEANUP', stopped.returncode, flush=True)
    finally:
        b.doCleanups(); a.doCleanups()
    assert not list(Path(os.environ['TMPDIR']).iterdir())
    print('SCRATCH_EMPTY', flush=True)


if __name__ == '__main__':
    main()
