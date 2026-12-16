"""M05 isolated presentation-only source-slice regression; no server or Store."""
import copy
import hashlib
import html
import json
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
import time

SOURCE = '6bf6902e16b14b6b94a9c4dcc0a47bae443e51c2'
CANDIDATE = '53209b674894a8af2058e37925399ec6a71efdd4'
OLD = '<small>Commit : {esc(origin.get("commit","non lié à Git"))}'
NEW = '<small>Identifiant tâche : {esc(t["id"])}<br>Commit : {esc(origin.get("commit","non lié à Git"))}'
ANCHOR = '<p class="hint">STOP global :'
NOTE = '<p>Compteurs de tâches enregistrées : ni achèvement d’objectif ni preuve de non-effet.</p>\n'

def git_blob(raw):
    return hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()

def require(name, value):
    if not value:
        raise AssertionError(name)
    print('PASS', name)

def load_render(text):
    namespace = {'datetime': datetime, 'timezone': timezone, 'html': html, 'time': time}
    exec(compile(text, '<pinned-display-slice>', 'exec'), namespace)
    return namespace['render']

def task(name, status='PENDING', reason=None):
    source_sha = hashlib.sha256(b'identical synthetic bytes\n').hexdigest()
    # Exact canonical/digest expression from Store.submit at main, without executing Store.
    identity = hashlib.sha256(json.dumps(['fixture-p', 'line_count', name, source_sha], sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    return {'id': identity, 'project': 'fixture-p', 'op': 'line_count', 'input': name,
            'source_sha': source_sha, 'label': 'Même intitulé', 'generation': 1,
            'status': status, 'reason': reason, 'lease_until': None}

def snap(tasks, receipts=(), stopped=False):
    return {'projects': [{'id': 'fixture-p', 'stopped': 0}], 'tasks': tasks,
            'receipts': list(receipts), 'origins': {}, 'global_stop': stopped}

def articles(body):
    return re.findall(r'<article>.*?</article>', body, flags=re.S)

def undo_render(body, tasks):
    for t in tasks:
        insertion = '<small>Identifiant tâche : ' + html.escape(str(t['id']), quote=True) + '<br>Commit : '
        body = body.replace(insertion, '<small>Commit : ')
    return body.replace(NOTE, '')

def main():
    raw = Path(sys.argv[1]).read_bytes()
    require('source_fragment_pin', git_blob(raw) == SOURCE)
    source = raw.decode('utf-8')
    require('two_unique_patch_anchors', source.count(OLD) == source.count(ANCHOR) == 1)
    patched = source.replace(OLD, NEW).replace(ANCHOR, NOTE + ANCHOR)
    require('candidate_fragment_pin_and_reversibility', git_blob(patched.encode()) == CANDIDATE and patched.replace(NEW, OLD).replace(NOTE, '') == source)
    base, candidate = load_render(source), load_render(patched)
    first, second = task('a.txt'), task('b.txt')
    collision = snap([first, second])
    before = copy.deepcopy(collision)
    red = base(collision)
    green = candidate(collision)
    require('distinct_task_identity_same_other_render_fields', first['id'] != second['id'] and len(articles(red)) == 2 and articles(red)[0] == articles(red)[1])
    # Both new presentation requirements are demonstrably unmet by the original.
    red_ids = all(f'Identifiant tâche : {t["id"]}' in red for t in collision['tasks'])
    red_note = NOTE in red
    require('baseline_red_two_requirements', not red_ids and not red_note)
    print('RED 0/2 new presentation requirements met')
    require('green_exact_ids_on_distinct_cards', len(articles(green)) == 2 and all(f'Identifiant tâche : {t["id"]}' in article for t, article in zip(collision['tasks'], articles(green))) and articles(green)[0] != articles(green)[1])
    require('green_explicit_counter_scope', green.count(NOTE) == 1)
    print('GREEN 2/2 new presentation requirements met')
    require('collision_markup_reversible_and_input_unchanged', undo_render(green, collision['tasks']) == red and collision == before)
    mixed = snap([task('a.txt', 'DONE_VERIFIED'), task('b.txt', 'BLOCK', 'STOP_EFFECT_OUTCOME_UNKNOWN')], [{'fixture': True}], True)
    mixed_before = copy.deepcopy(mixed)
    mixed_red, mixed_green = base(mixed), candidate(mixed)
    require('mixed_task_counts_and_receipt_not_reinterpreted', all(x in mixed_green for x in ('Tâches vérifiées<div class="num">1</div>', 'Reçus<div class="num">1</div>', 'Blocages/PARK<div class="num">1</div>', NOTE)))
    require('mixed_stop_reason_and_all_prior_markup_preserved', all(x in mixed_green for x in ('STOP global applicable · aucun arrêt propre au projet enregistré', 'STOP global : ACTIF · état enregistré, quiescence non attestée', "STOP_EFFECT_OUTCOME_UNKNOWN — issue de l&#x27;effet non établie")) and undo_render(mixed_green, mixed['tasks']) == mixed_red and mixed == mixed_before)
    # Deliberately noncanonical identifier is a rendering-only inert text fixture.
    odd = task('c.txt'); odd['id'] = '<fixture&"id>'
    odd_snapshot = snap([odd]); odd_before = copy.deepcopy(odd_snapshot)
    odd_red, odd_green = base(odd_snapshot), candidate(odd_snapshot)
    require('identifier_escaped_as_inert_text', 'Identifiant tâche : &lt;fixture&amp;&quot;id&gt;' in odd_green and odd['id'] not in odd_green and undo_render(odd_green, [odd]) == odd_red and odd_snapshot == odd_before)
    empty = snap([])
    require('empty_snapshot_no_invented_task', not articles(candidate(empty)) and 'Identifiant tâche :' not in candidate(empty) and undo_render(candidate(empty), []) == base(empty))
    print('RESULT 12/12 assertions PASS (includes expected baseline RED)')
    print('SCOPE pure render fragments, synthetic snapshots, no server, Store, browser, network or product execution')

if __name__ == '__main__':
    main()
