"""Loopback-only read-only dashboard for a synthetic workspace."""
from __future__ import annotations
import argparse
import html
import json
import sys
import time
from urllib.parse import parse_qs
from .owner_auth import OwnerAuth,init_key,read_key
from http.server import BaseHTTPRequestHandler,HTTPServer
from .core import Store,Refusal
from .pilot import Workspace

def render(snapshot,controls=None):
    esc=lambda x:html.escape(str(x),quote=True)
    tasks=snapshot["tasks"]
    receipts=snapshot["receipts"]
    rows=[]
    for p in snapshot["projects"]:
        project=p["id"]
        pt=[t for t in tasks if t["project"]==project]
        rows.append(f'<section><h2>{esc(project)}</h2><p>{"STOP projet" if p["stopped"] else "Non arrêté"} · {len(pt)} tâche(s)</p>')
        for t in pt:
            origin=snapshot["origins"].get(t["id"]) or {}
            rows.append(f'<article><div class="status">{esc(t["status"])}</div><b>{esc(t["label"] or t["op"])}</b><p>Opération : {esc(t["op"])} · Génération {esc(t["generation"])}</p><small>Commit : {esc(origin.get("commit","non lié à Git"))}<br>Source SHA-256 : {esc(t["source_sha"])}</small></article>')
        rows.append("</section>")
    beat=snapshot.get("scheduler_last_observation") or {}
    count=lambda state:sum(t["status"]==state for t in tasks)
    controls_html=""
    if controls is not None:
        controls_html='<section><h2>Commandes OWNER locales</h2><p>Une modification concurrente exige de recharger la page.</p>'
        for c in controls:
            controls_html+=f'<form method="post" action="/api/control"><input type="hidden" name="action" value="{esc(c["action"])}"><input type="hidden" name="project" value="{esc(c["project"])}"><input type="hidden" name="event_count" value="{esc(c["event_count"])}"><input type="hidden" name="token" value="{esc(c["token"])}"><button type="submit">{esc(c["action"].upper())} — {esc(c["project"])}</button></form>'
        controls_html+="</section>"
    return """<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>JARVIS — Pilote local</title>
<style>body{background:#10141e;color:#edf2f7;font:15px system-ui,sans-serif;margin:0;padding:24px}main{max-width:900px;margin:auto}h1{font-size:28px;margin:4px 0}h2{font-size:18px}p,small{color:#aebbd0}small{overflow-wrap:anywhere;display:block}section,.tile,article{background:#1b2232;border:1px solid #33425a;border-radius:12px;padding:14px;margin:12px 0}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px}.tile{margin:0}.num{font-size:26px;font-weight:650}.status{color:#83c9e6;font-size:12px;margin-bottom:8px}article{background:#141a26}.hint{border-left:3px solid #dcb36b;padding-left:12px}a{color:#9ed8ff}button{padding:10px 16px;margin:5px 0;background:#26344a;color:#fff;border:1px solid #536a88;border-radius:8px;font:inherit;width:100%;text-align:left}</style></head><body><main>
<header><small>JARVIS / PILOTE SYNTHÉTIQUE LOCAL</small><h1>Centre de supervision</h1><p>Supervision locale · aucune IA réelle ni accès aux projets privés</p></header>"""+f"""
<div class="grid"><div class="tile">Projets<div class="num">{len(snapshot["projects"])}</div></div><div class="tile">Tâches vérifiées<div class="num">{count("DONE_VERIFIED")}</div></div><div class="tile">Reçus<div class="num">{len(receipts)}</div></div><div class="tile">Blocages/PARK<div class="num">{count("BLOCK")+count("PARK")}</div></div></div>
<p class="hint">STOP global : {"ACTIF" if snapshot["global_stop"] else "INACTIF"} · Dernière observation : {esc(beat.get("phase","aucune"))} / {esc(beat.get("reason") or beat.get("last_result") or "UNKNOWN")} · présence du processus non affirmée.</p>
<p>Rafraîchir la page pour relire l'état actuel. <a href="/api/status">État JSON</a></p>"""+controls_html+("".join(rows) or "<p>Aucune tâche admise.</p>")+"</main></body></html>"

