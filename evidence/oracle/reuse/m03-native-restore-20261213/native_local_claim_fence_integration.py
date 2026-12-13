"""M03 DEV: integrate exact local-only claim fence in one private native module copy.
Real native policy/binding/claim liveness/SQLite; synthetic controller only.
No gateway authentication, model, network, STOP or production activation.
"""
import hashlib,importlib.abc,importlib.util,json,os,re,sys,time
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,"/input/source")
def need(ok,label):
    if not ok: raise RuntimeError(label)
def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
PATCH = "--- a/hermes_cli/kanban_db.py\n+++ b/hermes_cli/kanban_db.py\n@@ -2609,6 +2609,7 @@\n     summary: Optional[str] = None, metadata: Optional[dict] = None,\n     created_cards: Optional[Iterable[str]] = None, expected_run_id: Optional[int] = None,\n     fire_lifecycle_hook: bool = True, force: bool = False,\n+    expected_claim_lock: Any = _UNSET,\n ) -> bool:\n     \"\"\"``running|ready|blocked|review -> done``; records ``result``.\n \n@@ -2627,6 +2628,16 @@\n     whitespace-only evidence raises :class:`EmptyCompletionError` after an\n     auditable event. Approving a card out of ``review`` stays exempt.\n     \"\"\"\n+    # Opt-in only for an externally bound controller's local comparison.\n+    # An explicitly missing claim never falls back to the manual route.\n+    claim_fenced = expected_claim_lock is not _UNSET\n+    if claim_fenced and (\n+        type(expected_run_id) is not int or expected_run_id <= 0\n+        or type(expected_claim_lock) is not str or not expected_claim_lock.strip()\n+        or force or metadata is not None or created_cards is not None\n+        or not (_substantive_text(summary) or _substantive_text(result))\n+    ):\n+        return False\n     now = int(time.time())\n     # Cheap pre-check; re-checked inside the txn to close the parent-reopen race.\n     if not _parents_satisfied(conn, task_id):\n@@ -2638,7 +2649,12 @@\n         conn, task_id, metadata, summary=summary, result=result,\n     )\n     handoff_summary = summary if summary is not None else result\n-    acceptance = prepare_acceptance(conn, task_id, expected_run_id, metadata)\n+    # The native PR prepare step can bind a contract BEFORE the terminal\n+    # transaction. The strict route refuses non-local contracts in its atomic\n+    # UPDATE and never enters that step. Existing callers are unchanged.\n+    if claim_fenced and metadata is not None:\n+        return False\n+    acceptance = None if claim_fenced else prepare_acceptance(conn, task_id, expected_run_id, metadata)\n     if acceptance is False:\n         return False\n     with write_txn(conn):\n@@ -2658,6 +2674,8 @@\n         # _claim_is_live for what \"live\" means.\n         if expected_run_id is None and not force and trow and _claim_is_live(trow):\n             raise LiveClaimError(task_id)\n+        if claim_fenced:\n+            now = int(time.time())  # authority time inside the write lock\n         sql = \"\"\"\n                 UPDATE tasks\n                    SET status       = 'done',\n@@ -2675,6 +2693,9 @@\n         if expected_run_id is not None:\n             sql += \" AND current_run_id = ?\"\n             params = (*params, int(expected_run_id))\n+        if claim_fenced:\n+            sql += \" AND status = 'running'\\n AND COALESCE(completion_contract, '') IN ('', 'local-only')\\n AND claim_lock = ?\\n AND claim_expires >= ?\\n AND EXISTS (\\n   SELECT 1 FROM task_runs r\\n   WHERE r.id = tasks.current_run_id\\n     AND r.task_id = tasks.id\\n     AND r.status = 'running'\\n     AND r.ended_at IS NULL\\n     AND r.claim_lock = tasks.claim_lock\\n     AND r.claim_expires >= ?\\n )\"\n+            params = (*params, expected_claim_lock, now, now)\n         if conn.execute(sql, params).rowcount != 1:\n             return False\n         if isinstance(metadata, dict):\n"
source=Path("/input/source/hermes_cli/kanban_db.py")
raw=source.read_bytes()
need(blob(raw)=="a2d337774b868f194f93f445f844ecc9c4b8d814","ORIGINAL_PIN")
need(blob(PATCH.encode())=="d0515af6eee5757783d3f4aeba977bd9e33fdeab","PATCH_PIN")
# Apply exact unified diff in memory, no shared source modification.
lines=raw.decode().splitlines(keepends=True)
out=[];cursor=0;old_count=new_count=old_expected=new_expected=0
for line in PATCH.splitlines(keepends=True)[2:]:
    match=re.fullmatch(r"@@ -(\d+),(\d+) \+(\d+),(\d+) @@\n",line)
    if match:
        need((old_count,new_count)==(old_expected,new_expected),"PATCH_HUNK_COUNT")
        target=int(match[1])-1
        need(target>=cursor,"PATCH_ORDER")
        out.extend(lines[cursor:target]);cursor=target
        old_expected,new_expected=int(match[2]),int(match[4]);old_count=new_count=0
    else:
        need(line[0] in " +-","PATCH_FORMAT")
        if line[0] in " -":
            need(cursor<len(lines) and lines[cursor]==line[1:],"PATCH_CONTEXT")
            cursor+=1;old_count+=1
        if line[0] in " +":
            out.append(line[1:]);new_count+=1
