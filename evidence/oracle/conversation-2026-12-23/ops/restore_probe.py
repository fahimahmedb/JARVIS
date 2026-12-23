"""Private in-place backup and isolated restore rehearsal. Emits counts only."""
import contextlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile

import chat

os.umask(0o077)
root = Path.cwd()
snapshots = root / "snapshots"
snapshots.mkdir(exist_ok=True, mode=0o700)
stage = Path(tempfile.mkdtemp(prefix="verified-", dir=snapshots))
profile = stage / "hermes"
profile.mkdir()
with chat.tx() as guard, contextlib.ExitStack() as stack:
    before = guard.execute("SELECT COUNT(*) FROM turns WHERE status='done'").fetchone()[0]
    assert before
    for relative in ("control.db", "hermes/state.db"):
        src = stack.enter_context(contextlib.closing(sqlite3.connect(f"file:{chat.HOME / relative}?mode=ro", uri=True)))
        dst = stack.enter_context(contextlib.closing(sqlite3.connect(stage / relative)))
        src.backup(dst)
        assert dst.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

chat.HOME = stage
chat.recover()
with chat.open_persistence(chat.profile_scope(home=profile), eager=True) as chat.STORE:
    with chat.tx() as db:
        db.execute("DELETE FROM clients")
        db.execute("DELETE FROM tickets")
        p = chat.policy(db)
        threads = chat.display(db, p, "")["threads"]
        done = sum(t["status"] == "done" for row in threads for t in chat.display(db, p, row["cid"])["turns"])
        pending = db.execute("UPDATE turns SET status='stopped' WHERE status='queued'").rowcount
        assert done > 0
        assert done <= before
        flag = stage / "STOP"
        flag.touch(mode=0o600)
        print(json.dumps({"sqlite_integrity":"ok","verified_turn_receipts":done,"queued_stopped_on_copy":pending,"backup":stage.name,"stop_flag":True}))