def make_server(workspace,port,owner_auth=None):
    if type(port) is not int or not 0<=port<=65535:
        raise Refusal("INVALID_DASHBOARD_PORT")
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(2)
        def log_message(self,*_): pass
        def reply(self,status,body,kind="text/plain; charset=utf-8",extra=None):
            if isinstance(body,str):body=body.encode()
            self.send_response(status)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action "+("'self'" if owner_auth else "'none'"))
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Connection","close")
            for k,v in (extra or {}).items():self.send_header(k,v)
            self.end_headers()
            self.wfile.write(body)
            self.close_connection=True
        def scope_ok(self,post=False):
            host="127.0.0.1:"+str(self.server.server_port)
            origins=self.headers.get_all("Origin") or []
            if self.headers.get_all("Host")!=[host] or (origins and origins!=["http://"+host]) or (post and origins!=["http://"+host]) or self.headers.get("Sec-Fetch-Site")=="cross-site":
                self.reply(403,"LOCAL_SCOPE_REFUSED")
                return False
            if owner_auth is not None and not owner_auth.authorized(self.headers.get_all("Authorization") or []):
                self.reply(401,"OWNER_AUTH_REQUIRED",extra={"WWW-Authenticate":'Basic realm="JARVIS local OWNER", charset="UTF-8"'})
                return False
            return True
        def controls(self,snapshot):
            statuses={p["id"]:bool(p["stopped"]) for p in snapshot["projects"]}
            targets=[("global",snapshot["global_stop"])]+[(p["project"],statuses.get(p["project"],False)) for p in workspace.catalog()]
            return [dict(action=("resume" if stopped else "stop"),project=project,event_count=snapshot["event_count"],token=owner_auth.token("resume" if stopped else "stop",project,snapshot["event_count"])) for project,stopped in targets]
        def do_GET(self):
            if not self.scope_ok():return
            if self.path not in ("/","/api/status"):
                self.reply(404,"NOT_FOUND")
                return
            try:
                with Store(workspace.db,workspace.cache) as store:
                    snapshot=workspace.status(store)
                controls=self.controls(snapshot) if owner_auth is not None else None
                if self.path=="/api/status":
                    if controls is not None:snapshot["owner_controls"]=controls
                    body=json.dumps(snapshot,ensure_ascii=False,sort_keys=True)
                    kind="application/json; charset=utf-8"
                else:
                    body=render(snapshot,controls);kind="text/html; charset=utf-8"
                if len(body.encode())>2*1024*1024:raise Refusal("DASHBOARD_OUTPUT_LIMIT")
            except Exception:
                self.reply(503,"SNAPSHOT_UNAVAILABLE")
                return
            self.reply(200,body,kind)
        def do_POST(self):
            if owner_auth is None:
                self.reply(405,"READ_ONLY")
                return
            if not self.scope_ok(post=True):return
            if self.path!="/api/control":
                self.reply(404,"NOT_FOUND");return
            try:
                lengths=self.headers.get_all("Content-Length")
                if not lengths or len(lengths)!=1 or self.headers.get_all("Transfer-Encoding") or self.headers.get_content_type()!="application/x-www-form-urlencoded":
                    raise ValueError("request framing")
                n=int(lengths[0])
                if not 1<=n<=4096:raise ValueError("request size")
                raw=self.rfile.read(n)
                if len(raw)!=n:raise ValueError("incomplete")
                fields=parse_qs(raw.decode("ascii"),strict_parsing=True,keep_blank_values=True,max_num_fields=4)
                if set(fields)!={"action","project","event_count","token"} or any(len(v)!=1 for v in fields.values()):
                    raise ValueError("schema")
                v={k:x[0] for k,x in fields.items()}
                if v["action"] not in ("stop","resume") or v["project"] not in {"global",*(p["project"] for p in workspace.catalog())} or not v["event_count"].isascii() or not v["event_count"].isdigit() or len(v["event_count"])>12:
                    raise ValueError("value")
                count=int(v["event_count"])
            except (ValueError,UnicodeError,OSError):
                self.reply(400,"INVALID_CONTROL_REQUEST");return
            if not owner_auth.verify(v["token"],v["action"],v["project"],count):
                self.reply(403,"CONTROL_TOKEN_REFUSED");return
            try:
                with Store(workspace.db,workspace.cache) as store:
                    result=store.stop(None if v["project"]=="global" else v["project"],v["action"]=="stop",expected_event_count=count,register=True,actor="OWNER_HTTP_LOCAL")
            except Refusal as exc:
                self.reply(409,"CONTROL_SNAPSHOT_STALE" if str(exc)=="STALE_CONTROL_SNAPSHOT" else "CONTROL_REFUSED");return
            except Exception:
                self.reply(503,"CONTROL_UNAVAILABLE");return
            if self.headers.get("Accept")=="application/json":
                self.reply(200,json.dumps(result),"application/json; charset=utf-8")
            else:
                self.reply(303,"CONTROL_RECORDED",extra={"Location":"/"})
        def reject(self):self.reply(405,"READ_ONLY")
        do_PUT=do_PATCH=do_DELETE=do_OPTIONS=reject
    return HTTPServer(("127.0.0.1",port),Handler)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace",required=True)
    parser.add_argument("--port",type=int,default=0)
    parser.add_argument("--duration",type=float,default=60)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--owner-control",action="store_true")
    modes.add_argument("--init-auth",action="store_true")
    args=parser.parse_args()
    try:
        if not 1<=args.duration<=300:
            raise Refusal("DASHBOARD_DURATION_LIMIT")
        workspace=Workspace(args.workspace)
        with Store(workspace.db,workspace.cache):
            pass
        if args.init_auth:
            init_key(workspace)
            print(json.dumps({"status":"OWNER_KEY_CREATED","filename":"owner.key","secret_printed":False}))
            return 0
        owner=OwnerAuth(read_key(workspace)) if args.owner_control else None
        with make_server(workspace,args.port,owner) as server:
            server.timeout=.2
            print(json.dumps({"status":"DASHBOARD_READY","url":"http://127.0.0.1:"+str(server.server_port),"scope":"synthetic-owner-control" if owner else "synthetic-read-only"}),flush=True)
            until=time.monotonic()+args.duration
            while time.monotonic()<until:
                server.handle_request()
        print(json.dumps({"status":"DASHBOARD_EXITED","reason":"DURATION_LIMIT"}),flush=True)
        return 0
    except (Refusal,OSError,ValueError) as exc:
        print(json.dumps({"status":"BLOCK","reason":str(exc)}),file=sys.stderr)
        return 2
if __name__=="__main__":sys.exit(main())
