"""M03 DEV native dispatcher / local authenticated gateway / durable admission.
Loopback synthetic HTTP only, no real model, tool effect, credential or project.
"""
import ast,asyncio,contextlib,hashlib,importlib.util,json,os,socket,sqlite3,subprocess,sys,threading,time
from contextlib import closing,contextmanager
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus
root=Path("/input/source");home=Path(os.environ["HERMES_HOME"])
def need(ok,label):
    if not ok:raise RuntimeError(label)
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
pins={"gateway/session_kanban.py":"a5c78442b6fc4629cd1fc801c4028bc1b3a75981","hermes_cli/kanban_db.py":"a2d337774b868f194f93f445f844ecc9c4b8d814","hermes_cli/kanban_db_dispatch.py":"64edb768af3e403e444caa3310f8c28ab117a197","hermes_cli/kanban_worker_client.py":"3632b00447a000438d6588613f327d4057a8d7b2","hermes_cli/process_identity.py":"7f1f8149210acce93d16c9fb16faccc73b68f18f","tests/gateway/fixtures/local_recovery_probe.py":"ddda02072f142e5fb13aa286ee6a3cac78acc233","tests/gateway/test_normal_runtime_boot.py":"9eb864dc9586e2a8ac03957c29d12c0fb16ab000","tests/gateway/fixtures/kanban_owner_probe.py":"17ca0150f4d94650719de7ab09dc9995414d122f"}
pins.update({"gateway/session_managed_worker.py":"247368dc78ec32d4993b301451efc3ebde2aa413","gateway/session_worker_reservation.py":"05e64f86ae68dc53f45a161bd1bf8a1ee5ebed30","agent/managed_worker.py":"1da476cbde7ba510c3e90d72967c6b24de4a1a0a","gateway/session_managed_worker_log.py":"7fe389e95de625696dc19059c9778f13a40ee5a3","agent/runtime_session_store.py":"96e23fc3132cca5475eb7253fa70f9636930125e"})
for p,s in pins.items():need(blob((root/p).read_bytes())==s,"PIN:"+p)
need((os.getuid(),os.getgid(),os.getgroups())==(994,987,[987]),"IDENTITY")
st=dict(x.split(":",1) for x in Path("/proc/self/status").read_text().splitlines() if ":" in x)
need(st["NoNewPrivs"].strip()=="1" and int(st["CapEff"].strip(),16)==0,"PRIVILEGES")
need({x.split(":",1)[0].strip() for x in Path("/proc/self/net/dev").read_text().splitlines() if ":" in x}=={"lo"},"NETWORK")
need(not Path("/var/lib/jarvis-qual").exists() and not Path("/home/user").exists(),"HOST_PATH")
need(os.statvfs(root).f_flag & os.ST_RDONLY and os.statvfs("/scratch/app").f_flag & os.ST_RDONLY,"RO")
need(subprocess.check_output(["/usr/bin/git","--no-optional-locks","-c","core.fsmonitor=false","-C",str(root),"rev-parse","HEAD"],text=True,timeout=10).strip()=="750c82d8c6ea29fe0d431cd71d4baef86692eb64","HEAD")
sys.path.insert(0,str(root))
def helpers(path,names):
    nodes=[x for x in ast.parse((root/path).read_bytes()).body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name in names]
    need({x.name for x in nodes}==set(names),"HELPER_SELECTION")
    exec(compile(ast.Module(body=nodes,type_ignores=[]),path,"exec"),globals())
helpers("tests/gateway/test_normal_runtime_boot.py",["control"])
helpers("tests/gateway/fixtures/local_recovery_probe.py",["rpc","websocket","seed_offline_models_dev","daemon"])
gpath=Path("/fixture/native_bound_read_guard_v2_dev.py")
need(blob(gpath.read_bytes())=="12f113cfd7aa3d6e563eb3f501aa8be093c040c9","M03_GUARD_PIN")
spec=importlib.util.spec_from_file_location("m03_guard",gpath)
guard=importlib.util.module_from_spec(spec);sys.modules[spec.name]=guard;spec.loader.exec_module(guard)
print("PASS_PINS_ISOLATION_HELPER_REUSE",flush=True)
import os,re,stat

