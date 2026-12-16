"""M05 offline capture of the reviewed pure-render candidate; no product startup."""
import copy
import hashlib
import html
import json
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
import sys
import time

PIN = '53209b674894a8af2058e37925399ec6a71efdd4'
ROOT = Path(__file__).parent
raw = (ROOT / 'candidate-slice.py').read_bytes()
assert hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest() == PIN
ns = dict(html=html, datetime=datetime, timezone=timezone, time=time)
exec(compile(raw, '<exact-reviewed-render-slice>', 'exec'), ns)

# Deliberately fictitious data, not a Store or successful task execution.
source = hashlib.sha256(b'fixture: identical document bytes\n').hexdigest()
def task(project, name, label, status, reason=None):
    payload = json.dumps([project, 'line_count', name, source], ensure_ascii=False,
                         sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    return dict(id=hashlib.sha256(payload).hexdigest(), project=project,
                op='line_count', source_sha=source, label=label, generation=1,
                status=status, reason=reason, lease_until=None)

a = task('DEMO — documents', 'a.txt', 'Vérifier le document', 'PENDING')
b = task('DEMO — documents', 'b.txt', 'Vérifier le document', 'PENDING')
c = task('DEMO — documents', 'c.txt', 'Résultat enregistré (fixture)', 'DONE_VERIFIED')
d = task('DEMO — reprise', 'd.txt', 'Issue non établie (fixture)', 'BLOCK', 'STOP_EFFECT_OUTCOME_UNKNOWN')
snapshot = dict(projects=[dict(id='DEMO — documents', stopped=False),
                          dict(id='DEMO — reprise', stopped=True)],
                tasks=[a,b,c,d], origins={}, receipts=[dict(fixture=True)], global_stop=True)
original = copy.deepcopy(snapshot)
body = ns['render'](snapshot, read_at=None)
assert snapshot == original
header = '</header>'
link = '<p>Rafraîchir la page pour relire l\'état actuel. <a href="/api/status">État JSON</a></p>'
banner = '<aside style="background:#3b2e18;border:1px solid #dcb36b;border-radius:12px;padding:14px;margin:12px 0"><b>APERÇU HORS LIGNE — DONNÉES FICTIVES</b><p>Rendu du candidat Python revu, à partir de données inventées. Aucun projet, reçu, STOP ou travail réel n’est représenté. Rien ne se met à jour ; aucune commande, connexion ou qualification iPhone n’est disponible.</p><p>À comparer : les deux cartes « Vérifier le document » ont le même libellé et la même empreinte source, mais des identifiants de tâche différents.</p></aside>'
notice = '<p>Capture statique : aucune lecture distante ni actualisation possible.</p>'
assert body.count(header) == 1 and body.count(link) == 1
page = body.replace(header, header+banner).replace(link, notice)
assert page.replace(header+banner, header).replace(notice, link) == body

class Inspection(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.attrs = []
        self.cards = []
        self.current = None
    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.extend(attrs)
        if tag == 'article':
            assert self.current is None
            self.current = []
    def handle_endtag(self, tag):
        if tag == 'article':
            self.cards.append(''.join(self.current))
            self.current = None
    def handle_data(self, data):
        if self.current is not None:
            self.current.append(data)

p = Inspection(); p.feed(page); p.close()
assert len(p.cards) == 4
assert a['id'] != b['id'] and all(t['source_sha'] == source for t in (a,b))
assert all(t['id'] in card for t,card in zip(snapshot['tasks'], p.cards))
assert p.cards[0].replace(a['id'], '') == p.cards[1].replace(b['id'], '')
assert not set(p.tags) & {'a','script','form','input','button','iframe','object','embed','link','img','video','audio'}
assert not any(k.startswith('on') or k in {'href','src','action','srcset','formaction','http-equiv'} for k,v in p.attrs)
assert 'Dernière lecture réussie : UNKNOWN' in page
assert 'Présence réelle du processus : UNKNOWN' in page
assert 'Compteurs de tâches enregistrées : ni achèvement d’objectif ni preuve de non-effet.' in page
assert 'APERÇU HORS LIGNE — DONNÉES FICTIVES' in page and 'aucune lecture distante' in page
assert 'Tâches vérifiées<div class="num">1</div>' in page and 'Reçus<div class="num">1</div>' in page and 'Blocages/PARK<div class="num">1</div>' in page
out = Path(sys.argv[1]); out.write_bytes(page.encode('utf-8'))
assert out.read_bytes() == page.encode('utf-8')
print('PYTHON',sys.version.split()[0])
print('PIN',PIN)
print('PASS exact reviewed slice; no product import or Store')
print('PASS reversible two offline-only changes; unchanged fixture input')
print('PASS four cards, distinct task IDs, first two otherwise identical')
print('PASS no active link/script/form or remote resource attribute in emitted HTML')
print('PASS offline banner, unknown live/read, counter scope; synthetic counters 1/1/1')
print('ARTIFACT_BYTES',len(out.read_bytes()))
print('ARTIFACT_SHA256',hashlib.sha256(out.read_bytes()).hexdigest())
print('ARTIFACT_GIT_BLOB',hashlib.sha1(f'blob {out.stat().st_size}\0'.encode()+out.read_bytes()).hexdigest())
print('SCOPE static synthetic render; no browser, HTTP, native runtime, real task, or iPhone test')
