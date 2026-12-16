"""Loopback-only read-only dashboard for a synthetic workspace."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import html
import json
import sys
import time
from http.server import BaseHTTPRequestHandler,HTTPServer
from .core import Store,Refusal
from .pilot import Workspace

def _utc_timestamp(value):
    """Format an epoch timestamp without coercing untrusted values."""
    if type(value) not in (int, float) or value < 0:
        return None
    try:
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    except (ValueError, OverflowError, OSError):
        return None

def _lease_text(task, read_at):
    deadline=task.get("lease_until")
    if deadline is None and task["status"]!="LEASED":
        return "aucun bail enregistré"
    stamp=_utc_timestamp(deadline)
    if stamp is None:
        return "UNKNOWN (échéance absente ou invalide)"
    if read_at is None:
        return f"{stamp} · UNKNOWN (lecture non attestée)"
    state="expiré à la lecture" if deadline<=read_at else "non échu à la lecture"
    return f"{stamp} · {state}"

def _read_snapshot(workspace):
    with Store(workspace.db,workspace.cache) as store:
        snapshot=workspace.status(store)
    # Attest the read only after the storage context exits successfully.
    return snapshot,time.time()

def render(snapshot, *, read_at=None):
    now=time.time()
    read_stamp=_utc_timestamp(read_at)
    if read_stamp is None or _utc_timestamp(now) is None or read_at>now:
        read_stamp="UNKNOWN"
        read_at=None
    esc=lambda x:html.escape(str(x),quote=True)
    tasks=snapshot["tasks"]
    receipts=snapshot["receipts"]
    rows=[]
    for p in snapshot["projects"]:
        project=p["id"]
        pt=[t for t in tasks if t["project"]==project]
        project_stop = "STOP projet enregistré" if p["stopped"] else "aucun arrêt propre au projet enregistré"
        stop_scope = ("STOP global applicable · " + project_stop
                      if snapshot["global_stop"] else project_stop)
        rows.append(f'<section><h2>{esc(project)}</h2><p>{esc(stop_scope)} · {len(pt)} tâche(s)</p>')
        for t in pt:
            origin=snapshot["origins"].get(t["id"]) or {}
            reason_html=""
            if t["status"] in ("BLOCK","PARK"):
                detail=("STOP_EFFECT_OUTCOME_UNKNOWN — issue de l'effet non établie"
                        if t["status"]=="BLOCK" and t.get("reason")=="STOP_EFFECT_OUTCOME_UNKNOWN"
                        else "PROPOSAL_MISMATCH — proposition invalide ou non concordante avec l’observation"
                        if t["status"]=="BLOCK" and t.get("reason")=="PROPOSAL_MISMATCH"
                        else "UNKNOWN (motif absent ou non reconnu)")
                reason_html=f'<p>Motif enregistré : {esc(detail)}</p>'
            rows.append(f'<article><div class="status">Statut enregistré : {esc(t["status"])}</div><b>{esc(t["label"] or t["op"])}</b><p>Opération : {esc(t["op"])} · Génération {esc(t["generation"])}</p><p>Échéance du bail : {esc(_lease_text(t,read_at))}</p>{reason_html}<small>Identifiant tâche : {esc(t["id"])}<br>Commit : {esc(origin.get("commit","non lié à Git"))}<br>Source SHA-256 : {esc(t["source_sha"])}</small></article>')
        rows.append("</section>")
    beat=snapshot.get("scheduler_last_observation")
    beat=beat if isinstance(beat,dict) else {}
    observed=beat.get("observed_at")
    stamp=_utc_timestamp(observed)
    if stamp is None:
        stamp="UNKNOWN (horodatage absent ou invalide)"
        age="UNKNOWN (horodatage absent ou invalide)"
    elif read_at is None:
        age="UNKNOWN (lecture non attestée)"
    elif observed>read_at:
        age="UNKNOWN (horodatage futur)"
    else:
        age=f"{int(read_at-observed)} s"
    count=lambda state:sum(t["status"]==state for t in tasks)
    return """<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>JARVIS — Pilote local</title>