def diagnostic_projection(path):
    # Only emit fixed labels and numeric line numbers from a bounded fixture-owned log.
    allowed={"session_managed_worker.py","session_worker_reservation.py","managed_worker.py","runtime_session_store.py","session_kanban.py"}
    reasons=("invalid_worker_frame","managed_worker_failed","worker_not_live","permission_denied","owner_unavailable","stale_epoch","stale_kanban_claim","TypeError","AttributeError","ModuleNotFoundError","ImportError")
    out={"available":False,"frames":[],"reasons":[]}
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as f:
            s=os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1:return out
            f.seek(max(0,s.st_size-32768))
            raw=f.read(32768).decode("utf-8",errors="replace")
    except OSError:return out
    out["available"]=True
    for name,line in re.findall(r'File "[^"\n]*/([A-Za-z_]+\.py)", line ([0-9]{1,6})\b',raw):
        if name in allowed:out["frames"].append([name,int(line)])
    out["frames"]=out["frames"][-16:]
    out["reasons"]=[reason for reason in reasons if re.search(r'(?<![A-Za-z0-9_])'+re.escape(reason)+r'(?![A-Za-z0-9_])',raw)]
    return out

def diagnostic_http_route(path):
    # Do not echo arbitrary URLs, paths, query strings, headers or bodies.
    return path if path in ("/v1/chat/completions","/v1/models","/models","/api/tags","/api/show","/health") else "other"

