import copy
import html
import json
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone

class Refusal(RuntimeError):
    pass

class StoreSlice:
    def __init__(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
        CREATE TABLE control(id INTEGER PRIMARY KEY, stopped INTEGER);
        INSERT INTO control VALUES(1,0);
        CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER);
        INSERT INTO projects VALUES('A',0),('B',0);
        CREATE TABLE tasks(id TEXT PRIMARY KEY, project TEXT, status TEXT, owner TEXT,
          lease_until REAL, generation INTEGER, reason TEXT, label TEXT, op TEXT, source_sha TEXT);
        INSERT INTO tasks VALUES('A1','A','LEASED','worker-a',2000000000,1,NULL,'A1','line_count','synthetic');
        INSERT INTO tasks VALUES('B1','B','LEASED','worker-b',2000000000,1,NULL,'B1','line_count','synthetic');
        ''')
    @contextmanager
    def tx(self):
        with self.db:
            yield
    def event(self, *args, **kwargs):
        pass
    def stop(self, project=None, value=True):
        with self.tx():
            if project is None:
                self.db.execute("UPDATE control SET stopped=? WHERE id=1", (int(value),))
                where, args = "", ()
            else:
                if not self.db.execute("SELECT 1 FROM projects WHERE id=?", (project,)).fetchone():
                    raise Refusal("UNKNOWN_PROJECT")
                self.db.execute("UPDATE projects SET stopped=? WHERE id=?", (int(value), project))
                where, args = " AND project=?", (project,)
            if value:
                # A lease may already have produced an external effect without a durable receipt.
                # Quarantine it; RESUME must not automatically retry an ambiguous effect.
                self.db.execute("UPDATE tasks SET status='BLOCK', owner=NULL, lease_until=NULL, generation=generation+1, reason='STOP_EFFECT_OUTCOME_UNKNOWN' WHERE status='LEASED'" + where, args)
            self.event("STOP" if value else "RESUME", project=project)

    def snapshot(self):
        return {'global_stop': bool(self.db.execute('SELECT stopped FROM control').fetchone()[0]),
                'projects': [dict(r) for r in self.db.execute('SELECT * FROM projects ORDER BY id')],
                'tasks': [dict(r) for r in self.db.execute('SELECT * FROM tasks ORDER BY id')],
                'receipts': [], 'origins': {}, 'scheduler_last_observation': None}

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
<style>body{background:#10141e;color:#edf2f7;font:15px system-ui,sans-serif;margin:0;padding:24px}main{max-width:900px;margin:auto}h1{font-size:28px;margin:4px 0}h2{font-size:18px}p,small{color:#aebbd0}small{overflow-wrap:anywhere;display:block}section,.tile,article{background:#1b2232;border:1px solid #33425a;border-radius:12px;padding:14px;margin:12px 0}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px}.tile{margin:0}.num{font-size:26px;font-weight:650}.status{color:#83c9e6;font-size:12px;margin-bottom:8px}article{background:#141a26}.hint{border-left:3px solid #dcb36b;padding-left:12px}a{color:#9ed8ff}</style></head><body><main>
<header><small>JARVIS / PILOTE SYNTHÉTIQUE LOCAL</small><h1>Centre de supervision</h1><p>Lecture seule · aucune IA réelle ni accès aux projets privés</p></header>"""+f"""
<div class="grid"><div class="tile">Projets<div class="num">{len(snapshot["projects"])}</div></div><div class="tile">Tâches vérifiées<div class="num">{count("DONE_VERIFIED")}</div></div><div class="tile">Reçus<div class="num">{len(receipts)}</div></div><div class="tile">Blocages/PARK<div class="num">{count("BLOCK")+count("PARK")}</div></div></div>
<p class="hint">STOP global : {"ACTIF" if snapshot["global_stop"] else "INACTIF"}</p>
<p class="hint">Dernière lecture réussie : {esc(read_stamp)}<br>Statut scheduler enregistré : {esc(beat.get("phase","UNKNOWN"))} / {esc(beat.get("reason") or beat.get("last_result") or "UNKNOWN")}<br>Dernier observed_at : {esc(stamp)}<br>Ancienneté à la lecture : {esc(age)}<br>Présence réelle du processus : UNKNOWN (présence du processus non affirmée).</p>
<p>Rafraîchir la page pour relire l'état actuel. <a href="/api/status">État JSON</a></p>"""+("".join(rows) or "<p>Aucune tâche admise.</p>")+"</main></body></html>"

if __name__ == '__main__':
    import hashlib
    import inspect
    import platform
    print(platform.python_version(), 'SQLite', sqlite3.sqlite_version)
    for obj in (StoreSlice.stop, _utc_timestamp, _lease_text, render):
        print(obj.__name__, hashlib.sha256(inspect.getsource(obj).encode()).hexdigest())
    s = StoreSlice()
    try:
        at = 1700000000
        before = render(s.snapshot(), read_at=at)
        assert 'Blocages/PARK<div class="num">0</div>' in before
        assert before.count('Statut enregistré : LEASED') == 2
        print('PASS initial consumer count')
        s.stop('A')
        stop = s.snapshot()
        view = render(stop, read_at=at)
        assert 'Blocages/PARK<div class="num">1</div>' in view
        assert 'Statut enregistré : BLOCK' in view and 'Statut enregistré : LEASED' in view
        assert 'STOP projet' in view
        print('PASS project quarantine rendered, other project leased')
        s.stop('A', False)
        after = s.snapshot()
        view = render(after, read_at=at)
        assert 'STOP projet' not in view
        assert 'Blocages/PARK<div class="num">1</div>' in view
        assert 'Tâches vérifiées<div class="num">0</div>' in view
        assert after['tasks'][0]['reason'] == 'STOP_EFFECT_OUTCOME_UNKNOWN'
        assert 'STOP_EFFECT_OUTCOME_UNKNOWN' in json.dumps(after, ensure_ascii=False, sort_keys=True)
        print('PASS resume preserves visible block, reason present in JSON snapshot')
        other = copy.deepcopy(after)
        other['tasks'][0]['reason'] = 'UNRELATED_BLOCK'
        assert view == render(other, read_at=at)
        assert 'STOP_EFFECT_OUTCOME_UNKNOWN' not in view
        print('FINDING distinct BLOCK reasons yield identical HTML after resume')
        # In-memory candidate only: show the exact recorded reason, escaped using existing esc.
        original = inspect.getsource(render)
        marker = '<b>{esc(t["label"] or t["op"])}</b>'
        addition = '<p>Motif enregistré : {esc(t.get("reason") or "UNKNOWN")}</p>'
        assert original.count(marker) == 1
        ns = dict(globals())
        exec(compile(original.replace(marker, marker + addition), '<candidate-render>', 'exec'), ns)
        candidate = ns['render']
        assert 'STOP_EFFECT_OUTCOME_UNKNOWN' in candidate(after, read_at=at)
        assert 'UNRELATED_BLOCK' in candidate(other, read_at=at)
        assert 'Blocages/PARK<div class="num">1</div>' in candidate(after, read_at=at)
        other['tasks'][0]['reason'] = '<script>alert(1)</script>'
        escaped = candidate(other, read_at=at)
        assert '<script>' not in escaped and '&lt;script&gt;' in escaped
        print('PASS candidate distinguishes reasons, preserves count, escapes HTML')
    finally:
        s.db.close()
