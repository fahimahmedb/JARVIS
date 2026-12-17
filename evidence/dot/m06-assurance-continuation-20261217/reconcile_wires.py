# M06 offline readback, not a joined execution. stdin JSON keys: vector,m06,m04_terminal,wires.
import sys,json,hashlib
d=json.load(sys.stdin)
def b(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def h(v):return hashlib.sha256(v).hexdigest()
raw=d['wires']; own=json.loads(d['m06']); v=json.loads(d['vector'])
for name,expected in {
   'm06':'cda3a145c56064ad7e87a6ba5233e68ccb108c634b27f05792c7e6a2e7ce5517',
   'vector':'7de49f02cf89020240752c833bbefeb9609a32c06293fc3b9392a970defe6019',
   'm04_terminal':'9928254a074df47f0767a0d4247dd721b840cc02a98fc3f1a1eb99585f63ded1'
}.items():assert h(d[name].encode())==expected
lines=d['m04_terminal'].splitlines()
assert 'RESULT 8_CASES ALL_PASS NO_TASK_FINISH LOCAL_GIT_SQLITE' in lines
assert lines[-1]=='POST_PINS_OK SCRATCH_CLEANED'
m4=json.loads(next(l[7:] for l in lines if l.startswith('OUTPUT ')))
e,event=v['envelope'],v['binding_event']
affirm={'subject_commit':e['commit'],'task_id':e['task_id'],'project':e['project'],
        'request_digest':e['request_digest'],'objective_version':e['objective_version'],
        'fence_sha256':event['fence_sha256'],'envelope_sha256':event['envelope_sha256'],
        'generation':event['generation']}
assert all(own[k]==x for k,x in affirm.items())
assert all(m4['commit' if k=='subject_commit' else k]==x for k,x in affirm.items() if k!='generation')
assert m4['task_finish']=='NOT_EXECUTED' and m4['clearance_granted'] is False
assert m4['citation']=='SEPARATE_REVIEW_REQUIRED'
assert own['claim']=='UNKNOWN' and own['authority_granted'] is False
assert own['task_finish']=='NOT_EXECUTED' and own['live_fence']=='NOT_OBSERVED'
rows=[]
for text,link,entry,report in zip(raw,own['paths'],e['sources'],m4['sources'],strict=True):
    assert text==m4['wires'][entry['path']]
    assert report['path']==entry['path'] and report['request_sha256']==link['path_request_sha256']
    assert report['wire_sha256']==link['raw_wire_sha256'] and report['canonical_sha256']==link['wire_sha256']
    out=json.loads(text)
    assert out['segment_count']==report['pages']
    assert h(text.encode())==link['raw_wire_sha256'] and h(b(out))==link['wire_sha256']
    assert out['path']==entry['path']==link['path']
    assert out['source_sha256']==entry['sha256']==link['source_sha256']
    assert out['source_blob']==entry['blob_oid']==link['blob']
    assert out['commit']==e['commit'] and out['model_coverage']=='EXCERPTS_ONLY'
    assert [s['query'] for s in out['searches']]==entry['queries']==link['ordered_queries']
    assert [s['matching_lines'] for s in out['searches']]==[1,0]
    assert h(b({'path':entry['path'],'commit':e['commit'],'find_many':entry['queries']}))==link['path_request_sha256']
    rows.append({**link,'bytes':len(text.encode())})
print(json.dumps({'status':'MATCHED_M04_M06_READBACK_NOT_SAME_EXECUTION',**affirm,'paths':rows},
                 ensure_ascii=False,sort_keys=True,separators=(',',':')))
