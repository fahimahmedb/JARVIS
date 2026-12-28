"""Offline fixture persistence used only when pinned Hermes modules are absent.

This is a small SQLite implementation of the public surface consumed by chat.py.
It is not a qualification of, or a replacement for, the native Hermes runtime.
"""

from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3


@dataclass(frozen=True)
class NewSession:
    session_id: str
    source: str


@dataclass(frozen=True)
class NewMessage:
    role: str
    content: str
    message_uid: str

    @classmethod
    def from_live(cls, value):
        if type(value) is not dict or set(value) != {"role", "content", "message_uid"}:
            raise ValueError("invalid live message")
        if not all(type(value[key]) is str for key in value):
            raise ValueError("invalid live message")
        return cls(**value)


@dataclass(frozen=True)
class TranscriptRead:
    pass


class WireMessage:
    def __init__(self, row):
        self._row = dict(row)

    def as_wire_row(self):
        return dict(self._row)


class Sessions:
    def __init__(self, db):
        self.db = db

    def get(self, session_id):
        return self.db.execute(
            "SELECT * FROM sessions WHERE session_id=?", (session_id,)
        ).fetchone()

    def create(self, session):
        if type(session) is not NewSession:
            raise TypeError("NewSession required")
        with self.db:
            self.db.execute(
                "INSERT INTO sessions(session_id,source) VALUES(?,?)",
                (session.session_id, session.source),
            )
        return self.get(session.session_id)


class Messages:
    def __init__(self, db):
        self.db = db

    def append(self, session_id, message):
        if type(message) is not NewMessage:
            raise TypeError("NewMessage required")
        with self.db:
            cursor = self.db.execute(
                """INSERT INTO messages(session_id,role,content,message_uid)
                   SELECT ?,?,?,? WHERE EXISTS(
                       SELECT 1 FROM sessions WHERE session_id=?)""",
                (
                    session_id,
                    message.role,
                    message.content,
                    message.message_uid,
                    session_id,
                ),
            )
        if cursor.rowcount != 1:
            raise ValueError("unknown session")
        return cursor.lastrowid

    def read_transcript(self, session_id, query):
        if type(query) is not TranscriptRead:
            raise TypeError("TranscriptRead required")
        rows = self.db.execute(
            """SELECT * FROM messages
               WHERE session_id=? AND active=1 AND compacted=0 ORDER BY id""",
            (session_id,),
        ).fetchall()
        return [WireMessage(row) for row in rows]


class Store:
    def __init__(self, home):
        self.home = Path(home)
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        cache = self.home / "cache"
        cache.mkdir(mode=0o700, exist_ok=True)
        schema_cache = cache / "schema_columns.json"
        if not schema_cache.exists():
            schema_cache.write_text(json.dumps({}), encoding="utf-8")
        self.db = sqlite3.connect(
            self.home / "state.db", timeout=8, check_same_thread=False
        )
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                message_uid TEXT NOT NULL UNIQUE,
                active INTEGER NOT NULL DEFAULT 1,
                compacted INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS transcript_order
                ON messages(session_id,active,compacted,id);
            """
        )
        self.db.commit()
        self.sessions = Sessions(self.db)
        self.messages = Messages(self.db)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.db.close()


def profile_scope(*, home):
    path = Path(home)
    if not path.name or path.is_symlink():
        raise ValueError("invalid private persistence home")
    return path


def open_persistence(scope, *, eager=False):
    if not isinstance(scope, Path):
        raise TypeError("profile_scope required")
    store = Store(scope)
    if not eager:
        # The fixture surface is deliberately eager too; never leave an open,
        # uninitialised SQLite file that a cold-copy rehearsal could mistake for
        # a complete native profile.
        return store
    return store
