"""M05 recorded mismatch reason: source-slice exercise, no Store or runtime."""
import copy
import hashlib
import html
import json
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
import time
import types
import unittest

ROOT = Path(__file__).parent
SOURCE = '53209b674894a8af2058e37925399ec6a71efdd4'
RECORDS = '2391b13d9b52e5a68517fec00612fb0290e8fd7c'
OLD = '                        else "UNKNOWN (motif absent ou non reconnu)")'
NEW = '                        else "PROPOSAL_MISMATCH — proposition invalide ou non concordante avec l’observation"\n                        if t["status"]=="BLOCK" and t.get("reason")=="PROPOSAL_MISMATCH"\n' + OLD
UNKNOWN = 'Motif enregistré : UNKNOWN (motif absent ou non reconnu)'
KNOWN = 'Motif enregistré : PROPOSAL_MISMATCH — proposition invalide ou non concordante avec l’observation'

def blob(raw):
    return hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()

def check(name, value):
    assert value, name
    print('PASS', name, flush=True)

def load(text):
    env = dict(html=html, datetime=datetime, timezone=timezone, time=time)
    exec(compile(text, '<pinned-render-slice>', 'exec'), env)
    return env['render']

def snapshot(records):
    # Only id/project/status/generation/source_sha/reason and receipt count are
    # readback fields. Other required presentation fields are inert fixture scaffolding.
    return dict(projects=[dict(id=r['task']['project'], stopped=False) for r in records],
                tasks=[dict(r['task'], op='fixture (non attesté)', label='Fixture R07', lease_until=None) for r in records],
                origins={}, receipts=[dict(fixture=True) for r in records for _ in range(r['receipt_count'])],
                global_stop=False)

def cards(body):
    return re.findall(r'<article>.*?</article>', body, flags=re.S)

print('PYTHON', sys.version.split()[0], flush=True)
raw = (ROOT / 'source.py').read_bytes()
record_bytes = (ROOT / 'records.json').read_bytes()
check('source_and_readback_extract_pins', blob(raw) == SOURCE and blob(record_bytes) == RECORDS)
source = raw.decode('utf-8')
check('unique_minimal_edit', source.count(OLD) == 1)
patched = source.replace(OLD, NEW)
check('reversible_source_edit', patched.replace(NEW, OLD) == source)
print('CANDIDATE_SLICE', blob(patched.encode()), flush=True)
base, candidate = load(source), load(patched)
records = json.loads(record_bytes)
check('archived_rows_distinct_and_exact_scope', len(records) == 2 and records[0]['task']['id'] != records[1]['task']['id'] and records[0]['task']['source_sha'] == records[1]['task']['source_sha'] and [r['receipt_count'] for r in records] == [1,0] and [r['event_terminal'] for r in records] == ['DONE_VERIFIED','BLOCK'] and records[1]['task']['reason'] == 'PROPOSAL_MISMATCH')
snap = snapshot(records)
before = copy.deepcopy(snap)
red, green = base(snap), candidate(snap)
check('expected_RED_reason_missing', UNKNOWN in cards(red)[1] and KNOWN not in red)
print('RED 0/1 recorded mismatch reason exposed', flush=True)
check('GREEN_exact_reason_on_correct_archived_task', len(cards(green)) == 2 and KNOWN in cards(green)[1] and records[1]['task']['id'] in cards(green)[1] and KNOWN not in cards(green)[0] and records[0]['task']['id'] in cards(green)[0])
print('GREEN 1/1 recorded mismatch reason exposed', flush=True)
check('all_other_markup_and_input_identical', green.replace(KNOWN, UNKNOWN) == red and snap == before)
check('receipt_and_task_counts_not_reinterpreted', all(s in green for s in ('Tâches vérifiées<div class="num">1</div>', 'Reçus<div class="num">1</div>', 'Blocages/PARK<div class="num">1</div>', 'ni achèvement d’objectif ni preuve de non-effet.')))
check('read_and_liveness_unknown_no_new_authority', 'Dernière lecture réussie : UNKNOWN' in green and 'Présence réelle du processus : UNKNOWN' in green)
for status in ('PARK','PENDING','DONE_VERIFIED','LEASED'):
    changed = copy.deepcopy(snap); changed['tasks'][1]['status'] = status
    assert KNOWN not in candidate(changed) and candidate(changed) == base(changed)
check('recognized_reason_only_for_BLOCK', True)
for reason in (None, '', 'UNRELATED_BLOCK', 'PROPOSAL_MISMATCH_EXTRA', '<script>PRIVATE_SENTINEL</script>', {}, [], 1):
    changed = copy.deepcopy(snap); changed['tasks'][1]['reason'] = reason
    body = candidate(changed)
    assert UNKNOWN in body and KNOWN not in body and 'PRIVATE_SENTINEL' not in body and body == base(changed)
check('unknown_and_untrusted_values_not_disclosed', True)
changed = copy.deepcopy(snap); changed['tasks'][1].pop('reason')
check('missing_reason_still_unknown', UNKNOWN in candidate(changed) and candidate(changed) == base(changed))
changed = copy.deepcopy(snap); changed['tasks'][1]['reason'] = 'STOP_EFFECT_OUTCOME_UNKNOWN'
check('quarantine_and_STOP_markup_preserved', candidate(changed) == base(changed) and 'STOP_EFFECT_OUTCOME_UNKNOWN' in candidate(changed))
for global_stop in (False,True):
    for stopped in (False,True):
        changed = copy.deepcopy(snap); changed['global_stop'] = global_stop; changed['projects'][1]['stopped'] = stopped
        assert candidate(changed).replace(KNOWN, UNKNOWN) == base(changed)
check('all_registered_stop_combinations_unchanged', True)
check('empty_snapshot_unchanged', candidate(snapshot([])) == base(snapshot([])))
# Compare independently specified synthetic input bytes with the M04 producer's logged blob.
marker = b'COMMON_DOCUMENT_MARKER\n'; raw_doc = marker+b'x'*(17000-len(marker))
check('M04_common_fixture_bytes_match_observed_blob', blob(raw_doc) == '974afba07cb032ee0011dee48b6f7fe8fb3cc1c6')
print('RESULT 16/16 scoped checks PASS (includes expected RED); no producer replay', flush=True)

# Reuse unchanged maintained tests, pinned before execution.
pins = {'test_stop.py':'be4f9f59b5f44752aa8d796d6540545d7379c7e1', 'test_quarantine.py':'fe42ebff7d12846af89967231f5f042af580fd2c'}
for name, pin in pins.items():
    assert blob((ROOT / name).read_bytes()) == pin
    print('TEST_PIN', name, pin, flush=True)
pkg = types.ModuleType('jarvis'); pkg.__path__ = []
module = types.ModuleType('jarvis.dashboard'); module.render = candidate
sys.modules['jarvis'] = pkg; sys.modules['jarvis.dashboard'] = module
suite = unittest.TestSuite()
for name in pins:
    t = types.ModuleType(name[:-3])
    exec(compile((ROOT / name).read_bytes(), name, 'exec'), t.__dict__)
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(t))
result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
assert result.testsRun == 7 and result.wasSuccessful()
assert blob((ROOT / 'source.py').read_bytes()) == SOURCE and blob((ROOT / 'records.json').read_bytes()) == RECORDS
for name,pin in pins.items(): assert blob((ROOT / name).read_bytes()) == pin
print('RESULT 7/7 unchanged maintained methods PASS; pins unchanged', flush=True)
print('SCOPE pure render slices, archived synthetic task subset + scaffold; no Store, native, browser, network or actual grants', flush=True)
