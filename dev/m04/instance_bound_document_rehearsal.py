"""Run two actual documentary turns using V2 contexts provided by fixture caller.

This module does not operate a Store. M01's distinct worker test validates the
production of the identifiers by a controller, not just their consumption.
"""
import secrets

from dev.m04.native_document_bridge_rehearsal import require
from dev.m04.scoped_document_attempt import check_v2, run_document_attempt_v2, SCHEMA_V2
from jarvis.core import Refusal, digest


def run_instance_pair(native, agent_class, home):
    legacy = dict(task_id=digest(b"shared-fixture"), generation=1, ticket_sha256=digest(b"shared-ticket"))
    contexts = [dict(**legacy, store_instance_id=secrets.token_hex(32),
                     lease_instance_id=secrets.token_hex(32)) for _ in range(2)]
    reports = [run_document_attempt_v2(native, agent_class, home/f"instance-{i}", **ctx,
                                       observed_count=count)
               for i, (ctx, count) in enumerate(zip(contexts, (3, 8), strict=True))]
    for i, (report, ctx) in enumerate(zip(reports, contexts, strict=True)):
        pin = report["receipt_sha256"]
        require(report["schema"] == SCHEMA_V2 and check_v2(report, **ctx, expected_receipt_sha256=pin))
        for keys in (("store_instance_id",), ("lease_instance_id",), ("store_instance_id", "lease_instance_id")):
            foreign = dict(ctx, **{k: contexts[1-i][k] for k in keys})
            try:
                check_v2(report, **foreign, expected_receipt_sha256=pin)
            except Refusal:
                pass
            else:
                raise RuntimeError("foreign documentary receipt accepted")
    return dict(real_AIAgent=True, fixture_identity_pair=True, same_legacy_fields=True,
                observed=[r["observed"] for r in reports], legitimate_receipts=2,
                foreign_store_or_lease_refusals=6, proves_controller_ownership=False, real_model_calls=0)
