"""SQLite stand-in for ONE controller-owned attempt. Never open a JARVIS DB."""
import sqlite3

import httpx
from astra2.reasoning import Attempt, digest
from astra3.turn import Plan, Ticket, encode
from prototypes.feedback import seal
from pins import m02_wire, m02_projection

WIRE = m02_wire()
FEEDBACK = m02_projection()
PLAN = Plan("claim-A", "owner-A", "grant-A", 19, "fixture", "https://fixture.invalid/review", 112, 93)
ROWS = {"A": (1, 5, (), True, True, False), "B": (2, 8, ("A",), True, True, False),
        "C": (2, 7, (), True, True, False)}
SCOPE = seal(ROWS, 3, "v2")
# At most one of B and C fits. A+B=13 beats A+C=12 and any singleton.
REF = SCOPE, 13


def observation(text='["A","C"]', *, arm="E", first=None, feedback=None, plan=PLAN,
                attempt="sample", extra=None):
    turn = int(first is not None)
    history = [dict(role="user", content="synthetic order A B C")]
    if turn:
        history.extend((dict(role="assistant", content=first), dict(role="user", content=feedback)))
    body = dict(model=plan.model, messages=history, stream=False,
                max_tokens=plan.last_budget if turn else plan.first_budget)
    body.update(extra or {})
    raw = encode(body)
    entity = encode(dict(object="chat.completion", model=plan.model, choices=[
        dict(index=0, finish_reason="stop", message=dict(role="assistant", content=text))]))
    a = Attempt("mission", "run", attempt, arm, SCOPE, turn, digest(raw), digest(text.encode()))
    ticket = Ticket(plan, a, digest(entity))
    request = httpx.Request("POST", plan.endpoint, content=raw)
    capture = WIRE.capture_request(request, tuple(getattr(a, k) for k in WIRE.IDENTITY))
    # In-memory objects. There is deliberately no HTTP transport.
    return ticket, capture, httpx.Response(200, content=entity, request=request)


def create(path, obs, room=True):
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("""CREATE TABLE controller (
          id INTEGER PRIMARY KEY CHECK(id=1), pin TEXT, turn INTEGER,
          parent TEXT, room INTEGER, live INTEGER, state TEXT)""")
        db.execute("INSERT INTO controller VALUES (1,?,0,NULL,?,1,'OPEN')", (obs[0].pin(), room))
        db.commit()
    finally:
        db.close()


class LocalTransaction:
    def __init__(self, path, fault=None, barrier=None):
        self.path, self.fault, self.barrier = path, fault, barrier
        self.confirmed = False

    def __enter__(self):
        if self.barrier:
            self.barrier.wait(timeout=10)
        self.db = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        self.db.execute("BEGIN IMMEDIATE")
        return self

    def consume(self, pin, turn, parent, room, terminal):
        # A fresh authority-owned pin represents the independently bound reply,
        # current epoch/claim, grant and holder. Never derive it from a caller retry.
        self.end = terminal
        return self.db.execute("""UPDATE controller SET state='USED' WHERE id=1
           AND state='OPEN' AND pin=? AND turn=? AND parent IS ? AND live=1 AND room=?""",
           (pin, turn, parent, room)).rowcount == 1

    def finish(self, link):
        if self.fault == "finish" or self.end != (link is None):
            return False
        return self.db.execute("""UPDATE controller SET state=?, parent=?, pin=NULL
            WHERE id=1 AND state='USED'""", ("DONE" if self.end else "REVISED", link)).rowcount == 1

    def committed(self):
        return self.confirmed

    def __exit__(self, typ, val, tb):
        try:
            if typ:
                self.db.rollback()
            else:
                self.db.commit()
                if self.fault == "after":
                    raise RuntimeError("ambiguous receipt after commit")
                self.confirmed = self.fault != "silent"
        finally:
            self.db.close()
