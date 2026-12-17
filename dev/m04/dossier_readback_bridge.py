"""Adapt a trusted M03 offline readback to a historical M04 brief, without re-reading.

This local operation returns a candidate for the existing M05 historical UI.
It does not publish to a network, commit a task, clear STOP, or grant access.
"""
from __future__ import annotations

from dataclasses import dataclass

from dev.m04.document_brief import hexof, integer, need
from dev.m04.documentary_mission import documentary_brief, readback_report
from jarvis.core import canonical


@dataclass(frozen=True)
class HistoricalReadback:
    """Exact expectations compiled by the authorized owner of the source delivery."""
    request_id: str
    attempt: int
    plan_pin: str
    delivery_pin: str
    report_pin: str


def historical_readback_brief(delivery, identity, questions, *, note=None):
    """Only call with authorized private M03 readback; see the non-atomic guard below.

    status is queried twice around the narrow readback and projection. If the
    STOP epoch changes between those observations, discard the candidate. A
    separate publishing application must still fence its own commit; this is
    not a transaction that covers later network or UI publication.
    """
    need(type(identity) is HistoricalReadback and type(identity.request_id) is str
         and integer(identity.attempt, 1)
         and all(hexof(v,64) for v in (identity.plan_pin, identity.delivery_pin, identity.report_pin)))

    def gate():
        value = delivery.status(identity.request_id)
        need(type(value) is dict and value.get("request_id") == identity.request_id
             and value.get("stopped") is False and integer(value.get("stop_epoch"))
             and type(value.get("attempts")) is int and value["attempts"] == identity.attempt
             and value.get("status") == "DELIVERED")
        return value["stop_epoch"]

    before = gate()
    value = delivery.readback(identity.request_id, identity.plan_pin, expected_delivery=identity.delivery_pin)
    raw = readback_report(canonical(value).encode("utf-8"), request_id=identity.request_id,
                           attempt=identity.attempt, plan_pin=identity.plan_pin,
                           delivery_pin=identity.delivery_pin, report_pin=identity.report_pin)
    result = documentary_brief(questions, report=raw, report_pin=identity.report_pin, note=note)
    need(gate() == before)
    return result
