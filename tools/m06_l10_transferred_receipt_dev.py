"""M06 DEV: consume the existing M04 page contract from an independent worker.

No new transport, registry, permission, memory store or model. The trusted
controller, not the worker, supplies the current grant and running guard.
Only synthetic fixtures admitted here. Not an authenticated remote protocol.
"""
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, verify_document_pages
from tools.m06_l10_receipt_dev import inspect_receipt


def inspect_transferred_receipt(grant, path, quote, pages, is_current):
    """Reuse exact coverage and citation guards; check authority before and after.

    is_current(grant, path) must enforce current HEAD AND scope/STOP externally.
    It is controller-owned, not a worker-supplied boolean. A race after return
    needs the normal controller's final admission gate. No action authorized.
    """
    if type(grant) is not DocumentGrant or not callable(is_current):
        raise Refusal("TRANSFER_CONTROLLER_REQUIRED")

    def current():
        try:
            ok = is_current(grant, path) is True
        except Exception:
            ok = False
        if not ok:
            raise Refusal("TRANSFER_AUTHORITY_NOT_CURRENT")

    class ReceivedPages:
        def read_document(self, requested, requested_path):
            if requested != grant or requested_path != path:
                raise Refusal("TRANSFER_SCOPE")
            current()
            return verify_document_pages(grant, path, pages)

        def assert_current(self, document):
            if (document.project, document.commit, document.path, document.blob) != (
                    grant.project, grant.commit, path, dict(grant.sources).get(path)):
                raise Refusal("TRANSFER_SCOPE")
            current()

    current()
    result = inspect_receipt(ReceivedPages(), grant, path, quote)
    current()
    return {**result, "controller_coverage": "COMPLETE_VERIFIED",
            "claim_status": "UNKNOWN", "authority_granted": False}
