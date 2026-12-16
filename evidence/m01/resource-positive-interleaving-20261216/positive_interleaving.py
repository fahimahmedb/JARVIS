"""M01, positive offline report contract: all order-preserving interleavings."""
import hashlib
import itertools
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

SOURCE = Path(__file__).with_name('report.py')
PIN = 'c11ad46e069f4a86eb1503bdb037d0ad9f0396b2'
raw = SOURCE.read_bytes()
assert hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest() == PIN
print(f'SOURCE_BLOB={PIN} SHA256={hashlib.sha256(raw).hexdigest()}',flush=True)
print(f'REPRODUCER_SHA256={hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}',flush=True)
spec=importlib.util.spec_from_file_location('m01_exact_candidate',SOURCE)
report=importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)
UNIT = 'jarvis-m02-model-fixture.service'
A, B = 'a'*32, 'b'*32
M = 2**20
# (monotonic ns, cumulative CPU us, peak, event count, two devices read/write, swap)
DATA = {
    A: [(1, 1000000, 40, 0, (10, 20, 30, 40), 0),
        (2000000001, 1500000, 60, 1, (12, 24, 35, 44), 3),
        (5000000001, 4000000, 70, 2, (16, 29, 39, 50), 0)],
    B: [(3, 9000000, 25, 0, (80, 90, 100, 110), 7),
        (1000000003, 9500000, 35, 0, (81, 91, 101, 111), 2),
        (3000000003, 10000000, 50, 0, (84, 99, 104, 124), 4)],
}
# Fixed independent arithmetic, in units of M for I/O, not extracted from report.
EXPECTED = {
    A: {'total': (5000000000, 3000000, 15*M, 19*M),
        'latest': (3000000000, 2500000, 8*M, 11*M),
        'peak':70*M,'swap':3*M,'max':2,'status':'LIMIT_REACHED_OR_RECLAIM_OBSERVED'},
    B: {'total': (3000000000, 1000000, 8*M, 23*M),
        'latest': (2000000000, 500000, 6*M, 21*M),
        'peak':50*M,'swap':7*M,'max':0,'status':'NO_LIMIT_EVENT_OBSERVED'},
}

def row(inv, j):
    t, cpu, peak, events, (r0,w0,r1,w1), swap = DATA[inv][j]
    lines = [f'8:0 rbytes={r0*M} wbytes={w0*M}', f'8:1 rbytes={r1*M} wbytes={w1*M}']
    if j == 1:
        lines.reverse()
    v = {'memory.peak':str(peak*M),'memory.max':str(100*M),'memory.current':str(20*M),
         'memory.events':f'max {events}\noom 0\noom_kill 0',
         'memory.swap.current':str(swap*M),'memory.swap.max':str(10*M),
         'cpu.stat':f'usage_usec {cpu}', 'io.stat':'\n'.join(lines)}
    inode = 42 if inv == A else 43
    group = '/system.slice/'+UNIT
    # Legacy and current rows of each invocation deliberately mixed.
    if j == 1:
        return {'unit':UNIT,'properties':{'InvocationID':inv,'ControlGroup':group},
                'identity':[32,inode],'monotonic_ns':t,'cgroup':v}
    return {'schema':'m01-cgroup-snapshot-v1','unit':UNIT,'invocation_id':inv,
            'device':32,'inode':inode,'membership':group,'end_monotonic_ns':t,'values':v}

def archive(positions):
    counts={A:0,B:0}; rows=[]
    for i in range(6):
        inv=A if i in positions else B
        rows.append(row(inv,counts[inv])); counts[inv]+=1
    return ('\n'.join(json.dumps(r,sort_keys=True) for r in rows)+'\n').encode()

def check_report(result):
    assert result['qualified'] is False
    assert result['scope']=='archived_partial_observations_only'
    assert len(result['runs'])==2
    assert {r['invocation_id'] for r in result['runs']}=={A,B}
    for r in result['runs']:
        e=EXPECTED[r['invocation_id']]
        assert r['unit']==UNIT and r['samples']==3
        assert r['identity']==[32,42 if r['invocation_id']==A else 43]
        assert r['observed_peak_bytes']==e['peak']
        assert r['remaining_bytes']==100*M-e['peak']
        assert r['events']=={'max':e['max'],'oom':0,'oom_kill':0}
        assert r['status']==e['status']
        assert r['swap_observations']['max_sampled_current_bytes']==e['swap']
        assert r['swap_observations']['current_samples']==3
        for key,tag in [('observed_interval','total'),('latest_interval','latest')]:
            d=r[key]; fields=('elapsed_ns','usage_usec','read_bytes','write_bytes')
            assert tuple(d[k] for k in fields)==e[tag], (r['invocation_id'],key,d,e[tag])
            assert d['io_full_usec'] is None

def check_md(md):
    activity=md.split('## Activité mesurée',1)[1]
    table=[l.strip('|').split('|') for l in activity.splitlines() if l.startswith('|')]
    assert len(table)==4 and all(len(c)==9 for c in table)
    assert table[0][6].strip()=='Écriture disque (Mio)'
    assert {cells[1].strip() for cells in table[2:]}=={A,B}
    for cells in table[2:]:
        inv=cells[1].strip(); e=EXPECTED[inv]
        assert cells[5].strip()==f'{e["total"][2]/M:.3f}'
        assert cells[6].strip()==f'{e["total"][3]/M:.3f}'
    assert 'qualified = false' in md

def project(result):
    # Match the real JSON serialization, including tuple-to-list conversion.
    return json.loads(json.dumps(result,sort_keys=True))

passed=0
for positions in itertools.combinations(range(6),3):
    data=archive(positions)
    extended=project(report.summarize(data,include_write=True))
    check_report(extended)
    check_md(report.markdown(extended,include_write=True))
    default=project(report.summarize(data))
    for r in extended['runs']:
        for k in ('observed_interval','latest_interval'):
            r[k].pop('write_bytes')
    assert default==extended
    passed+=1
    print(f'PASS positions={positions} in-process extended/default JSON and Markdown',flush=True)
assert passed==20
with tempfile.TemporaryDirectory(prefix='m01-positive-fixture-') as tmp:
    path=Path(tmp)/'synthetic.jsonl'; path.write_bytes(archive((0,2,4)))
    def call(*args):
        p=subprocess.run([sys.executable,'-I','-B',str(SOURCE),str(path),*args],capture_output=True,timeout=5)
        assert p.returncode==0 and not p.stderr,(p.returncode,p.stderr)
        return p.stdout
    extended=json.loads(call('--json','--include-write')); check_report(extended)
    check_md(call('--include-write').decode())
    default=json.loads(call('--json'))
    for r in extended['runs']:
        for k in ('observed_interval','latest_interval'):
            r[k].pop('write_bytes')
    assert default==extended
print(f'RESULT=PASS_SCOPE_M01_POSITIVE_INTERLEAVING {passed}/20 orders; 3 CLI exits 0; no host metrics',flush=True)
