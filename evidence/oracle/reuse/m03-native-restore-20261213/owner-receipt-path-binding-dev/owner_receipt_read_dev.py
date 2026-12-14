"""M03 DEV support: bind the existing owner-receipt callback to its admitted DB.
No controller, scheduler, new authority, deployment or modification of R4.
The independently admitted controller supplies the existing receipt and DB pin.
A pre/post path observation is NOT an atomic file/authority guarantee; require
an already protected owner path and reconciliation at the real point of use.
"""
import json
import sqlite3
import stat
from contextlib import closing
from pathlib import Path


def bind_owner_receipt(authority, *, db_identity, admission_id, principal_id, owner_birth):
    """Return the existing guard V2's owner_receipt_matches callback.

    db_identity=(st_dev, st_ino) must be obtained at authenticated admission,
    not freshly captured on each check or provided by a worker/model.
    owner_birth is the existing controller-owned native identity observation.
    Known nonterminal receipt semantics are unchanged (queued/started).
    """
    try:
        if (type(db_identity) is not tuple or len(db_identity) != 2
                or type(db_identity[0]) is not int or db_identity[0] < 0
                or type(db_identity[1]) is not int or db_identity[1] <= 0
                or not all(type(v) is str and v.strip() for v in (admission_id, principal_id))
                or not callable(owner_birth)):
            return lambda _authority: False
        path = Path(authority.owner_db)
        request_id = 'kanban:' + json.dumps([authority.board, authority.task_id, authority.run_id], separators=(',', ':'))
        session_id = authority.session_id
        expected_birth = authority.owner_birth
        owner_pid = authority.owner_pid
    except (AttributeError, TypeError, ValueError):
        return lambda _authority: False

    def same_path():
        if not path.is_absolute() or path.resolve(strict=True) != path:
            return False
        st = path.stat()
        return stat.S_ISREG(st.st_mode) and (st.st_dev, st.st_ino) == db_identity

    def matches(a):
        try:
            if a is not authority or not same_path():
                return False
            with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=1)) as db:
                db.execute('PRAGMA query_only=ON')
                rows = db.execute(
                    'SELECT admission_id, principal_id, status FROM session_admissions '
                    'WHERE target_session_id=? AND request_id=? LIMIT 2',
                    (session_id, request_id)).fetchall()
            return (len(rows) == 1 and rows[0][:2] == (admission_id, principal_id)
                    and rows[0][2] in ('queued', 'started')
                    and owner_birth(owner_pid) == expected_birth and same_path())
        except Exception:
            return False

    return matches
