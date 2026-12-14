import hashlib, os, platform, random, time
from dataclasses import dataclass
from collections import Counter

OLD='''def valid_document_query(query):
    return (isinstance(query,str) and 1 <= len(query) <= 128
            and not any(ord(c)<32 or ord(c)==127 for c in query)
            and not any(0xd800<=ord(c)<=0xdfff for c in query))


def document_matches(doc: PinnedDocument, query: str, limit: int = 3) -> dict:
    """Literal search of a verified document; one match per line, bounded excerpts."""
    if (type(doc) is not PinnedDocument or not valid_document_query(query)
            or type(limit) is not int or not 1<=limit<=20):
        raise Refusal("DOCUMENT_SEARCH_INVALID")
    hits, count, offset = [], 0, 0
    for number,line in enumerate("".join(s.text for s in doc.segments).split("\\n"),1):
        col=line.find(query)
        if col>=0:
            count+=1
            start=max(0,col-60)
            end=min(len(line),start+240)
            begin_byte=offset+len(line[:start].encode("utf-8"))
            end_byte=begin_byte+len(line[start:end].encode("utf-8"))
            pages=[i for i,seg in enumerate(doc.segments)
                   if seg.start<end_byte and seg.end>begin_byte]
            hits.append({"line":number,"column":col+1,
                         "excerpt_start_column":start+1,
                         "excerpt":line[start:end],
                         "excerpt_truncated":start>0 or end<len(line),
                         "start_byte":begin_byte,"end_byte":end_byte,
                         "pages":pages})
            if len(hits)>limit:
                hits.pop(0)
        offset+=len(line.encode("utf-8"))+1
    return {"query":query,"matching_lines":count,"shown":len(hits),
            "omitted":count-len(hits),
            "selection":"LAST_MATCHING_LINES_IN_FILE_ORDER",
            "matches":hits}
'''
assert len(OLD.encode())==1741
assert hashlib.sha256(OLD.encode()).hexdigest()=='475aaed9184a00e63e5606bb269cc4f6aa5681f181d0e4351d5fddc7948f4b87'
# Move only materialization of retained hits, leaving count/offset/selection intact.
a=OLD.index('            start=max(0,col-60)')
b=OLD.index('    return {"query":query',a)
block=OLD[a:OLD.index('            if len(hits)>limit:',a)]
block='\n'.join(line[4:] for line in block.splitlines())+'\n'
NEW=OLD[:a]+'''            hits.append((number,line,col,offset))
            if len(hits)>limit:
                hits.pop(0)
        offset+=len(line.encode("utf-8"))+1
    selected=hits
    hits=[]
    for number,line,col,offset in selected:
'''+block+OLD[b:]
class Refusal(RuntimeError): pass
@dataclass(frozen=True)
class TextSegment:
    start:int
    end:int
    text:str
@dataclass(frozen=True)
class PinnedDocument:
    segments:tuple

def fixture(text):
    raw=text.encode(); seg=[]; start=0
    while start<len(raw):
        end=min(start+16384,len(raw))
        while end<len(raw) and raw[end]&0xc0==0x80: end-=1
        seg.append(TextSegment(start,end,raw[start:end].decode()))
        start=end
    return PinnedDocument(tuple(seg))

def load(source, calls):
    def counted(xs,*args):
        if type(xs) is tuple and (not xs or type(xs[0]) is TextSegment):
            calls['segment_scans']+=1
            calls['segment_visits']+=len(xs)
        return enumerate(xs,*args)
    env={'PinnedDocument':PinnedDocument,'Refusal':Refusal,'enumerate':counted}
    exec(compile(source,'<pinned-excerpt>','exec'),env)
    return env['document_matches']

def run():
    old_count,new_count=Counter(),Counter()
    old,new=load(OLD,old_count),load(NEW,new_count)
    print('PID',os.getpid(),'PYTHON',platform.python_version(),flush=True)
    print('OLD',len(OLD),hashlib.sha256(OLD.encode()).hexdigest(),'NEW',len(NEW),hashlib.sha256(NEW.encode()).hexdigest(),flush=True)
    rng=random.Random(4004)
    samples=['','\n','a\na\na\n','😀'*4095+'界a😀'+'b'*250+'\nlast a','a'*16383+'😀a\r\n'+('a'*300)+'\n','a\r\na\u2028a\n','x'*150+'a'+'x'*180+'\nend a']
    alphabet=['a','b','界','😀','\n','\r','é','\u2028','\x00']
    samples += [''.join(rng.choices(alphabet,k=rng.randrange(0,2000))) for _ in range(100)]
    checks=0
    for text in samples:
        doc=fixture(text)
        for query in ('a','界','😀','ab','é','missing','a'*128,'\u2028'):
            for limit in (1,3,20):
                assert old(doc,query,limit)==new(doc,query,limit),(query,limit)
                checks+=1
    for q,l in [('',3),('a\n',3),('\ud800',3),('a'*129,3),('a',True),('a',0),('a',21)]:
        for fn in (old,new):
            try: fn(fixture('a'),q,l)
            except Refusal as e: assert str(e)=='DOCUMENT_SEARCH_INVALID'
            else: raise AssertionError('invalid accepted')
    print('DIFFERENTIAL',checks,'INVALID_REFUSALS',14,flush=True)
    # Full 1 MiB allowed by the actual document contract, one hit per two bytes.
    doc=fixture('a\n'*(1048576//2)); old_count.clear(); new_count.clear()
    t=time.monotonic(); x=old(doc,'a',3); elapsed_old=time.monotonic()-t
    t=time.monotonic(); y=new(doc,'a',3); elapsed_new=time.monotonic()-t
    assert x==y
    assert y['matching_lines']==524288 and y['omitted']==524285
    assert [h['line'] for h in y['matches']]==[524286,524287,524288]
    assert [h['start_byte'] for h in y['matches']]==[1048570,1048572,1048574]
    assert old_count['segment_scans']==524288 and new_count['segment_scans']==3
    assert old_count['segment_visits']==33554432 and new_count['segment_visits']==192
    print('DENSE', 'bytes=1048576', 'pages=64',dict(old_count),dict(new_count),flush=True)
    print('LOCAL_MONOTONIC_SECONDS',format(elapsed_old,'.6f'),format(elapsed_new,'.6f'),flush=True)
    print('PASS_SCOPE_M04_FIND_RETAINED_MATERIALIZATION_EXCERPT_DEV_ONLY',flush=True)
if __name__=='__main__': run()
