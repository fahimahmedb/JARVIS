"""Join a trusted in-process Store callback to one actual documentary fixture run.

The controller supplies lease context, not the document or mock model. No Store
mutation, no authority grant and no assertion that a queue ticket was completed.
"""
import re
import secrets

from dev.m04.document_canary import Case
from dev.m04.native_document_agent_rehearsal import scenario
from dev.m04.native_document_bridge_rehearsal import require
from jarvis.core import canonical, digest

EXPECTED = {"schema","kind","task_id","generation","ticket_sha256","source_sha256",
            "verified_answer_sha256","observed","line","receipt_sha256"}
SCHEMA = "JARVIS-M04-DOCUMENT-ATTEMPT/1"


def hex64(s):
    return type(s) is str and re.fullmatch(r"[a-f0-9]{64}",s) is not None


def context(task_id,generation,ticket_sha256):
    require(hex64(task_id) and type(generation) is int and 1 <= generation <= 2**31-1 and hex64(ticket_sha256))
    return dict(task_id=task_id,generation=generation,ticket_sha256=ticket_sha256)


def check(report, *, task_id, generation, ticket_sha256, expected_receipt_sha256):
    ctx=context(task_id,generation,ticket_sha256)
    require(type(report) is dict and report.keys()==EXPECTED and hex64(expected_receipt_sha256)
            and hex64(report["source_sha256"]) and hex64(report["verified_answer_sha256"])
            and report["schema"]==SCHEMA and report["kind"]=="ACTUAL_HERMES_SYNTHETIC_DOCUMENT_MOCK_PROVIDER"
            and canonical({k:report[k] for k in ctx})==canonical(ctx)
            and type(report["observed"]) is int and report["observed"] in (3,8)
            and type(report["line"]) is int and report["line"]==3
            and expected_receipt_sha256==report["receipt_sha256"]==
              digest(canonical({k:v for k,v in report.items() if k!="receipt_sha256"}).encode("utf-8")))
    return True


def run_document_attempt(native,agent_class,scope,*,task_id,generation,ticket_sha256,observed_count=3):
    ctx=context(task_id,generation,ticket_sha256)
    require(type(observed_count) is int and observed_count in (3,8))
    # New witness inside the attempt: two generations cannot replay the same fixture bytes.
    evidence=scenario(native,agent_class,Case(observed_count,secrets.token_hex(16)),scope)
    require(evidence["native_document_reads"]==1 and evidence["observed_model_api_posts"]==2
            and evidence["registration_removed"] is True and evidence["observed"]==observed_count)
    body=dict(schema=SCHEMA,kind="ACTUAL_HERMES_SYNTHETIC_DOCUMENT_MOCK_PROVIDER",**ctx,
              source_sha256=evidence["source_sha256"],verified_answer_sha256=evidence["verified_answer_sha256"],
              observed=evidence["observed"],line=evidence["line"])
    pin=digest(canonical(body).encode("utf-8"))
    report=dict(body,receipt_sha256=pin)
    check(report,**ctx,expected_receipt_sha256=pin)
    return report
