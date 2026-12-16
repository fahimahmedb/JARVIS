"""M01: full archived input parity; no host metrics are collected."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
PINS={'baseline.py':'1bb616f6c6a6cd55fd7ea6dad94b5f5a0d3869e2',
      'report.py':'c11ad46e069f4a86eb1503bdb037d0ad9f0396b2',
      'archive.jsonl':'ce22ad50dd12de6dc63dbd58715d82857f94c5cd'}
for name,pin in PINS.items():
    raw=(ROOT/name).read_bytes()
    assert hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()==pin
    print(f'PIN {name} {pin} {len(raw)} SHA256={hashlib.sha256(raw).hexdigest()}',flush=True)
print(f'REPRODUCER_SHA256={hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}',flush=True)
# Independently computed from adjacent pairs in the exact remote raw archive
# with a JavaScript BigInt arithmetic oracle, not the Python report code.
# Tuple: samples, total read, total write, latest read, latest write (bytes).
EXPECTED={
 '7dd396c9b3804b31815055d6d6dd1bfc':(2,134197248,33636352,134197248,33636352),
 '55ece8ee2328428a8ca91cc25eafff04':(2,142462976,90112,142462976,90112),
 '1537f3fd1f02499683280f0f9fc14e90':(10,164098048,33660928,0,0),
 '415cd5cb0a6042f6bddf07231c3c0298':(2,259084288,14454784,259084288,14454784),
 '2c2406791cf54e088954ff7a3b0ba87a':(3,163840,5758976,0,0),
}

def call(source,*flags):
    p=subprocess.run([sys.executable,'-I','-B',str(ROOT/source),str(ROOT/'archive.jsonl'),*flags],capture_output=True,timeout=10)
    assert p.returncode==0 and not p.stderr,(source,flags,p.returncode,p.stderr)
    print(f'CLI {source} {flags} EXIT={p.returncode} BYTES={len(p.stdout)} SHA256={hashlib.sha256(p.stdout).hexdigest()}',flush=True)
    return p.stdout

base_json=call('baseline.py','--json')
base_md=call('baseline.py')
new_json=call('report.py','--json')
new_md=call('report.py')
assert base_json==new_json and base_md==new_md
print('PASS default JSON and Markdown byte-identical on full raw archive',flush=True)
ext_json=call('report.py','--json','--include-write')
ext_md=call('report.py','--include-write').decode()
r=json.loads(ext_json)
assert r['qualified'] is False and r['scope']=='archived_partial_observations_only'
assert len(r['runs'])==5 and {x['invocation_id'] for x in r['runs']}==set(EXPECTED)
assert sum(x['samples'] for x in r['runs'])==19
for x in r['runs']:
    i=x['invocation_id']; full=x['observed_interval']; latest=x['latest_interval']
    got=(x['samples'],full['read_bytes'],full['write_bytes'],latest['read_bytes'],latest['write_bytes'])
    assert got==EXPECTED[i],(i,got,EXPECTED[i])
    print(f'PASS {i} samples={got[0]} full_r={got[1]} full_w={got[2]} latest_r={got[3]} latest_w={got[4]}',flush=True)
    for k in ('observed_interval','latest_interval'):
        x[k].pop('write_bytes')
assert r==json.loads(new_json)
activity=ext_md.split('## Activité mesurée',1)[1]
table=[l.strip('|').split('|') for l in activity.splitlines() if l.startswith('|')]
assert len(table)==7 and all(len(c)==9 for c in table)
assert table[0][6].strip()=='Écriture disque (Mio)'
assert {c[1].strip() for c in table[2:]}==set(EXPECTED)
for cells in table[2:]:
    e=EXPECTED[cells[1].strip()]
    assert cells[5].strip()==f'{e[1]/2**20:.3f}' and cells[6].strip()==f'{e[2]/2**20:.3f}'
assert 'qualified = false' in ext_md
print('RESULT=PASS_SCOPE_M01_FULL_ARCHIVE_DEFAULT_PARITY_AND_WRITE_IO 19 samples / 5 windows / 6 CLI exit0',flush=True)
