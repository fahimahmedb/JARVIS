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

_PILOT_CSS = "body{background:#10141e;color:#edf2f7;font:15px system-ui,sans-serif;margin:0;padding:24px}main{max-width:900px;margin:auto}h1{font-size:28px;margin:4px 0}h2{font-size:18px}p,small{color:#aebbd0}small{overflow-wrap:anywhere;display:block}section,.tile,article{background:#1b2232;border:1px solid #33425a;border-radius:12px;padding:14px;margin:12px 0}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px}.tile{margin:0}.num{font-size:26px;font-weight:650}.status{color:#83c9e6;font-size:12px;margin-bottom:8px}article{background:#141a26}.hint{border-left:3px solid #dcb36b;padding-left:12px}a{color:#9ed8ff}"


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
        rows.append(f'<section><h2>{esc(project)}</h2><p>{"STOP projet" if p["stopped"] else "Non arrêté"} · {len(pt)} tâche(s)</p>')
        for t in pt:
            origin=snapshot["origins"].get(t["id"]) or {}
            rows.append(f'<article><div class="status">Statut enregistré : {esc(t["status"])}</div><b>{esc(t["label"] or t["op"])}</b><p>Opération : {esc(t["op"])} · Génération {esc(t["generation"])}</p><p>Échéance du bail : {esc(_lease_text(t,read_at))}</p><small>Commit : {esc(origin.get("commit","non lié à Git"))}<br>Source SHA-256 : {esc(t["source_sha"])}</small></article>')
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
<style>"""+_PILOT_CSS+"""</style></head><body><main>
<header><small>JARVIS / PILOTE SYNTHÉTIQUE LOCAL</small><h1>Centre de supervision</h1><p>Lecture seule · aucune IA réelle ni accès aux projets privés</p></header>"""+f"""
<div class="grid"><div class="tile">Projets<div class="num">{len(snapshot["projects"])}</div></div><div class="tile">Tâches vérifiées<div class="num">{count("DONE_VERIFIED")}</div></div><div class="tile">Reçus<div class="num">{len(receipts)}</div></div><div class="tile">Blocages/PARK<div class="num">{count("BLOCK")+count("PARK")}</div></div></div>
<p class="hint">STOP global : {"ACTIF" if snapshot["global_stop"] else "INACTIF"}</p>
<p class="hint">Dernière lecture réussie : {esc(read_stamp)}<br>Statut scheduler enregistré : {esc(beat.get("phase","UNKNOWN"))} / {esc(beat.get("reason") or beat.get("last_result") or "UNKNOWN")}<br>Dernier observed_at : {esc(stamp)}<br>Ancienneté à la lecture : {esc(age)}<br>Présence réelle du processus : UNKNOWN (présence du processus non affirmée).</p>
<p>Rafraîchir la page pour relire l'état actuel. <a href="/api/status">État JSON</a></p>"""+("".join(rows) or "<p>Aucune tâche admise.</p>")+"</main></body></html>"