<style>body{background:#10141e;color:#edf2f7;font:15px system-ui,sans-serif;margin:0;padding:24px}main{max-width:900px;margin:auto}h1{font-size:28px;margin:4px 0}h2{font-size:18px}p,small{color:#aebbd0}small{overflow-wrap:anywhere;display:block}section,.tile,article{background:#1b2232;border:1px solid #33425a;border-radius:12px;padding:14px;margin:12px 0}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px}.tile{margin:0}.num{font-size:26px;font-weight:650}.status{color:#83c9e6;font-size:12px;margin-bottom:8px}article{background:#141a26}.hint{border-left:3px solid #dcb36b;padding-left:12px}a{color:#9ed8ff}</style></head><body><main>
<header><small>JARVIS / PILOTE SYNTHÉTIQUE LOCAL</small><h1>Centre de supervision</h1><p>Lecture seule · aucune IA réelle ni accès aux projets privés</p></header>"""+f"""
<div class="grid"><div class="tile">Projets<div class="num">{len(snapshot["projects"])}</div></div><div class="tile">Tâches vérifiées<div class="num">{count("DONE_VERIFIED")}</div></div><div class="tile">Reçus<div class="num">{len(receipts)}</div></div><div class="tile">Blocages/PARK<div class="num">{count("BLOCK")+count("PARK")}</div></div></div>
<p>Compteurs de tâches enregistrées : ni achèvement d’objectif ni preuve de non-effet.</p>
<p class="hint">STOP global : {"ACTIF" if snapshot["global_stop"] else "INACTIF"} · état enregistré, quiescence non attestée</p>
<p class="hint">Dernière lecture réussie : {esc(read_stamp)}<br>Statut scheduler enregistré : {esc(beat.get("phase","UNKNOWN"))} / {esc(beat.get("reason") or beat.get("last_result") or "UNKNOWN")}<br>Dernier observed_at : {esc(stamp)}<br>Ancienneté à la lecture : {esc(age)}<br>Présence réelle du processus : UNKNOWN (présence du processus non affirmée).</p>
<p>Rafraîchir la page pour relire l'état actuel. <a href="/api/status">État JSON</a></p>"""+("".join(rows) or "<p>Aucune tâche admise.</p>")+"</main></body></html>"

def make_server(workspace,port):
    if type(port) is not int or not 0<=port<=65535:
        raise Refusal("INVALID_DASHBOARD_PORT")
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(2)
        def log_message(self,*_): pass
        def reply(self,status,body,kind="text/plain; charset=utf-8"):
            if isinstance(body,str):body=body.encode()
            self.send_response(status)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Connection","close")
            self.end_headers()
            self.wfile.write(body)
            self.close_connection=True
        def do_GET(self):
            host="127.0.0.1:"+str(self.server.server_port)
            if self.headers.get_all("Host")!=[host] or (self.headers.get("Origin") is not None and self.headers.get("Origin")!="http://"+host) or self.headers.get("Sec-Fetch-Site")=="cross-site":
                self.reply(403,"LOCAL_SCOPE_REFUSED")
                return
            if self.path not in ("/","/api/status"):
                self.reply(404,"NOT_FOUND")
                return
            try:
                snapshot,read_at=_read_snapshot(workspace)
                if self.path=="/api/status":
                    body=json.dumps(snapshot,ensure_ascii=False,sort_keys=True)
                    kind="application/json; charset=utf-8"
                else:
                    body=render(snapshot,read_at=read_at);kind="text/html; charset=utf-8"
                if len(body.encode())>2*1024*1024:
                    raise Refusal("DASHBOARD_OUTPUT_LIMIT")
            except Exception:
                self.reply(503,"SNAPSHOT_UNAVAILABLE")
                return
            self.reply(200,body,kind)
        def reject(self):self.reply(405,"READ_ONLY")
        do_POST=do_PUT=do_PATCH=do_DELETE=do_OPTIONS=reject
    return HTTPServer(("127.0.0.1",port),Handler)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace",required=True)
    parser.add_argument("--port",type=int,default=0)
    parser.add_argument("--duration",type=float,default=60)
    args=parser.parse_args()
    try:
        if not 1<=args.duration<=300:
            raise Refusal("DASHBOARD_DURATION_LIMIT")
        workspace=Workspace(args.workspace)
        with Store(workspace.db,workspace.cache):
            pass
        with make_server(workspace,args.port) as server:
            server.timeout=.2
            print(json.dumps({"status":"DASHBOARD_READY","url":"http://127.0.0.1:"+str(server.server_port),"scope":"synthetic-read-only"}),flush=True)
            until=time.monotonic()+args.duration
            while time.monotonic()<until:
                server.handle_request()
        print(json.dumps({"status":"DASHBOARD_EXITED","reason":"DURATION_LIMIT"}),flush=True)
        return 0
    except (Refusal,OSError,ValueError) as exc:
        print(json.dumps({"status":"BLOCK","reason":str(exc)}),file=sys.stderr)
        return 2
if __name__=="__main__":sys.exit(main())
