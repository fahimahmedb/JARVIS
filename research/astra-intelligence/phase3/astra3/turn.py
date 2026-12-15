"""M02 D01. Caller owns the existing transaction, evidence, budget and STOP.
No tables, network, state machine of tasks or automatic retry in this adapter.
"""
from contextlib import ExitStack
from dataclasses import astuple, dataclass
import json

from astra2.reasoning import Attempt, digest, feedback_turn, well_formed
from astra2.strategy import label, require


@dataclass(frozen=True)
class Plan:
    # Controller's authenticated facts, not data supplied by a model.
    claim: str
    holder: str
    grant: str
    epoch: int
    model: str
    endpoint: str
    first_budget: int
    last_budget: int


@dataclass(frozen=True)
class Ticket:
    plan: Plan
    attempt: Attempt
    envelope: str

    def pin(self):
        require(type(self.plan) is Plan)
        p = self.plan
        require(all(label(x) for x in (p.holder, p.claim, p.grant, p.model, p.endpoint)))
        require(all(type(x) is int and x > 0 for x in (p.epoch, p.first_budget, p.last_budget)))
        require(well_formed(self.attempt) and type(self.attempt.arm) is str)
        require(type(self.envelope) is str and len(self.envelope) == 64
                and not set(self.envelope) - set("0123456789abcdef"))
        return digest(encode(("M02-D01-v1", astuple(self))))


def encode(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def revision_key(ticket, rendered):
    # Bound to the actually released feedback. Never include a solution or score.
    return digest(encode(("M02-D01-revision-v1", ticket.pin(), rendered)))


def _read(wire, observation, dispatched):
    ticket, capture, response = observation
    require(type(ticket) is Ticket)
    ticket.pin()
    p = ticket.plan
    bound = wire.bind_feedback_exchange(
        capture, response, ticket.attempt, expected_url=p.endpoint, model=p.model,
        expected_envelope_sha256=ticket.envelope, well_formed=well_formed,
        allowed=True, dispatched=dispatched,
    )
    require(bound["status"] == "BOUND" and bound["execution_authorized"] is False)
    return bound


def _match(wire, observation, previous, dispatched):
    current = _read(wire, observation, dispatched)
    ticket, capture, _ = observation
    p = ticket.plan
    first = observation
    key = None
    if ticket.attempt.turn == 0:
        require(previous is None)
    else:
        first, rendered = previous
        prior = _read(wire, first, dispatched)
        require(first[0].plan == p and first[0].attempt.turn == 0)
        check = wire.check_revision_request(
            first[1], prior, capture, feedback_text=rendered,
            initial_output_budget=p.first_budget, final_output_budget=p.last_budget,
        )
        require(check["status"] == "REVISION_BODY_MATCH"
                and check["revision_prompt_sha256"] == ticket.attempt.prompt_sha256)
        key = revision_key(first[0], rendered)
    initial = wire.check_initial_budget(
        first[1].body, expected_body_sha256=first[0].attempt.prompt_sha256,
        output_budget=p.first_budget, allowed_aliases=(),
    )
    require(initial["status"] == "INITIAL_BUDGET_MATCH")
    return current, key


def review(wire, observation, *, previous, allowed, dispatched, room, rows,
           budget, version, reference, projection, transaction):
    """Call only with a trusted M02 exchange module and authority-owned tickets.

    transaction() returns a fresh context. consume must compare the complete
    expected pin, turn, predecessor, room and live guards, and mark this turn
    consumed atomically. finish stores the continuation digest or closes it.
    Only a confirmed commit may release a message. Reconcile any uncertain
    outcome externally. This does not authorize or guarantee delivery.
    """
    def hold(status):
        return dict(status=status, message=None, execution_authorized=False)

    if allowed is not True:
        return hold("STOP" if allowed is False else "UNKNOWN")
    txn = None
    sealed = False
    try:
        current, parent = _match(wire, observation, previous, dispatched)
        ticket = observation[0]
        expected = ticket.attempt
        # The exact solver runs before opening any write transaction.
        with ExitStack() as stack:
            def consume(attempt, terminal):
                nonlocal txn
                require(txn is None and attempt == expected and type(terminal) is bool)
                txn = stack.enter_context(transaction())
                return txn.consume(ticket.pin(), expected.turn, parent, room, terminal)

            result = feedback_turn(
                expected, current["delivered"], current["text"], rows, budget, version,
                reference, projection, consume, allowed=allowed, room=room,
            )
            if txn is None:
                return hold("UNKNOWN")
            if result["status"] not in ("ACCEPT", "REVISE", "FAILED"):
                return hold("UNCONFIRMED")
            link = None
            if result["status"] == "REVISE":
                require(expected.turn == 0 and result["message"] is not None)
                link = revision_key(ticket, encode(result["message"]).decode())
            require(txn.finish(link) is True)
            sealed = True
        if not sealed or txn.committed() is not True:
            return hold("UNCONFIRMED")
        return result
    except Exception:
        # Never disclose the response or exception. A retry is not justified.
        return hold("UNCONFIRMED" if txn is not None else "UNKNOWN")