need((old_count,new_count)==(old_expected,new_expected),"PATCH_FINAL_HUNK_COUNT")
out.extend(lines[cursor:])
candidate="".join(out).encode()
need(blob(candidate)=="0dd1c6f60d71469ce0a70a16182facd9805e48e7","CANDIDATE_PIN")
compile(candidate,"private-kanban-db","exec")
copy=Path("/scratch/m03-private-kanban-db.py")
with copy.open("xb") as file:file.write(candidate)
class OneModule(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname=="hermes_cli.kanban_db":
            return importlib.util.spec_from_file_location(fullname,copy)
finder=OneModule()
need("hermes_cli.kanban_db" not in sys.modules,"PREIMPORTED_DB")
sys.meta_path.insert(0,finder)
try:
    from hermes_cli import kanban_db as kb,kanban_db_connect as kbc
finally:
    sys.meta_path.remove(finder)
need(Path(kb.__file__)==copy and blob(copy.read_bytes())==blob(candidate),"PRIVATE_IMPORT")
from hermes_cli.profiles import resolve_profile_env
from gateway import session_kanban as native
from agent import kanban_turn_recovery as recovery
for rel,expected in {
    "gateway/session_kanban.py":"a5c78442b6fc4629cd1fc801c4028bc1b3a75981",
    "agent/kanban_turn_recovery.py":"eecea3149168f6f7a1a56b580d5fd05633138a7b",
    "hermes_cli/kanban_db_connect.py":"3da95d714ed5fd1323acb2fb54e711127f7722b5",
}.items():
    need(blob((Path("/input/source")/rel).read_bytes())==expected,"SOURCE_PIN:"+rel)
print("PASS_PRIVATE_PATCH_IMPORT_EXACT",blob(candidate),flush=True)

board="m03-fence-integration-dev"
workspace=Path("/scratch/m03-fence-integration-workspace")
workspace.mkdir()
need(not os.environ.get("HERMES_KANBAN_TASK"),"AMBIENT_WORKER")
kb.create_board(board)
with kbc.connect_closing(board=board) as c:
    tasks=[]
    for label in ("nominal","revoked","expired"):
        tid=kb.create_task(c,title="synthetic "+label,assignee="default",
                           workspace_kind="dir",workspace_path=str(workspace),board=board)
        need(kb.claim_task(c,tid,claimer="fixture-"+label,ttl_seconds=120) is not None,"CLAIM")
        tasks.append(kb.get_task(c,tid))
profile=str(Path(resolve_profile_env("default")).resolve())
connection=SimpleNamespace(native_owner=True,authority=SimpleNamespace(profile_id=profile),
                           actor=SimpleNamespace(profile_id=profile,capabilities={"session:create"}))
config={"model":{"default":"fixture-model","provider":"custom","base_url":"http://127.0.0.1:9/v1"},
        "platform_toolsets":{"cli":["terminal"]}}
def frame(task):
    params={"board":board,"task_id":task.id,"run_id":task.current_run_id,
            "claim_lock":task.claim_lock,"db":str(kb.kanban_db_path(board=board).resolve())}
    policy,private=native.build_kanban_policy(connection,params,config)
    need(policy.source=="kanban" and not private,"POLICY")
    return {"policy":{"source":"kanban","kanban_json":policy.kanban_json}}
frames=[frame(t) for t in tasks]
contexts=[json.loads(f["policy"]["kanban_json"]) for f in frames]
def live(ctx):
    return native._bound_claim_is_live(ctx)
def finish(ctx,**extra):
    args=dict(summary="verified local synthetic comparison",expected_run_id=ctx["run_id"],
              expected_claim_lock=ctx["claim_lock"])
    args.update(extra)
    with kbc.connect_closing(board=board) as c:
        return kb.complete_task(c,ctx["task_id"],**args)
def state(ctx):
    with kbc.connect_closing(board=board) as c:
        t=kb.get_task(c,ctx["task_id"])
        events=c.execute("SELECT COUNT(*) FROM task_events WHERE task_id=? AND kind='completed'",
                         (ctx["task_id"],)).fetchone()[0]
        return (t.status,t.current_run_id,t.claim_lock,t.result,events)
try:
    a,b,c=contexts
    need(not live(a),"UNBOUND_CLAIM_ACCEPTED")
    native.bind_worker_context(frames[0])
    need(live(a) and not live(b),"BOUND_LIVENESS")
    before=state(a)
    for label,extra in (("wrong_claim",{"expected_claim_lock":"wrong"}),
                        ("null_claim",{"expected_claim_lock":None}),
                        ("wrong_run",{"expected_run_id":a["run_id"]+1000})):
        need(not finish(a,**extra) and state(a)==before,"REFUSAL:"+label)
    need(live(a) and finish(a),"STRICT_COMPLETION")
    need(state(a)[0]=="done" and state(a)[1] is None and state(a)[4]==1,"STRICT_EFFECT")
    done=state(a)
    need(not live(a) and not finish(a) and state(a)==done,"DUPLICATE")
    print("PASS_NATIVE_BOUND_LIVENESS_STRICT_CLOSURE_DUPLICATE",flush=True)
    native.bind_worker_context(frames[1])
    need(live(b),"BIND_B")
    with kbc.connect_closing(board=board) as db:
        need(kb.block_task(db,b["task_id"],kind="needs_input",reason="synthetic revoke",
                           expected_run_id=b["run_id"]),"REVOKE")
    before=state(b)
    need(not live(b) and not finish(b) and state(b)==before and before[0]=="blocked","REVOKED")
    print("PASS_NATIVE_BOUND_LIVENESS_REVOKED_CLOSURE_REFUSED",flush=True)
    native.bind_worker_context(frames[2])
    need(live(c),"BIND_C")
    # Expire only the synthetic claim in its native DB; no host clock change.
    with kbc.connect_closing(board=board) as db, kb.write_txn(db):
        expired=int(time.time())-1
        db.execute("UPDATE tasks SET claim_expires=? WHERE id=?",(expired,c["task_id"]))
        db.execute("UPDATE task_runs SET claim_expires=? WHERE id=?",(expired,c["run_id"]))
    before=state(c)
    need(not live(c) and not finish(c) and state(c)==before and before[0]=="running","EXPIRED")
    print("PASS_NATIVE_BOUND_LIVENESS_EXPIRED_CLOSURE_REFUSED",flush=True)
    with kbc.connect_closing(board=board) as db:
        need(db.execute("PRAGMA integrity_check").fetchone()[0]=="ok","DB_INTEGRITY")
    need(blob(source.read_bytes())=="a2d337774b868f194f93f445f844ecc9c4b8d814","SHARED_SOURCE_MUTATED")
    print("PASS_SCOPE_M03_NATIVE_LOCAL_CLAIM_FENCE_INTEGRATED_DEV_ONLY",flush=True)
finally:
    native._TURNS_DONE.set()