def _consultation_page(selection, review, item, document):
    """Use the local pilot's HTML/CSS, without its refresh, JSON link or server."""
    def esc(value):
        # Keep directional controls and other invisible control characters from
        # changing the reading order. Never interpret a document as markup.
        import unicodedata
        literal = "".join(f"[U+{ord(ch):04X}]" if unicodedata.category(ch) in
                          {"Cc", "Cf", "Zl", "Zp"} else ch for ch in str(value))
        return html.escape(literal, quote=True)

    parts = ['''<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Lecture documentaire DEV</title><style>''', _PILOT_CSS, '''
body{font-size:16px;line-height:1.5;padding:16px;overflow-wrap:anywhere;background-color:#f2f5f8;color:#14243c}
header,section,article,footer,main,summary,details{display:block}
header,.status,summary{color:#0a5b63}p,small,dt,footer{color:#41526b}
section{background-color:#fff;border-color:#ccd8df}
article{background-color:#f0f7f7;border:1px solid #c9dedf}
h1,h2,h3{color:#112540}blockquote{color:#163d4b}
.hint{border-color:#a75618}
main{max-width:640px}h1{font-size:24px}h2,h3{margin:0 0 6px}
h3{font-size:17px}p{margin:8px 0}.status{font-size:14px}small{font-size:14px}
blockquote{margin:12px 0 4px;white-space:pre-wrap}
summary{padding:12px 0;min-height:24px;cursor:pointer;list-style-position:inside}
summary:focus-visible{outline:2px solid #126f79;outline-offset:3px}
code{font:14px monospace;word-break:break-all}dt{margin-top:12px}dd{margin:0}
code span{display:inline-block}@supports (display:list-item){summary{display:list-item}}
</style></head><body><main>
<header><small>JARVIS / ESSAI SYNTHÉTIQUE HORS LIGNE</small>
<h1>Lecture documentaire</h1>''',
             f'<p>Projet <bdi>{esc(selection["project"])}</bdi> · Objectif v{esc(review["objective_version"])}</p>',
             '<p class="hint">Lecture seule. Mission non clôturée dans cet essai. '
             'État actuel, STOP et résultat métier : inconnus.</p></header>',
             '<section aria-label="Source sélectionnée">',
             f'<h2><bdi>{esc(selection["path"])}</bdi></h2>']
    if document is None:
        parts.append('<p>Aucune recherche demandée pour cette source. Aucun résultat à compter.</p>')
    else:
        parts.append('<p>Lignes correspondantes par expression exacte, en respectant les majuscules.</p>')
        for search in document["searches"]:
            n = search["matching_lines"]
            label = "ligne correspondante" if n in (0, 1) else "lignes correspondantes"
            parts.append(f'<article><h3><bdi>{esc(search["query"])}</bdi></h3>'
                         f'<div class="status">{n} {label}</div>')
            if n == 0:
                parts.append('<p>Ce zéro concerne uniquement cette expression dans cette source.</p>')
            for hit in search["matches"]:
                note = ' · extrait tronqué' if hit["excerpt_truncated"] else ''
                parts.append(f'<blockquote><bdi>{esc(hit["excerpt"])}</bdi></blockquote>'
                             f'<small>Ligne {hit["line"]}, colonne {hit["column"]}{note}</small>')
            if search["omitted"]:
                parts.append(f'<p>Autres lignes non montrées : {search["omitted"]}.</p>')
            parts.append('</article>')
    note = {
        "BOUND_TEXT_ONLY": "Une citation est reliée au texte de cette source. Ce contrôle ne valide pas la conclusion.",
        "NO_LITERAL_MATCH": "Aucune ligne trouvée pour les expressions demandées. Aucune citation.",
        "NOT_REQUESTED": "Aucune citation demandée pour cette source.",
    }[item["review_status"]]
    parts.append(f'</section><section aria-label="Relecture"><h2>Relecture M06</h2><p>{note}</p>'
                 '<details><summary>Voir les références</summary><dl>')
    refs = [
        ("Tâche", selection["task_id"]), ("Version de la source", selection["commit"]),
        ("Blob", item["blob"]), ("Source SHA-256", item["source_sha256"]),
        ("Demande SHA-256", review["request_digest"]),
        ("Liaison de la tentative", review["profiled_fence_sha256"]),
        ("Avis M06 SHA-256", review["review_sha256"]),
    ]
    if document is not None:
        refs.append(("Flux reçu SHA-256", item["raw_wire_sha256"]))
    if item["citation_sha256"] is not None:
        refs.append(("Citation SHA-256", item["citation_sha256"]))
    for label, value in refs:
        chunks = "".join(f"<span>{esc(value[i:i+16])}</span>" for i in range(0, len(value), 16))
        parts.append(f'<dt>{label}</dt><dd><code>{chunks}</code></dd>')
    parts.append('</dl></details></section><footer><small>Capture synthétique figée. '
                 'Aucun accès au projet réel, aucune commande.</small></footer></main></body></html>')
    return "".join(parts)


