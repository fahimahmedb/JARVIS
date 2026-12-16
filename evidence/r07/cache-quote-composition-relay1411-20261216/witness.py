"""R07: compose actual synthetic M04 producer output into pinned M06 fragments."""
import ast, base64, hashlib, json, pathlib, sys, types, unittest, copy, time
root=pathlib.Path(__file__).resolve().parent
pins={
'jarvis/__init__.py':'0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51',
'jarvis/core.py':'c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601',
'jarvis/model.py':'7bb5dae15b35432b3efdf552f57cdeb5cb0722b4',
'jarvis/memory.py':'74fe8113f3512d58450d3342d33ed8cdaebd8d56',
'jarvis/github_document.py':'2f217d42895268b0c5db85541fe0c1342349d387',
'tests/test_m04_github_reader.py':'2ef949d8ada1b226f8c357cbaad5feada4faac18',
'jarvis/m04_controller.py':'b0c5134c6f6ba021173e894953e874b3056a29ab',
'jarvis/hermes_document.py':'c23e7d688a330862a7617a2e52765e6b1a83c19a',
'tests/test_m04_controller.py':'43f6e9932978bd11615ab3aac63110edcd11d27c',
'tests/test_m04_projection_controller.py':'a98b2df4a4f84367f0e97fc4d358eeb48ceea913',
'tests/test_m04_mission_budget.py':'7c2f522dad29ba7aa74f07b54816f2c66f6ae93c',
'm06_reference.py':'bc9f6df3f5c2d26e4a70e15c484895aebf2ab0c5'}
def blob(b): return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
print("PYTHON",sys.version.split()[0],"RUNNER",blob(pathlib.Path(__file__).read_bytes()),flush=True)
for i,(path,pin) in enumerate(pins.items()):
    x=json.loads((root/f'input-{i}.json').read_text())
    assert (x['path'],x['sha'])==(path,pin)
    data=base64.b64decode(x['base64'])
    assert blob(data)==pin,(path,blob(data),pin)
    target=root/path; target.parent.mkdir(exist_ok=True)
    if target.exists(): assert target.read_bytes()==data
    else: target.write_bytes(data)
    print("PIN",path,pin,len(data),flush=True)
sys.path[:0]=[str(root),str(root/'tests')]
import jarvis.core as real_core
import jarvis.memory as real_memory
# Only the pre-test definitions of M06's pinned witness; no M06 cases replayed.
ref=(root/'m06_reference.py').read_text()
prefix,sep,_=ref.partition('\nstart=datetime.now(timezone.utc).isoformat();')
assert sep
lines=prefix.splitlines()
assert sum(l.startswith('core=module(') for l in lines)==1
assert sum(l.startswith('memory=module(') for l in lines)==1
lines=['import jarvis.core as core' if l.startswith('core=module(') else
       'import jarvis.memory as memory' if l.startswith('memory=module(') else l for l in lines]
