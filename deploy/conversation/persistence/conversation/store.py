"""Native SQLite conversation store for one private Hermes profile.

This is the durable transcript behind ``chat.history`` and the archived
receipts: one ``sessions`` row per conversation and append-only ``messages``
rows. Appends commit independently of the control database, exactly as the
continuity recovery in ``chat.reconcile_interrupted`` expects.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

from .messages import NewMessage, TranscriptRead, decode, encode
from .sessions import NewSession

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
    session_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages(
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL,
    message_uid TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    compacted INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS messages_identity ON messages(message_uid);
CREATE INDEX IF NOT EXISTS messages_session ON messages(session_id, id);
"""


class WireRow(dict):
    """Plain mapping view of one archived message."""

    __slots__ = ()


class Sessions:
    def __init__(self, store: "NativeStore"):
        self._store = store

    def get(self, session_id):
        row = self._store._execute(
            "SELECT session_id,source,created FROM sessions WHERE session_id=?", (session_id,)
        ).fetchone()
        return dict(row) if row is not None else None

    def create(self, session: NewSession) -> str:
        if not isinstance(session, NewSession):
            raise ValueError("SESSION_RECORD_INVALID")
        self._store._execute(
            "INSERT OR IGNORE INTO sessions(session_id,source,created) VALUES(?,?,?)",
            (session.session_id, session.source, time.time()),
        )
        return session.session_id


class TranscriptRow:
    __slots__ = ("_row",)

    def __init__(self, row):
        self._row = dict(row)

    def __getitem__(self, key):
        return self.as_wire_row()[key]

    def get(self, key, default=None):
        return self.as_wire_row().get(key, default)

    def as_wire_row(self) -> dict:
        row = self._row
        return WireRow(
            id=row["id"],
            session_id=row["session_id"],
            message_uid=row["message_uid"],
            role=row["role"],
            content=decode(row["content"]),
        )


class Messages:
    def __init__(self, store: "NativeStore"):
        self._store = store

    def append(self, session_id, message: NewMessage):
        """Append one message, once: the same message_uid never duplicates.

        Returns the native message id. A replayed append (lost acknowledgement,
        bounded concurrent duplication) returns the already archived id without
        a second row and without any inference.
        """
        if not isinstance(message, NewMessage):
            raise ValueError("MESSAGE_RECORD_INVALID")
        content = encode(message.content)
        with self._store._write() as db:
            row = db.execute(
                "SELECT id,session_id,role,content FROM messages WHERE message_uid=?",
                (message.message_uid,),
            ).fetchone()
            if row is not None:
                if (row["session_id"], row["role"], row["content"]) != (
                    session_id,
                    message.role,
                    content,
                ):
                    raise ValueError("MESSAGE_UID_CONFLICT")
                return row["id"]
            cursor = db.execute(
                "INSERT INTO messages(session_id,message_uid,role,content,created) VALUES(?,?,?,?,?)",
                (session_id, message.message_uid, message.role, content, time.time()),
            )
            return cursor.lastrowid

    def read_transcript(self, session_id, selection: TranscriptRead = TranscriptRead()):
        if not isinstance(selection, TranscriptRead):
            raise ValueError("TRANSCRIPT_SELECTION_INVALID")
        sql = (
            "SELECT id,session_id,message_uid,role,content FROM messages "
            "WHERE session_id=? AND active=1 AND compacted=0 AND id>?"
            " ORDER BY id"
        )
        args = [session_id, selection.after_id]
        if selection.limit:
            # ORDER BY id must precede LIMIT: the selection is an ordered window.
            sql += " LIMIT ?"
            args.append(selection.limit)
        rows = self._store._execute(sql, args).fetchall()
        return [TranscriptRow(row) for row in rows]


class NativeStore:
    """One open native profile; all access is serialized and re-entrant."""

    def __init__(self, home: Path, *, eager: bool = True):
        self.home = Path(home)
        self.path = self.home / "state.db"
        self._lock = threading.RLock()
        self._db = None
        self._closed = False
        self.sessions = Sessions(self)
        self.messages = Messages(self)
        if eager:
            self._connect()

    def _connect(self):
        with self._lock:
            if self._db is not None:
                return self._db
            if self._closed:
                raise RuntimeError("PERSISTENCE_CLOSED")
            self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
            db = sqlite3.connect(self.path, timeout=10, isolation_level=None,
                                 check_same_thread=False)
            db.row_factory = sqlite3.Row
            try:
                db.execute("PRAGMA synchronous=FULL")
                db.executescript(SCHEMA)
            except BaseException:
                db.close()
                raise
            self._db = db
            return db

    def _execute(self, sql, args=()):
        with self._lock:
            return self._connect().execute(sql, args)

    class _Write:
        """One write transaction; the store lock is held from BEGIN to COMMIT.

        A concurrent writer blocks on the lock until the transaction ends: it
        can never observe the shared connection mid-transaction and collide
        with 'cannot start a transaction within a transaction'.
        """

        def __init__(self, store: "NativeStore"):
            self._store = store

        def __enter__(self):
            lock = self._store._lock
            lock.acquire()
            try:
                self._db = self._store._connect()
                self._db.execute("BEGIN IMMEDIATE")
            except BaseException:
                lock.release()
                raise
            return self._db

        def __exit__(self, exc_type, exc, tb):
            try:
                if exc_type is None:
                    try:
                        self._db.execute("COMMIT")
                    except BaseException:
                        self._db.execute("ROLLBACK")
                        raise
                else:
                    self._db.execute("ROLLBACK")
            finally:
                self._store._lock.release()
            return False

    def _write(self):
        return NativeStore._Write(self)

    def close(self):
        with self._lock:
            self._closed = True
            if self._db is not None:
                self._db.close()
                self._db = None

    def __enter__(self):
        self._connect()
        return self

    def __exit__(self, *_):
        self.close()
