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
SCHEMA_V2 = "JARVIS-M04-DOCUMENT-ATTEMPT/2"
INSTANCE_FIELDS = {"store_instance_id", "lease_instance_id"}


def hex64(s):
    return type(s) is str and re.fullmatch(r"[a-f0-9]{64}",s) is not None


def context(task_id, generation, ticket_sha256, *, store_instance_id=None, lease_instance_id=None):
    require(hex64(task_id) and type(generation) is int and 1 <= generation <= 2**31-1 and hex64(ticket_sha256))
    ctx = dict(task_id=task_id, generation=generation, ticket_sha256=ticket_sha256)
    if store_instance_id is not None or lease_instance_id is not None:
        require(hex64(store_instance_id) and hex64(lease_instance_id))
        ctx.update(store_instance_id=store_instance_id, lease_instance_id=lease_instance_id)
    return ctx


def check(report, *, task_id, generation, ticket_sha256, expected_receipt_sha256,
          store_instance_id=None, lease_instance_id=None):
    ctx = context(task_id, generation, ticket_sha256,
                  store_instance_id=store_instance_id, lease_instance_id=lease_instance_id)
    instance_bound = "store_instance_id" in ctx
    fields = EXPECTED | INSTANCE_FIELDS if instance_bound else EXPECTED
    schema = SCHEMA_V2 if instance_bound else SCHEMA
    require(type(report) is dict and report.keys()==fields and hex64(expected_receipt_sha256)
            and hex64(report["source_sha256"]) and hex64(report["verified_answer_sha256"])
            and report["schema"]==schema and report["kind"]=="ACTUAL_HERMES_SYNTHETIC_DOCUMENT_MOCK_PROVIDER"
            and canonical({k:report[k] for k in ctx})==canonical(ctx)
            and type(report["observed"]) is int and report["observed"] in (3,8)
            and type(report["line"]) is int and report["line"]==3
            and expected_receipt_sha256==report["receipt_sha256"]==
              digest(canonical({k:v for k,v in report.items() if k!="receipt_sha256"}).encode("utf-8")))
    return True


def run_document_attempt(native, agent_class, scope, *, task_id, generation, ticket_sha256,
                         observed_count=3, store_instance_id=None, lease_instance_id=None):
    ctx = context(task_id, generation, ticket_sha256,
                  store_instance_id=store_instance_id, lease_instance_id=lease_instance_id)
    schema = SCHEMA_V2 if "store_instance_id" in ctx else SCHEMA
    require(type(observed_count) is int and observed_count in (3,8))
    # New witness inside the attempt: two generations cannot replay the same fixture bytes.
    evidence=scenario(native,agent_class,Case(observed_count,secrets.token_hex(16)),scope)
    require(evidence["native_document_reads"]==1 and evidence["observed_model_api_posts"]==2
            and evidence["registration_removed"] is True and evidence["observed"]==observed_count)
    body=dict(schema=schema,kind="ACTUAL_HERMES_SYNTHETIC_DOCUMENT_MOCK_PROVIDER",**ctx,
              source_sha256=evidence["source_sha256"],verified_answer_sha256=evidence["verified_answer_sha256"],
              observed=evidence["observed"],line=evidence["line"])
    pin=digest(canonical(body).encode("utf-8"))
    report=dict(body,receipt_sha256=pin)
    check(report,**ctx,expected_receipt_sha256=pin)
    return report


def check_v2(report, *, task_id, generation, ticket_sha256, expected_receipt_sha256,
             store_instance_id, lease_instance_id):
    """Controller entry for a new receipt. Missing context is never legacy mode."""
    require(hex64(store_instance_id) and hex64(lease_instance_id))
    return check(report, task_id=task_id, generation=generation, ticket_sha256=ticket_sha256,
                 expected_receipt_sha256=expected_receipt_sha256,
                 store_instance_id=store_instance_id, lease_instance_id=lease_instance_id)


def run_document_attempt_v2(native, agent_class, scope, *, task_id, generation, ticket_sha256,
                            store_instance_id, lease_instance_id, observed_count=3):
    """Generate an instance-bound receipt; incomplete context cannot trigger a read."""
    require(hex64(store_instance_id) and hex64(lease_instance_id))
    return run_document_attempt(native, agent_class, scope, task_id=task_id, generation=generation,
                                ticket_sha256=ticket_sha256, store_instance_id=store_instance_id,
                                lease_instance_id=lease_instance_id, observed_count=observed_count)
