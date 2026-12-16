"""Exact reader source-slice + synthetic Git objects; no external transport."""
from __future__ import annotations
import ast
import base64
import copy
import hashlib
import platform
import re
import threading
from collections import Counter, OrderedDict
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

HERE=Path(__file__).resolve().parent
# Reuse the pinned source from the first witness without executing its cases.
previous=ast.parse((HERE.parent/'witness.py').read_text(encoding='utf-8'))
source=next(ast.literal_eval(n.value) for n in previous.body
            if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SOURCE' for t in n.targets))
assert hashlib.sha256(source.encode()).hexdigest()=='0e2f768df3568bbf23a7bad379829529b1ed26b5f32992616d59ed1399ebc909'
MAX_BYTES=1024*1024
SAFE_NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")
HEX40=re.compile(r"[0-9a-f]{40}\Z")
def digest(data:bytes)->str:
    return hashlib.sha256(data).hexdigest()
class Refusal(RuntimeError):
    pass
exec(compile(source,'memory.py:18-89','exec'))
reader=(HERE/'reader_slice.py').read_bytes()
assert hashlib.sha256(reader).hexdigest()=='3b9f240ba30c8bef82184677ef6bd59dece08749fa447343eca5e8e52759cce7'
exec(compile(reader,'github_document.py:24-246','exec'))
S=DOCUMENT_SEGMENT_BYTES
# Reuse the same deterministic fixture generator without replaying prior tests.
node=next(n for n in previous.body if isinstance(n,ast.FunctionDef) and n.name=='adversarial_utf8')
exec(compile(ast.Module(body=[node],type_ignores=[]),'witness.py:adversarial_utf8','exec'))

OTHER=(('MANDAT.md',9306),('ROADMAP.md',9702),
       ('docs/oracle/reuse/CAPABILITES.md',13688),('docs/lot-06/03_SFD.md',1219),
       ('evidence/lot-06/DELIVERY.md',559),('evidence/lot-06/tests-focused.log',565))
PREFIX='repos/fixture/project/git/'

def git_oid(kind,data):
    return hashlib.sha1(f'{kind} {len(data)}\0'.encode()+data).hexdigest()

class BudgetRefused(Exception):
    pass

class SyntheticGit:
    """Independent immutable object fixture, not a CLI or a live transport."""
    def __init__(self,documents):
        self.objects={}
        self.calls=[]
        self.refused=0
        root={}
        pins=[]
        for path,data in documents.items():
            oid=git_oid('blob',data)
            self.objects['blobs/'+oid]={'sha':oid,'size':len(data),'encoding':'base64',
                                       'content':base64.b64encode(data).decode('ascii')}
            current=root
            parts=path.split('/')
            for name in parts[:-1]:
                current=current.setdefault(name,{})
            current[parts[-1]]=(oid,len(data))
            pins.append((path,oid))
        tree=self.tree(root)
        commit_data=(f'tree {tree}\nauthor Fixture <fixture@example.invalid> 0 +0000\n'
                     'committer Fixture <fixture@example.invalid> 0 +0000\n\nsynthetic\n').encode()
        self.commit=git_oid('commit',commit_data)
        self.objects['commits/'+self.commit]={'sha':self.commit,'tree':{'sha':tree}}
        self.objects['ref/heads/main']={'ref':'refs/heads/main','object':{'type':'commit','sha':self.commit}}
        self.grant=DocumentGrant('synthetic-p',self.commit,tuple(sorted(pins)))

    def tree(self,directory):
        entries=[]
        serial=[]
        for name,value in directory.items():
            if isinstance(value,dict):
                oid=self.tree(value)
                mode='040000';kind='tree';size=None
            else:
                oid,size=value
                mode='100644';kind='blob'
            entry={'path':name,'mode':mode,'type':kind,'sha':oid}
            if size is not None:
                entry['size']=size
            entries.append(entry)
            name_bytes=name.encode('utf-8')
            ordering=name_bytes+(b'/' if kind=='tree' else b'')
            serial.append((ordering,mode.lstrip('0').encode()+b' '+name_bytes+b'\0'+bytes.fromhex(oid)))
        raw=b''.join(data for _,data in sorted(serial))
        oid=git_oid('tree',raw)
        self.objects['trees/'+oid]={'sha':oid,'truncated':False,'tree':entries}
        return oid

    def get(self,endpoint):
        assert endpoint.startswith(PREFIX)
        if len(self.calls)>=128:
            self.refused+=1
            raise BudgetRefused('fixture GET budget exhausted')
        suffix=endpoint[len(PREFIX):]
        self.calls.append(suffix)
        return copy.deepcopy(self.objects[suffix])


def run_case(name,data,expected_calls,expected_pages,expect_refusal):
    # Walk ETAT last so a budget refusal cannot be mistaken for full coverage.
    documents={path:bytes([65+i])*size for i,(path,size) in enumerate(OTHER)}
    documents['ETAT.md']=data
    fake=SyntheticGit(documents)
    reader=GitHubDocumentReader('fixture/project','synthetic-p',fake.get,
                              cache_verified_trees=True,cache_verified_documents=True)
    completed=0
    reassembled=[]
    refused=False
    try:
        for path,raw in documents.items():
            first=reader.read_document(fake.grant,path)
            chunks=[]
            for i in range(len(first.segments)):
                current=first if i==0 else reader.read_document(fake.grant,path)
                assert current is first
                chunks.append(current.segments[i].text.encode('utf-8'))
                completed+=1
            assert b''.join(chunks)==raw
            reassembled.append(path)
    except BudgetRefused:
        refused=True
    counts=Counter(c.split('/')[0] for c in fake.calls)
    assert len(fake.calls)==expected_calls,(name,len(fake.calls),counts)
    assert completed==expected_pages,(name,completed)
    assert refused is expect_refusal and fake.refused==int(expect_refusal)
    assert counts['trees']==counts['blobs']==counts['commits']==7,counts
    assert counts['ref']==expected_calls-21,counts
    assert reader._cached_document_bytes==sum(map(len,documents.values()))
    assert len(reassembled)==(6 if refused else 7)
    print(f'PASS {name} bytes={len(data)} completed_pages={completed} GET={len(fake.calls)} refused_attempts={fake.refused} refs={counts["ref"]} trees={counts["trees"]} blobs={counts["blobs"]} commits={counts["commits"]} full_coverage={not refused}')

print('Python',platform.python_version(),platform.system(),platform.release(),platform.machine())
print('SOURCE_SHA256_OK memory=0e2f768df3568bbf23a7bad379829529b1ed26b5f32992616d59ed1399ebc909 reader=3b9f240ba30c8bef82184677ef6bd59dece08749fa447343eca5e8e52759cce7')
run_case('current_size_utf8',adversarial_utf8(661023),115,47,False)
run_case('ascii_limit',b'a'*770048,127,53,False)
run_case('utf8_guaranteed_limit',adversarial_utf8(769910),127,53,False)
run_case('utf8_guaranteed_limit_plus_one',adversarial_utf8(769911),128,53,True)
run_case('utf8_same_bytes_as_ascii_limit',adversarial_utf8(770048),128,53,True)
print('PASS_SCOPE_CACHE_UTF8_BOUNDED_SYNTHETIC_GET_5_OF_5; no live GET, package, token, native runtime or promotion')