class Peer(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def record_route(self,method):
        key=method+":"+diagnostic_http_route(self.path)
        with self.server.route_lock:
            self.server.routes[key]=self.server.routes.get(key,0)+1
    def do_GET(self):
        self.record_route("GET")
        self.server.rejected_http+=1;self.send_error(405)
    def do_POST(self):
        self.record_route("POST")
        try:
            n=int(self.headers["Content-Length"])
            need(0<n<=1048576,"HTTP_REQUEST_SIZE")
            body=json.loads(self.rfile.read(n))
            if self.path!="/v1/chat/completions" or not isinstance(body.get("messages"),list):
                self.server.rejected_http+=1;raise RuntimeError("HTTP_PATH")
            self.server.requests+=1;self.server.entered.set()
            need(self.server.release.wait(55),"FIXTURE_RELEASE_TIMEOUT")
            msg={"role":"assistant","content":"M03_SYNTHETIC_NO_EXTERNAL_EFFECT"}
            raw=json.dumps({"id":"fixture","choices":[{"index":0,"message":msg,"finish_reason":"stop"}],"usage":{"prompt_tokens":10,"completion_tokens":5,"total_tokens":15}}).encode()
            kind="application/json"
            if body.get("stream"):
                raw=("data: "+json.dumps({"id":"fixture","choices":[{"index":0,"delta":msg,"finish_reason":"stop"}]})+"\n\ndata: [DONE]\n\n").encode();kind="text/event-stream"
            self.send_response(200);self.send_header("Content-Type",kind);self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
        except Exception:
            self.server.failed=True
            try:self.send_error(400)
            except OSError:pass

def diagnostic_verdict(strict, task_state, run_state, valid_statuses, client_exit, peer_reached, requests):
    # Native board reconciliation is not OS quiescence, nor authorization to resume.
    board_reconciled = bool(task_state and run_state and task_state[0] in valid_statuses
        and task_state[0] != "running" and tuple(task_state[1:]) == (None, None, None, None)
        and run_state[0] in ("done", "blocked", "crashed", "timed_out", "failed", "released")
        and type(run_state[1]) is int and run_state[1] > 0 and run_state[2] is None)
    transport_ok = (type(client_exit) is int and client_exit == 0 and peer_reached is True
        and type(requests) is int and requests > 0)
    return dict(strict_authority_dev=strict is True, board_reconciled=board_reconciled,
                synthetic_transport_ok=transport_ok, quiescence_proven=False)

def main():
    need(home==Path("/scratch/state") and not list(home.iterdir()),"FRESH_HOME")
    os.environ["HERMES_KANBAN_HOME"]=str(home)
    from hermes_cli import kanban_db as kb,kanban_db_dispatch as dispatch
    from hermes_cli.kanban_db_connect import connect as board_connect
    from hermes_cli.process_identity import worker_birth
    from agent import estop
    import psutil
    workspace=home/"workspace";workspace.mkdir()
    peer=ThreadingHTTPServer(("127.0.0.1",0),Peer)
    peer.entered=threading.Event();peer.release=threading.Event();peer.requests=0;peer.failed=False;peer.rejected_http=0;peer.routes={};peer.route_lock=threading.Lock()
    threading.Thread(target=peer.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{peer.server_port}/v1"
    os.environ.update(HERMES_KANBAN_HOME=str(home),OPENAI_API_KEY="loopback-only",OPENAI_BASE_URL=url,PYTHONPATH=str(root),PYTHONDONTWRITEBYTECODE="1",PYTHONUNBUFFERED="1")
    cfg={"gateway":{"multiplex_profiles":False},"model":{"provider":"custom","default":"loop-model","base_url":url},"auxiliary":{"title_generation":{"enabled":False}},"updates":{"check":False},"platform_toolsets":{"cli":["kanban"]},"terminal":{"backend":"local"},"agent":{"api_max_retries":1},"kanban":{"dispatch_in_gateway":False}}
    (home/"config.yaml").write_text(json.dumps(cfg))
    kb.create_board("owned")
    with closing(board_connect(board="owned")) as conn:
        tid=kb.create_task(conn,title="M03_SYNTHETIC_ADMISSION",body="Return a synthetic acknowledgement only. No external action.",assignee="default",workspace_kind="dir",workspace_path=str(workspace))
        kb.recompute_ready(conn)
    board=kb.kanban_db_path(board="owned").resolve()
    need(board.is_relative_to(home),"BOARD_SCOPE")
    # Exact launcher binding pattern of upstream owned probe; no patched dispatcher.
    dispatch._resolve_hermes_argv=lambda:[sys.executable,"-m","hermes_cli.main"]
    clients=[];original_popen=subprocess.Popen
    def spawn(*args,**kwargs):
        child=original_popen(*args,**kwargs)
        if isinstance(args[0],(list,tuple)) and "hermes_cli.kanban_worker_client" in args[0]:clients.append(child)
        return child
    def markers(run_id):
        with closing(board_connect(board="owned")) as conn:
            rows=conn.execute("SELECT kind,payload FROM task_events WHERE task_id=? AND run_id=? AND kind IN ('owner_admitted','worker_bound') ORDER BY id",(tid,run_id)).fetchall()
        need([r[0] for r in rows]==["owner_admitted","worker_bound"],"NATIVE_MARKERS_UNIQUE")
        return tuple(json.loads(r[1]) for r in rows)
    def admissions(path,sid,rid):
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
            db.row_factory=sqlite3.Row
            return [dict(r) for r in db.execute("SELECT * FROM session_admissions WHERE session_id=? AND request_id=?",(sid,rid))]
    def observe(run_id):
        with closing(sqlite3.connect(board.as_uri()+"?mode=ro",uri=True)) as db:
            task=db.execute("SELECT status,worker_pid FROM tasks WHERE id=?",(tid,)).fetchone()
            run=db.execute("SELECT status,worker_pid FROM task_runs WHERE id=? AND task_id=?",(run_id,tid)).fetchone()
            kinds=[r[0] for r in db.execute("SELECT kind FROM task_events WHERE task_id=? AND run_id=? ORDER BY id",(tid,run_id))]
        return {"task":task,"run":run,"kinds":kinds[-20:],"children":[[p.pid,p.poll()] for p in clients],"http":peer.requests,"rejected_http":peer.rejected_http,"peer_failed":peer.failed}
    def diagnostic(run_id):
        print("M03_DIAG_BOARD",json.dumps(observe(run_id),sort_keys=True),flush=True)
        for label,path in (("MANAGED",home/"logs"/"managed-worker.log"),("OWNER",home/"restart.log")):
            print("M03_DIAG_PROJECTION_"+label,json.dumps(diagnostic_projection(path),sort_keys=True),flush=True)
        with peer.route_lock:
            print("M03_DIAG_HTTP_ROUTES",json.dumps(peer.routes,sort_keys=True),flush=True)
    report={}
    try:
        with daemon(root,home,dict(os.environ),barrier=False) as (proc,desc):
            need(desc["api_origin"].startswith("http://127.0.0.1:"),"LOOPBACK_GATEWAY")
            async def no_ticket():
                try:
                    async with connect(desc["api_origin"].replace("http:","ws:")+"/api/ws"):
                        raise RuntimeError("UNAUTHENTICATED_WS_ACCEPTED")
                except InvalidStatus:pass
            asyncio.run(no_ticket());print("PASS_NATIVE_UNAUTHENTICATED_WS_REFUSED",flush=True)
            subprocess.Popen=spawn
            try:
                with closing(board_connect(board="owned")) as conn:
                    out=dispatch.dispatch_once(conn,board="owned",max_spawn=1)
                    need([x[0] for x in out.spawned]==[tid],"DISPATCH_ONE")
                    task=kb.get_task(conn,tid)
                # Admission is a durable native boundary, not a model HTTP response.
                deadline=time.monotonic()+45
                while time.monotonic()<deadline:
                    snapshot=observe(task.current_run_id)
                    if "owner_admitted" in snapshot["kinds"] and "worker_bound" in snapshot["kinds"]:break
                    if clients and all(p.poll() is not None for p in clients):break
                    time.sleep(.2)
                snapshot=observe(task.current_run_id)
                if not ("owner_admitted" in snapshot["kinds"] and "worker_bound" in snapshot["kinds"] and len(clients)==1 and clients[0].poll() is None):
                    diagnostic(task.current_run_id)
                    raise RuntimeError("NATIVE_ADMISSION_MARKERS_OR_LIVE_SUBMITTER_MISSING")
                print("PASS_NATIVE_MARKERS_BEFORE_HTTP_DEPENDENCY",snapshot["http"],flush=True)
                params=dict(board="owned",task_id=tid,run_id=task.current_run_id,claim_lock=task.claim_lock,db=str(board))
                om,wm=markers(task.current_run_id)
                need(om["pid"]==proc.pid and worker_birth(psutil.Process(proc.pid))==om["birth"],"OWNER_PROCESS_IDENTITY")
                need(wm["pid"]!=proc.pid and wm["pid"]!=clients[0].pid and wm["claim_lock"]==task.claim_lock,"BOUND_WORKER_IDENTITY")
                need(psutil.Process(wm["pid"]).uids().real==994 and psutil.Process(wm["pid"]).is_running(),"BOUND_WORKER_LIVE")
                live=dispatch._process_fingerprint(wm["pid"]);need(live==wm["started_at"],"BOUND_NATIVE_FINGERPRINT")
                submitter=clients[0].pid
                submitter_fp=dispatch._process_fingerprint(submitter)
                need(submitter_fp is not None,"SUBMITTER_FINGERPRINT_UNREADABLE")
                with closing(sqlite3.connect(board.as_uri()+"?mode=ro",uri=True)) as db:
                    pair=db.execute("SELECT t.worker_pid,r.worker_pid,t.worker_started_at,r.worker_started_at FROM tasks t JOIN task_runs r ON r.id=t.current_run_id AND r.task_id=t.id WHERE t.id=? AND r.id=?",(tid,task.current_run_id)).fetchone()
                need(pair==(submitter,submitter,submitter_fp,submitter_fp),"NATIVE_SUBMITTER_ROW_IDENTITY")
                print("PASS_NATIVE_SUBMITTER_ROW_IDENTITIES_DISTINCT_FROM_BOUND_WORKER",flush=True)
                rid="kanban:"+json.dumps(["owned",tid,task.current_run_id],separators=(",",":"))
                odb=Path(om["db"]).resolve(strict=True);need(odb==home/"state.db" and om["request_id"]==rid,"OWNER_DB_SCOPE")
                rows=admissions(odb,om["session_id"],rid);need(len(rows)==1,"ONE_DURABLE_ADMISSION");original=rows[0]
                async def retry():
                    async with websocket(home,desc) as ws:
                        a=await rpc(ws,"kanban.run",**params);b=await rpc(ws,"kanban.run",**params)
                        need("result" in a and "result" in b and a["result"]["session_id"]==b["result"]["session_id"]==om["session_id"],"IDEMPOTENT_SESSION")
                        need(a["result"]["receipt"]["admission_id"]==b["result"]["receipt"]["admission_id"],"IDEMPOTENT_ADMISSION")
                        wrong=await rpc(ws,"kanban.run",**(params|{"claim_lock":"foreign-fixture"}))
                        need("error" in wrong and "result" not in wrong,"FORGED_CLAIM_REFUSED")
                        return a["result"]["receipt"]
                receipt=asyncio.run(retry())
                need(len(admissions(odb,om["session_id"],rid))==1 and markers(task.current_run_id)==(om,wm),"NO_DUPLICATE_NATIVE_MARKERS")
                need(receipt["admission_id"]==original["admission_id"],"RECEIPT_ROW_IDENTITY")
                print("PASS_NATIVE_AUTH_ADMISSION_AND_BOUND_WORKER",proc.pid,clients[0].pid,wm["pid"],flush=True)
                print("PASS_NATIVE_RETRY_SINGLE_ADMISSION_FORGED_CLAIM_REFUSED",flush=True)
                fs=board.stat()
                authority=guard.BoundAuthority("owned",str(board),fs.st_dev,fs.st_ino,tid,task.current_run_id,task.claim_lock,wm["pid"],wm["started_at"],str(odb),om["session_id"],om["pid"],om["birth"],submitter,submitter_fp)
                def receipt_matches(a):
                    rows=admissions(odb,a.session_id,rid)
                    return len(rows)==1 and rows[0]["admission_id"]==receipt["admission_id"] and rows[0].get("principal_id")==original.get("principal_id") and bool(original.get("principal_id")) and rows[0]["status"] not in ("unknown","terminal") and worker_birth(psutil.Process(a.owner_pid))==a.owner_birth
                need(receipt_matches(authority),"INDEPENDENT_NATIVE_RECEIPT_MATCH")
                def process_alive(pid):
                    try:
                        process=psutil.Process(pid)
                        return process.uids().real==994 and process.is_running() and process.status() not in (psutil.STATUS_ZOMBIE,psutil.STATUS_DEAD)
                    except (psutil.Error,OSError):return False
                def admitted():return guard.strict_bound_read(authority,fingerprint=dispatch._process_fingerprint,process_alive=process_alive,stop_clear=lambda:not estop.is_engaged(),reconciled=lambda:True,owner_receipt_matches=receipt_matches)
                def complete_fp(fp):
                    epoch,start=fp.split("|");boot,sep,pid1=epoch.partition(":")
                    return bool(boot and sep and pid1.isdecimal() and start.isdecimal())
                complete=complete_fp(live) and complete_fp(submitter_fp);strict=admitted()
                print("STRICT_READ_REAL_ADMISSION",strict,"COMPLETE_EPOCH",complete,flush=True)
                need(strict is complete,"STRICT_GUARD_UNEXPECTED_RESULT")
                report.update(native_auth=True,unique_admission=True,owner_marker=True,worker_marker=True,forged_claim_refused=True,independent_receipt=True,strict_guard=strict,complete_epoch=complete,worker_pid=wm["pid"],owner_pid=proc.pid,submitter_pid=clients[0].pid)
                peer.release.set()
                end=time.monotonic()+35
                while clients[0].poll() is None and time.monotonic()<end:time.sleep(.1)
                need(clients[0].poll() is not None,"SUBMITTER_TERMINAL")
                dispatch.reap_worker_zombies()
                with closing(board_connect(board="owned")) as conn:
                    dispatch.dispatch_once(conn,board="owned",max_spawn=0)
                with closing(sqlite3.connect(board.as_uri()+"?mode=ro",uri=True)) as db:
                    db.execute("BEGIN")
                    task_state=db.execute("SELECT status,current_run_id,claim_lock,claim_expires,worker_pid FROM tasks WHERE id=?",(tid,)).fetchone()
                    run_state=db.execute("SELECT status,ended_at,claim_expires FROM task_runs WHERE id=? AND task_id=?",(task.current_run_id,tid)).fetchone()
                    integrity=db.execute("PRAGMA integrity_check").fetchone()[0]
                terminal=task_state[0] if task_state else None
                need(integrity=="ok" and not admitted(),"AFTER_TERMINAL_GUARD_REFUSED")
                if peer.failed or peer.rejected_http:
                    diagnostic(task.current_run_id);raise RuntimeError("UNEXPECTED_FIXTURE_HTTP")
                report.update(terminal_task=terminal,terminal_client_exit=clients[0].returncode,after_terminal_guard_refused=True,requests=peer.requests,peer_reached=peer.entered.is_set(),external_effect=False,model=False)
                verdict=diagnostic_verdict(strict,task_state,run_state,kb.VALID_STATUSES,clients[0].returncode,peer.entered.is_set(),peer.requests)
                report.update(verdict,terminal_run=run_state[0] if run_state else None)
                print("PASS_TERMINAL_GUARD_REFUSED",terminal,clients[0].returncode,flush=True)
                print("M03_DIAGNOSTIC_VERDICT",json.dumps(verdict,sort_keys=True),flush=True)
            finally:subprocess.Popen=original_popen
    finally:
        peer.release.set()
        for child in clients:
            if child.poll() is None:child.kill()
            child.wait(timeout=10)
        peer.shutdown();peer.server_close()
    Path("/scratch/receipt.json").write_text(json.dumps(report,sort_keys=True))
    if not all(report[k] is True for k in ("strict_authority_dev","board_reconciled","synthetic_transport_ok")):
        raise RuntimeError("R2_DIAGNOSTIC_INCOMPLETE")
    print("PASS_SCOPE_M03_NATIVE_AUTHENTICATED_ADMISSION_AND_RECONCILED_BOARD_DEV_ONLY",flush=True)
if __name__=="__main__":main()
