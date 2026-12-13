import sys, hashlib
from pathlib import Path
sys.path.insert(0,"/input/source")
from hermes_cli import kanban_db as kb, kanban_transfer as kt, kanban_db_connect as kbc

def need(value,label):
    if not value: raise RuntimeError(label)
def state(c,id):
    return tuple(c.execute("SELECT status,claim_lock,current_run_id,result FROM tasks WHERE id=?",(id,)).fetchone())
def complete(c,id,receipt,run=None):
    return kb.complete_task(c,id,result=receipt,expected_run_id=run,fire_lifecycle_hook=False)

src="m03-fence-source"
dst="m03-fence-target"
original=kb.get_current_board()
kb.create_board(src)
with kbc.connect_closing(board=src) as c:
    a=kb.create_task(c,title="synthetic effect already committed",workspace_kind="scratch",board=src)
    child=kb.create_task(c,title="dependent task",parents=[a],workspace_kind="scratch",board=src)
    b=kb.create_task(c,title="synthetic no-effect interrupted",workspace_kind="scratch",board=src)
    x=kb.create_task(c,title="negative control unbound completion",workspace_kind="scratch",board=src)
    need(kb.claim_task(c,a,claimer="m03-fixture",ttl_seconds=120) is not None,"CLAIM_A")
    need(kb.claim_task(c,b,claimer="m03-fixture",ttl_seconds=120) is not None,"CLAIM_B")
    old_a=state(c,a)[2]
    old_b=state(c,b)[2]
    # External-to-board synthetic fact: exactly one prior effect, created before the lost reply.
    effect=Path("/scratch/m03-synthetic-effect")
    with effect.open("xb") as out:
        out.write(b"synthetic effect A: committed once\n")
    receipt="sha256:"+hashlib.sha256(effect.read_bytes()).hexdigest()
    before={id:state(c,id) for id in (a,child,b,x)}
    archive=kt.export_board(src,"/scratch/m03-fence-board",include_attachments=True)
res=kt.import_board(archive["archive"],slug=dst,activate=False)
need(res["board"]==dst and not res["activated"] and kb.get_current_board()==original,"NOT_QUARANTINED")
with kbc.connect_closing(board=dst) as c:
    need(state(c,a)[0:3]==("ready",None,None) and state(c,b)[0:3]==("ready",None,None),"OLD_RUN_NOT_RELEASED")
    need(not complete(c,a,"stale reply",old_a),"OLD_RECEIPT_ACCEPTED_BEFORE_QUARANTINE")
    need(kb.block_task(c,a,kind="needs_input",reason="synthetic effect reconciliation required"),"BLOCK_A")
    need(kb.block_task(c,b,kind="needs_input",reason="synthetic effect reconciliation required"),"BLOCK_B")
    kb.recompute_ready(c)
    need(state(c,a)[0]=="blocked" and state(c,b)[0]=="blocked" and state(c,child)[0]=="todo","QUARANTINE_NOT_STICKY")
    need(kb.claim_task(c,a,claimer="m03-late") is None and kb.claim_task(c,b,claimer="m03-late") is None,"BLOCKED_TASK_READMITTED")
    need(not complete(c,a,"stale reply",old_a),"OLD_RECEIPT_ACCEPTED_IN_QUARANTINE")
    print("PASS_NATIVE_STICKY_QUARANTINE_AND_STALE_RUN_REFUSAL",flush=True)
    # Explicit fixture reconciliation: the original effect exists and matches the receipt.
    need("sha256:"+hashlib.sha256(effect.read_bytes()).hexdigest()==receipt,"EFFECT_RECEIPT_MISMATCH")
    need(complete(c,a,receipt),"SYNTHETIC_OPERATOR_RECONCILIATION_FAILED")
    need(state(c,a)[0]=="done" and state(c,a)[3]==receipt and state(c,child)[0]=="ready","RECONCILED_PARENT_CHILD")
    need(not complete(c,a,"duplicate stale receipt",old_a),"DUPLICATE_CLOSURE")
    need(effect.read_bytes()==b"synthetic effect A: committed once\n","EFFECT_BYTES_CHANGED")
    print("PASS_SYNTHETIC_RECONCILIATION_NO_REEXECUTION",flush=True)
    # Separate synthetic case: no prior effect; fixture operator explicitly releases block.
    need(kb.unblock_task(c,b),"SYNTHETIC_UNBLOCK_B")
    need(kb.claim_task(c,b,claimer="m03-new",ttl_seconds=120) is not None,"RECLAIM_B")
    new_b=state(c,b)[2]
    need(new_b is not None and new_b!=old_b,"REUSED_RUN_ID")
    need(not complete(c,b,"old run cannot close new run",old_b),"STALE_RECEIPT_CLOSED_NEW_RUN")
    need(complete(c,b,"new synthetic receipt",new_b),"VALID_NEW_RUN_REFUSED")
    need(not complete(c,b,"repeat new receipt",new_b),"DUPLICATE_NEW_COMPLETION")
    print("PASS_NATIVE_RUN_FENCING_OLD_NEW_DUPLICATE",old_b,new_b,flush=True)
    # Negative control: unbound manual completion is permitted by the native API.
    # This proves the need for an independently enforced caller/authority gate.
    need(kb.block_task(c,x,kind="needs_input",reason="synthetic negative control"),"BLOCK_NEGATIVE_CONTROL")
    need(complete(c,x,"unbound synthetic receipt"),"NEGATIVE_CONTROL_NATIVE_MANUAL_PATH_CHANGED")
    need(state(c,x)[0]=="done","NEGATIVE_CONTROL_NOT_OBSERVED")
    print("RED_UNBOUND_COMPLETION_CAN_CLOSE_BLOCKED_CARD_EXTERNAL_AUTHORITY_REQUIRED",flush=True)
    need(c.execute("PRAGMA integrity_check").fetchone()[0]=="ok","DB_INTEGRITY")
with kbc.connect_closing(board=src) as c:
    need({id:state(c,id) for id in before}==before,"SOURCE_MUTATED")
need(kb.get_current_board()==original,"ACTIVE_BOARD_CHANGED")
print("PASS_SCOPE_M03_NATIVE_FENCE_DEV_ONLY",flush=True)
