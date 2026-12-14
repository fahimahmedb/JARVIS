"""Independent byte oracle on exact M04 search and segment constructor excerpts."""
from pathlib import Path
import hashlib,sys,types,re,random,os,bisect,json
ROOT=Path(__file__).parent
PINS={'prefix.txt':'2072bd30218383054166cc69767fee5b70a1154c98cd317bab440d526f293982','candidate.txt':'893762d81d19525af2d4d5b176a6176cb07dcfb70478a3fe08d470b345fd1734','baseline.txt':'afc1c27ab263cee21ff9981acdb123f5b5adff1202f1742a7022c6d92fb20809'}
for f,h in PINS.items():assert hashlib.sha256((ROOT/f).read_bytes()).hexdigest()==h,f
# Only these imports are fixture dependencies; exact source prefix compiled.
class Refusal(RuntimeError):pass
pkg=types.ModuleType('jarvis');pkg.__path__=[];sys.modules['jarvis']=pkg
core=types.ModuleType('jarvis.core');core.SAFE_NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z');core.OPS={'sha256','line_count'};core.CAPS={'local','mac'};core.MAX_BYTES=1024**2;core.Refusal=Refusal;core.digest=lambda data:hashlib.sha256(data).hexdigest();sys.modules['jarvis.core']=core
model=types.ModuleType('jarvis.model');model.strict_json=json.loads;sys.modules['jarvis.model']=model
m=types.ModuleType('jarvis.memory');sys.modules[m.__name__]=m
exec(compile((ROOT/'prefix.txt').read_bytes(),'pinned_prefix','exec'),m.__dict__)
exec(compile((ROOT/'baseline.txt').read_bytes(),'baseline','exec'),m.__dict__);old=m.document_matches
exec(compile((ROOT/'candidate.txt').read_bytes(),'candidate','exec'),m.__dict__);new=m.document_matches

def oid(raw):return hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()

def make(raw):
    g=m.DocumentGrant('fixture','a'*40,(('fixture.md',oid(raw)),))
    d=m.pinned_document_from_bytes(g,'fixture.md',oid(raw),raw)
    assert b''.join(seg.text.encode('utf-8') for seg in d.segments)==raw
    assert all(seg.end-seg.start==len(seg.text.encode('utf-8')) for seg in d.segments)
    assert [s.start for s in d.segments]==[0]+[s.end for s in d.segments[:-1]] if d.segments else not raw
    return d

def oracle(raw,query,limit,doc):
    # Independent byte scan (not segment-joined str.find), literal query only.
    pattern=re.compile(re.escape(query.encode('utf-8')))
    matches=[]; start=0
    for number, line in enumerate(raw.split(b'\n'),1):
        match=pattern.search(line)
        if match is not None:matches.append((number,start,line,match.start()))
        start+=len(line)+1
    selected=[]; ends=[s.end for s in doc.segments]; starts=[s.start for s in doc.segments]
    for number,start,line,colbyte in matches[-limit:]:
        text=line.decode('utf-8'); col=len(line[:colbyte].decode('utf-8')); chars=list(text)
        lo=max(0,col-60); hi=min(len(chars),lo+240)
        # Compute character-boundary table independently of production substring lengths.
        offsets=[0]
        for c in chars:offsets.append(offsets[-1]+len(c.encode('utf-8')))
        a=start+offsets[lo]; b=start+offsets[hi]
        selected.append(dict(line=number,column=col+1,excerpt_start_column=lo+1,
                             excerpt=raw[a:b].decode('utf-8'),excerpt_truncated=lo>0 or hi<len(chars),
                             start_byte=a,end_byte=b,pages=list(range(bisect.bisect_right(ends,a),bisect.bisect_left(starts,b)))))
    return dict(query=query,matching_lines=len(matches),shown=len(selected),omitted=len(matches)-len(selected),selection='LAST_MATCHING_LINES_IN_FILE_ORDER',matches=selected)

rng=random.Random(7412026)
# Contrast long lines, >20 matches, exact segment boundaries with 2/3/4-byte chars,
# CRLF, LF, embedded controls, unnormalized Unicode, regex-like literals, max query.
qmax='Ω'*128
fixtures=[b'',b'\n\n',b'one\r\n\r\none\r\none',('é\n'+'e\u0301\n'+'😀ΩΩ\r\n')*10,
          'a'*16383+'€ Ω hit\n'+('🙂'*70+'hit'+'Ω'*180+'\n')*23,
          'a'*16381+'😀hit\n'+'é'*8192+'hit\n'+'x'*500+'hit',
          '\n'.join('Ω'*60+qmax+'Ω'*90 for _ in range(25)),
          'hit [x].*\nno\x00hit\n\u2028hit\n\tΩ\n',
          'z'*65535+'hit\n'+('hit\n'*50),
          ('αβγ🙂\n'*17000)+'hit'+qmax]
for _ in range(14):
    lines=[]
    for i in range(rng.randrange(1,35)):
        alphabet=['x','a','é','e\u0301','€','😀','Ω','[x].*','hit','\r','\x00']
        lines.append(''.join(rng.choices(alphabet,k=rng.choice([0,5,50,240,600]))))
    fixtures.append('\n'.join(lines)+rng.choice(['','\n']))
queries=['hit','Ω','é','e\u0301','[x].*','one','ΩΩ',qmax,'not-found','\u2028']
checks=0; crosses=0; retained_twenty=0
for fixture in fixtures:
    raw=fixture if type(fixture) is bytes else fixture.encode('utf-8')
    doc=make(raw)
    for query in queries:
        for limit in (1,3,20):
            ref=oracle(raw,query,limit,doc); a=old(doc,query,limit);b=new(doc,query,limit)
            assert a==ref and b==ref,(len(raw),query,limit)
            for row in b['matches']:
                assert raw[row['start_byte']:row['end_byte']].decode('utf-8')==row['excerpt']
                crosses+=len(row['pages'])>1
            retained_twenty+=b['shown']==20
            checks+=1
# Invalid query/limit controls only once, both implementations.
doc=make(b'fixture')
invalid=[('',3),('\x00',3),('\n',3),('\ud800',3),('x'*129,3),('x',True),('x',0),('x',21)]
for query,limit in invalid:
    for fn in (old,new):
        try:fn(doc,query,limit)
        except Refusal as e:assert str(e)=='DOCUMENT_SEARCH_INVALID'
        else:raise AssertionError('unexpected acceptance')
assert crosses>0 and retained_twenty>0
print('PID',os.getpid(),'PYTHON',sys.version.split()[0],'FIXTURES',len(fixtures),'QUERIES',len(queries),'LIMITS',3)
print('PASS independent byte oracle + baseline + candidate:',checks,'cases,',crosses,'cross-page excerpts,',retained_twenty,'full retained windows')
print('PASS invalid query/limit:',len(invalid),'contrasts on both variants')