ns={'__name__':'r07_m06_fragment_reference'}
exec(compile('\n'.join(lines),'<pinned-m06-definitions>','exec'),ns)
assert ns['memory'] is real_memory and ns['core'] is real_core
native=ns['native']; guard=ns['guard']
# Fixture-only change; exact original bank, same-length marker, no product changes.
p=root/'tests/test_m04_mission_budget.py'
original=p.read_text()
assert original.count('SYNTHETIC_MARKER_')==2
modified=original.replace('SYNTHETIC_MARKER_','SYNTHETIC MARKER ')
assert len(modified.encode())==len(original.encode())
print("FIXTURE",blob(modified.encode()),"same_source_length",len(modified.encode()),flush=True)
bank=types.ModuleType('r07_budget'); bank.__file__=str(p); sys.modules[bank.__name__]=bank
exec(compile(modified,str(p),'exec'),bank.__dict__)
class Composition(bank.MissionBudgetRegression):
    def test_composed(self):
        n=bank.NativeDouble(); scope=str(self.f.root/'session'); state=[True]
        pages={}; searches={}; positive=[]
        def refusal(label,fn,reason):
            with self.assertRaises((real_core.Refusal,guard.Refusal)) as cm: fn()
            self.assertEqual(str(cm.exception),reason)
            print("REFUSAL",label,reason,flush=True)
        with bank.guarded_document_controller(**self.options,is_running=lambda:state[0]) as (read,running):
            with bank.bind_document_tool(n,scope=scope,grant=self.grant,result_reader=read,is_running=running):
                entry=n.snapshot_registration(bank.TOOL_NAME,scope=scope)
                for args,expected in zip(self.requests,self.expected):
                    row=json.loads(entry.handler(args))
                    self.assertEqual(row,expected)
                    if 'index' in args: pages.setdefault(args['path'],[]).append(row)
                    else: searches[args['path']]=(args['find'],row)
                observed=self.child_calls()
                self.assertEqual(len(observed),71)
                self.assertLessEqual(len(observed),128)
                self.assertEqual([sum('/'+kind+'/' in x for x in observed) for kind in ('ref','commits','blobs','trees')],[50,7,7,7])
                self.assertEqual(sum(map(len,pages.values())),18)
                self.assertEqual(len(searches),7)
                def current(g,path): return g is self.grant and path in pages and running()
                for path,(query,result) in searches.items():
                    self.assertEqual(len(query.split()),3)
                    v=native.verify_find_receipt(self.grant,path,query,query,pages[path],result,current)
                    for key,value in dict(quote=query,context=query,line=1,scope="BOUND_TEXT_ONLY",claim_status="UNKNOWN",authority_granted=False,controller_coverage="COMPLETE_VERIFIED",model_coverage="EXCERPTS_ONLY",quote_visible_in_verified_excerpt=True).items():
                        self.assertEqual(v[key],value)
                    self.assertEqual(v["blob"],dict(self.grant.sources)[path])
                    self.assertEqual(v["commit"],self.grant.commit)
                    positive.append(path)
                    print("QUOTE_PASS",path,"pages",len(pages[path]),"blob",v["blob"],flush=True)
                self.assertEqual(len(positive),7)
                path=positive[0]; query,result=searches[path]; pg=pages[path]
                bad=copy.deepcopy(result); bad['search']['matches'][0]['line']=2
                refusal("projection_changed",lambda:native.verify_find_receipt(self.grant,path,query,query,pg,bad,current),"FIND_RESULT_MISMATCH")
                tampered=copy.deepcopy(pg); tampered[0]['text']='X'+tampered[0]['text'][1:]
                refusal("page_changed",lambda:native.verify_find_receipt(self.grant,path,query,query,tampered,result,current),"DOCUMENT_COVERAGE_SEGMENT_HASH")
                refusal("absent_quote",lambda:native.verify_find_receipt(self.grant,path,query,"SYNTHETIC MARKER Z",pg,result,current),"QUOTE_NOT_IN_RETURNED_EXCERPTS")
                state[0]=False
                refusal("revoked",lambda:native.verify_find_receipt(self.grant,path,query,query,pg,result,current),"TRANSFER_AUTHORITY_NOT_CURRENT")
                self.assertEqual(json.loads(entry.handler(self.requests[0])),bank.REFUSED)
                state[0]=True
                self.assertFalse(running())
                self.assertEqual(json.loads(entry.handler(self.requests[0])),bank.REFUSED)
                self.assertEqual(self.child_calls(),observed)
            self.assertIsNone(n.snapshot_registration(bank.TOOL_NAME,scope=scope))
        with self.assertRaisesRegex(real_core.Refusal,"DOCUMENT_REVOKED"):read(self.grant,self.requests[0])
        self.assertEqual(self.child_calls(),observed)
        print("PASS_COMPOSED 25_ROWS 18_PAGES 7_QUOTES 4_REFUSALS 71_OF_128_CALLS ZERO_AFTER_REVOKE",flush=True)
result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([Composition('test_composed')]))
sys.exit(not result.wasSuccessful())