def render_consultation(selected, *, selection, handoff, review, expected_profiled_fence,
                        expected_review_sha256, bound):
    """Render one selected M04 fixture before finish, not a replayable route.

    The controller must supply current selection and anchors independently of
    the response. Clear the old page first and discard on any refusal. A page
    may be kept only as an offline synthetic capture, never as current state.
    No extra read of a document, no second adapter_inputs() or claim.
    """
    from .core import canonical, digest
    from .model import strict_json

    def need(ok):
        if not ok:
            raise Refusal("CONSULTATION_UNAVAILABLE")

    try:
        # Import only on the composed DEV path. No inference from archived
        # proof or fallback to unauthenticated output when a module is absent.
        from .document_bundle_fixture import Bound
        from .m06_review import check_review
        from .memory import HEX40, HEX64
        need(type(bound) is Bound)
        bound.assert_current()
        description = bound.describe()
        for pin in (expected_profiled_fence, expected_review_sha256):
            need(type(pin) is str and HEX64.fullmatch(pin))
        need(type(selection) is dict and selection.keys() == {
            "project", "task_id", "commit", "path", "profiled_fence_sha256"})
        need(type(selected) is dict and selected.keys() == {
            "path", "projection", "status", "profiled_fence_sha256", "authority_granted", "task_finish"})
        need(selected["authority_granted"] is False and selected["task_finish"] == "NOT_EXECUTED")
        need(check_review(review, handoff=handoff, expected_sha256=expected_review_sha256) is True)
        need(review["schema"] == "D04-M06-SERVICE-REVIEW/1" and review["status"] == "DEV_TEXT_REVIEWED"
             and review["review_sha256"] == expected_review_sha256
             and review["authority_granted"] is False and review["claim"] == "UNKNOWN"
             and review["task_finish"] == "NOT_EXECUTED")
        need(handoff["request_digest"] == review["request_digest"]
             and selection["project"] == handoff["project"] == review["project"]
             and selection["task_id"] == handoff["task_id"] == review["task_id"]
             and selection["commit"] == handoff["commit"] == review["subject_commit"])
        need(selection["profiled_fence_sha256"] == selected["profiled_fence_sha256"]
             == description["profiled_fence_sha256"] == handoff["profiled_fence_sha256"]
             == review["profiled_fence_sha256"] == expected_profiled_fence)
        need(all(description[k] == handoff[k] == review[k] for k in
                 ("objective_version", "envelope_sha256", "fence_sha256")))
        path = selection["path"]
        need(type(path) is str and path == selected["path"])
        source, = (s for s in description["sources"] if s.path == path)
        item, = (p for p in review["paths"] if p["path"] == path)
        need(source.blob_oid == item["blob"] and source.sha256 == item["source_sha256"])
        need(HEX40.fullmatch(item["blob"]) and HEX64.fullmatch(item["source_sha256"]))
        raw = selected["projection"]
        if not source.queries:
            need(selected["status"] == item["review_status"] == "NOT_REQUESTED"
                 and raw is None and item["citation_sha256"] is None
                 and item["raw_wire_sha256"] is None and item["wire_sha256"] is None)
            document = None
        else:
            need(selected["status"] == "ONE_LOCAL_FIXTURE_PROJECTION"
                 and type(raw) is str and len(raw) <= 104857)
            wire = raw.encode("utf-8")
            need(len(wire) <= 104857 and digest(wire) == item["raw_wire_sha256"])
            document = strict_json(raw)
            need(digest(canonical(document).encode("utf-8")) == item["wire_sha256"])
            need(document["path"] == path and document["commit"] == selection["commit"]
                 and document["source_blob"] == source.blob_oid
                 and document["source_sha256"] == source.sha256
                 and [s["query"] for s in document["searches"]] == list(source.queries))
            # The M04 selector already checks projection geometry and provenance.
            # Here allow only its display shape; never insert arbitrary fields.
            need(document.keys() == {"commit", "path", "source_blob", "source_sha256",
                                     "source_bytes", "segment_count", "controller_coverage",
                                     "model_coverage", "search_semantics", "searches"})
            for search in document["searches"]:
                need(search.keys() == {"query", "matching_lines", "shown", "omitted", "selection", "matches"})
                need(all(type(search[k]) is int and search[k] >= 0
                         for k in ("matching_lines", "shown", "omitted")))
                need(search["shown"] == len(search["matches"]) == min(3, search["matching_lines"])
                     and search["matching_lines"] == search["shown"] + search["omitted"])
                for hit in search["matches"]:
                    need(hit.keys() == {"line", "column", "excerpt_start_column", "excerpt",
                                        "excerpt_truncated", "start_byte", "end_byte", "pages"})
                    need(type(hit["line"]) is int and hit["line"] > 0
                         and type(hit["column"]) is int and hit["column"] > 0
                         and type(hit["excerpt"]) is str and 0 < len(hit["excerpt"]) <= 240
                         and type(hit["excerpt_truncated"]) is bool)
            matched = any(s["matching_lines"] for s in document["searches"])
            need(item["review_status"] == ("BOUND_TEXT_ONLY" if matched else "NO_LITERAL_MATCH")
                 and (HEX64.fullmatch(item["citation_sha256"]) if matched else item["citation_sha256"] is None))
        page = _consultation_page(selection, review, item, document)
        bound.assert_current()
        return page
    except Exception:
        # Never pass an upstream diagnostic, private path or prior page to the viewer.
        raise Refusal("CONSULTATION_UNAVAILABLE") from None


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
    from .pilot import Workspace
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
