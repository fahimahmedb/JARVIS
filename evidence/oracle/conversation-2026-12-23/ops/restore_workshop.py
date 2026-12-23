"""Private in-place backup and isolated restore rehearsal. Emits counts only."""

import contextlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile

import chat
import shutil
import skill_ops

os.umask(0o077)
root = Path.cwd()
snapshots = root / "snapshots"
snapshots.mkdir(exist_ok=True, mode=0o700)
stage = Path(tempfile.mkdtemp(prefix="verified-", dir=snapshots))
profile = stage / "hermes"
profile.mkdir()
with chat.tx() as guard, contextlib.ExitStack() as stack:
    before = guard.execute("SELECT COUNT(*) FROM turns WHERE status='done'").fetchone()[
        0
    ]
    assert before
    assert not guard.execute(
        "SELECT 1 FROM turns WHERE status IN ('queued','running')"
    ).fetchone()
    assert not guard.execute(
        "SELECT 1 FROM trials WHERE status IN ('queued','building','testing','staging')"
    ).fetchone()
    if (chat.HOME / "skills.git").is_dir():
        shutil.copytree(chat.HOME / "skills.git", stage / "skills.git", symlinks=True)
    for relative in ("control.db", "hermes/state.db"):
        src = stack.enter_context(
            contextlib.closing(
                sqlite3.connect(f"file:{chat.HOME / relative}?mode=ro", uri=True)
            )
        )
        dst = stack.enter_context(contextlib.closing(sqlite3.connect(stage / relative)))
        src.backup(dst)
        assert dst.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    if (chat.HOME / "p0_fixtures").is_dir():
        shutil.copytree(chat.HOME / "p0_fixtures", stage / "p0_fixtures", symlinks=False)
    p0_backed_up = False
    if (chat.HOME / "p0_store.db").is_file():
        import p0_missions
        p0_backed_up = p0_missions.backup_store(chat.HOME, stage / "p0_store.db")
        with contextlib.closing(sqlite3.connect(stage / "p0_store.db")) as p0_dst:
            assert p0_dst.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

chat.HOME = stage
chat.recover()
with chat.open_persistence(chat.profile_scope(home=profile), eager=True) as chat.STORE:
    with chat.tx() as db:
        db.execute("DELETE FROM clients")
        db.execute("DELETE FROM tickets")
        p = chat.policy(db)
        threads = chat.display(db, p, "")["threads"]
        done = sum(
            t["status"] == "done"
            for row in threads
            for t in chat.display(db, p, row["cid"])["turns"]
        )
        pending = db.execute(
            "UPDATE turns SET status='stopped' WHERE status='queued'"
        ).rowcount
        assert done > 0
        assert done == before
        flag = stage / "STOP"
        flag.touch(mode=0o600)

check = skill_ops.operate(stage)
assert not check["enabled"]
with tempfile.TemporaryDirectory(dir=snapshots) as scratch:
    # Only the disposable copy is changed, never the saved snapshot.
    clone = Path(scratch)
    (clone / "STOP").touch()
    shutil.copyfile(stage / "control.db", clone / "control.db")
    for trial in check["versions"].values():
        skill_ops.operate(clone, trial)
        skill_ops.operate(clone, trial)
    assert not skill_ops.operate(clone)["versions"]
    chat.HOME = clone
    with chat.tx() as db:
        assert not db.execute(
            "SELECT 1 FROM clients UNION ALL SELECT 1 FROM tickets"
        ).fetchone()
        assert (
            db.execute("SELECT count(*) FROM turns WHERE status='done'").fetchone()[0]
            == before
        )
        with contextlib.suppress(chat.Reject):
            chat.policy(db)
            raise RuntimeError("STOP ineffective")
print(
    json.dumps(
        dict(
            sqlite_integrity="ok",
            verified_turn_receipts=done,
            withdrawal_rehearsed=len(check["versions"]),
            p0_store_backup=p0_backed_up,
            backup=stage.name,
            stop_flag=True,
        )
    )
)
