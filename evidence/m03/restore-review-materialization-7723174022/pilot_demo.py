"""M03 operator pilot: run the existing comparison on disposable fixtures only."""
import json
from pathlib import Path
import subprocess
import sys

from test_restore_preflight import FIXTURE_BOARD, RestoreTests


def run_case(case):
    fixture = RestoreTests('test_wal_snapshot_clean_and_read_only')
    try:
        fixture.setUp()
        if case == 'interrupted':
            fixture.db.execute("UPDATE tasks SET status='running', claim_lock='fixture', current_run_id=2, worker_pid=12 WHERE id='new'")
            fixture.db.execute("INSERT INTO task_runs(id,task_id,status,claim_lock,worker_pid) VALUES(2,'new','running','fixture',12)")
        fixture.transfer()
        if case == 'tampered':
            (fixture.dst_files / 'done' / 'proof.txt').write_bytes(b'proof-B-0001')
        result = subprocess.run(
            [sys.executable, '-B', str(Path(__file__).with_name('restore_preflight.py')),
             str(fixture.src), str(fixture.dst), '--source-attachments', str(fixture.src_files),
             '--restored-attachments', str(fixture.dst_files), '--expected-board', FIXTURE_BOARD],
            capture_output=True, text=True, timeout=10, check=False,
        )
        report = json.loads(result.stdout)
        expected = 0 if case == 'clean' else 2
        if result.returncode != expected or report.get('resume_authorized') is not False:
            raise RuntimeError(f'{case}: unexpected result {result.returncode}: {report}')
        if case == 'clean' and report['verdict'] != 'CLEAR_COMPARISON_ONLY':
            raise RuntimeError('clean comparison unexpectedly blocked')
        if case == 'interrupted' and report['reconcile_task_ids'] != ['new']:
            raise RuntimeError('interrupted task not identified')
        if case == 'tampered' and 'ATTACHMENT_BYTES_CHANGED:1' not in report['issues']:
            raise RuntimeError('modified attachment not identified')
        print(json.dumps({'scenario': case, 'exit': result.returncode, **report}, sort_keys=True))
    finally:
        fixture.doCleanups()


def main():
    for case in ('clean', 'interrupted', 'tampered'):
        run_case(case)
    print('PASS_SCOPE_M03_OPERATOR_PILOT_SYNTHETIC_3_OF_3')


if __name__ == '__main__':
    main()
