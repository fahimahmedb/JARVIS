"""M04 ASTRA: only the two exact counterexamples, no real access."""
import hashlib,json,os,re,sys
from dataclasses import dataclass
from pathlib import Path
root=Path(__file__).parent
MAX_BYTES=1024*1024
SAFE_NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")
def digest(data:bytes)->str:
    return hashlib.sha256(data).hexdigest()
class Refusal(RuntimeError):
    pass
def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
assert sys.flags.isolated and sys.dont_write_bytecode and __debug__
print("PRIMARY_PID",os.getpid(),"PYTHON",sys.version.split()[0],"PROBE_SHA256",digest(Path(__file__).read_bytes()),flush=True)
for name,n,oid in (("memory_excerpt.py",8601,"9d491cc14050b506a24eaeb7967b3611a16dd9ad"),("projection_excerpt.py",6216,"bf5c386cf17fcf8662d32cd356a3e4882d8a43f8")):
    raw=(root/name).read_bytes()
    assert (len(raw),blob(raw))==(n,oid)
    print("PIN_EXACT_EXTRACT",name,n,oid,flush=True)
    exec(compile(raw,name,"exec"),globals())
cases=(("negation","NOT\u2028release is approved","release is approved",[5],25),("overlap","go no go no go","go no go",[1,7],14))
for case,text,query,columns,nbytes in cases:
    raw=text.encode('utf-8');oid=blob(raw)
    grant=DocumentGrant('fixture','a'*40,(("fixture.md",oid),))
    count=[0]
    def reader(g,p):
        assert g==grant and p=='fixture.md'
        count[0]+=1
        return pinned_document_from_bytes(g,p,oid,raw)
    args={'path':'fixture.md','commit':grant.commit,'find':query}
    row=json.loads(_checked_projection(grant,args,document_result(grant,args,reader,lambda:True)))
    hit,=row['search']['matches']
    # Independent overlapping occurrence oracle, does not call document_matches.
    starts=[i+1 for i in range(len(text)) if text.startswith(query,i)]
    assert starts==columns and len(raw)==nbytes
    assert row['source_blob']==oid and row['source_sha256']==digest(raw)
    assert row['controller_coverage']=='COMPLETE_VERIFIED' and row['model_coverage']=='EXCERPTS_ONLY'
    assert row['search_semantics']=='CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE'
    assert row['search']['matching_lines']==row['search']['shown']==1 and row['search']['omitted']==0
    assert hit['line']==1 and hit['column']==columns[0] and hit['excerpt_start_column']==1
    assert hit['excerpt']==text and not hit['excerpt_truncated'] and hit['pages']==[0]
    assert hit['start_byte']==0 and hit['end_byte']==nbytes and raw[hit['start_byte']:hit['end_byte']].decode('utf-8')==text
    assert 'claim_status' not in row and 'authority_granted' not in row
    pageargs={'path':'fixture.md','commit':grant.commit,'index':0}
    page=json.loads(_checked_projection(grant,pageargs,document_result(grant,pageargs,reader,lambda:True)))
    assert page['text'].encode('utf-8')==raw and page['start']==0 and page['end']==nbytes
    assert page['source_blob']==oid and page['segment_sha256']==digest(raw) and count[0]==2
    print('CASE',case,json.dumps({'blob':oid,'bytes':nbytes,'line':hit['line'],'first_column':hit['column'],'actual_columns':starts,'matching_lines':row['search']['matching_lines'],'omitted':row['search']['omitted'],'excerpt':hit['excerpt'],'semantics':row['search_semantics'],'page_exact':True,'fixture_reads':count[0]},ensure_ascii=True,sort_keys=True),flush=True)
print('PASS_SCOPE_M04_TWO_ASTRA_CASES_PROJECTION_EXTRACT_SYNTHETIC_READER_ONLY',flush=True)
