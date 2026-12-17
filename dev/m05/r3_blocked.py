"""M05 DEV · status-only R3 handoff for a known review gate, never a command."""
from jarvis.core import Refusal
from jarvis.memory import HEX64


NOTICE = "DOCUMENT_REVIEW_OR_CONSUMPTION_UNKNOWN"


def blocked_review_fields(*, project, task_id, batch_record, stored_task):
    """Build only the status/document fields, for an independently selected task.

    The controller must supply the actual row and matching batch record; this
    function is not a storage reader, an access check or a restoration policy.
    Do not call it with a user-supplied snapshot.
    """
    try:
        if (type(project) is not str or type(task_id) is not str or not HEX64.fullmatch(task_id)
                or type(batch_record) is not dict or type(stored_task) is not dict
                or batch_record.keys() != {"project", "task_id", "priority", "previous_turn",
                                           "status", "reason", "observation", "stage"}
                or batch_record["project"] != project or stored_task["project"] != project
                or batch_record["task_id"] != task_id or stored_task["id"] != task_id
                or type(batch_record["priority"]) is not int
                or batch_record["priority"] != stored_task["priority"]
                or batch_record["status"] != "BLOCK" or stored_task["status"] != "BLOCK"
                or batch_record["reason"] != NOTICE or stored_task["reason"] != NOTICE
                or batch_record["observation"] != "UNKNOWN" or batch_record["stage"] != "M06"
                or type(stored_task["generation"]) is not int or stored_task["generation"] != 1
                or type(stored_task["attempts"]) is not int or stored_task["attempts"] != 1):
            raise Refusal("R3_REVIEW_BLOCK_DRIFT")
        return {"document":None,"document_sha256":None,"document_notice":NOTICE,
                "raw_tasks":[[task_id,"BLOCK",stored_task["generation"],NOTICE,None]]}
    except Exception:
        raise Refusal("R3_REVIEW_BLOCK_UNAVAILABLE") from None
