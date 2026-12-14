"""DEV only: recover from unbound tree size metadata on explicit later read."""
import base64
import json
import shlex
import unittest
from jarvis.core import MAX_BYTES, Refusal
from jarvis.github_document import GitHubDocumentReader, GhReadOnlyGet
import test_m04_github_reader as reader_fixture


class SizeRecoveryTests(unittest.TestCase):
    def setUp(self):
        f=reader_fixture.GitHubReaderTests("setUp")
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f=f
        self.addCleanup(lambda:self.assertEqual(f.git("status","--porcelain"),b""))
        self.leaf=f.git("rev-parse","HEAD:docs/project").decode().strip()
        self.leaf_endpoint=f.prefix+"trees/"+self.leaf
        self.mode=None

    def get(self,endpoint):
        v=self.f.get(endpoint)
        if endpoint==self.leaf_endpoint and self.mode in ("missing","bool","negative","large","wrong","both"):
            entry=next(e for e in v["tree"] if e["path"]=="etat.md")
            if self.mode=="missing": entry.pop("size")
            else: entry["size"]={"bool":True,"negative":-1,"large":MAX_BYTES+1,
                                 "wrong":len(self.f.raw)+1,"both":len(self.f.raw)+1}[self.mode]
        if "/blobs/" in endpoint:
            if self.mode=="both": v["size"]+=1
            if self.mode=="corrupt": v["content"]=base64.b64encode(b"z"*len(self.f.raw)).decode()
        return v

    def reader(self,cache=True):
        return GitHubDocumentReader("fixture/project",self.f.grant.project,self.get,cache_verified_trees=cache)

    def read(self,r):
        return r.read_document(self.f.grant,self.f.path)

    def accounting(self,r):
        self.assertEqual(r._cached_entries,sum(v[1] for v in r._tree_cache.values()))
        self.assertEqual(r._cached_bytes,sum(v[2] for v in r._tree_cache.values()))

    def nominal(self,r):
        doc=self.read(r)
        self.assertEqual(b"".join(s.text.encode() for s in doc.segments),self.f.raw)
        self.assertEqual(doc.blob,self.f.blob)
        self.accounting(r)
        return doc

    def recover(self,mode,error,first_count):
        r=self.reader(); self.mode=mode; self.f.calls.clear()
        with self.assertRaisesRegex(Refusal,error):self.read(r)
        self.assertEqual(len(self.f.calls),first_count)
        self.assertEqual(self.f.calls.count(self.leaf_endpoint),1)
        self.accounting(r)
        self.mode=None; self.f.calls.clear()
        self.nominal(r)
        self.assertEqual(len(self.f.calls),5)
        self.assertEqual(self.f.calls.count(self.leaf_endpoint),1)
        self.f.calls.clear(); self.nominal(r)
        self.assertEqual(len(self.f.calls),4)
        self.assertNotIn(self.leaf_endpoint,self.f.calls)
        print("RECOVER",mode,"first",first_count,"explicit",5,"warm",4,flush=True)

    def test_invalid_tree_size_refuses_then_recovers(self):
        for mode in ("missing","bool","negative","large"):
            with self.subTest(mode=mode): self.recover(mode,"GIT_BLOB_TOO_LARGE",5)

    def test_in_range_mismatch_refuses_then_recovers(self):
        self.recover("wrong","GITHUB_BLOB_INVALID",6)

    def test_matching_false_sizes_decoded_length_refuses_then_recovers(self):
        self.recover("both","GITHUB_BLOB_INVALID",6)

    def test_nominal_and_corrupt_blob_preserve_valid_cache(self):
        r=self.reader(); self.nominal(r); self.f.calls.clear()
        self.nominal(r); self.assertEqual(len(self.f.calls),4)
        self.mode="corrupt"; self.f.calls.clear()
        with self.assertRaisesRegex(Refusal,"GIT_OBJECT_IDENTITY_MISMATCH"):self.read(r)
        self.assertEqual(len(self.f.calls),3)
        self.mode=None; self.f.calls.clear(); self.nominal(r)
        self.assertEqual(len(self.f.calls),4); self.assertEqual(len(r._tree_cache),3)

    def test_no_cache_still_refuses_and_refetches_all_trees(self):
        r=self.reader(False); self.mode="wrong"
        with self.assertRaisesRegex(Refusal,"GITHUB_BLOB_INVALID"):self.read(r)
        self.assertEqual(len(self.f.calls),6)
        self.mode=None; self.f.calls.clear(); self.nominal(r)
        self.assertEqual(len(self.f.calls),7); self.assertFalse(r._tree_cache)

    def test_foreign_path_refused_without_get(self):
        r=self.reader(); self.nominal(r); self.f.calls.clear()
        with self.assertRaisesRegex(Refusal,"GITHUB_DOCUMENT_SCOPE"):
            r.read_document(self.f.grant,"other.md")
        self.assertEqual(self.f.calls,[]); self.assertEqual(len(r._tree_cache),3)


    def test_stale_mapping_cannot_evict_fresh_mapping(self):
        r=self.reader(); self.mode="wrong"
        old=r._tree(self.leaf)
        r._discard_size_metadata(self.leaf,old)
        self.mode=None
        fresh=r._tree(self.leaf)
        self.assertIsNot(old,fresh)
        r._discard_size_metadata(self.leaf,old)
        self.assertIs(r._tree_cache[self.leaf][0],fresh)
        self.accounting(r)

    def process_fixture(self,max_calls,running):
        f=self.f
        f.reader.read_document(f.grant,f.path)
        objects={ep:f.get(ep) for ep in list(dict.fromkeys(f.calls))}
        leaf=objects[self.leaf_endpoint]
        marker=f.root/"actual-calls"
        exe=f.root/"gh-synthetic"
        home=f.root/"private-home"; home.mkdir(mode=0o700)
        (home/"gh").mkdir(mode=0o700)
        responses=f.root/"responses"; responses.mkdir()
        lines=["#!/bin/sh","set -eu",
               '[ "$1 $2 $3 $4 $5" = "api --hostname github.com --method GET" ]',
               '[ "$GH_TOKEN" = "synthetic-only" ]',
               'endpoint=${10}',
               'printf "%s\\n" "$endpoint" >> '+shlex.quote(str(marker)),
               'case "$endpoint" in']
        for i,(endpoint,obj) in enumerate(objects.items()):
            target=responses/str(i)
            target.write_text(json.dumps(obj))
            if endpoint==self.leaf_endpoint: leaf_path=target
            lines.append(shlex.quote(endpoint)+') exec /bin/cat '+shlex.quote(str(target))+';;')
        lines.extend(['*) exit 7;;','esac'])
        exe.write_text("\n".join(lines)+"\n"); exe.chmod(0o700)
        wrong=json.loads(json.dumps(leaf))
        next(e for e in wrong["tree"] if e["path"]=="etat.md")["size"]+=1
        leaf_path.write_text(json.dumps(wrong))
        transport=GhReadOnlyGet("fixture/project",exe,home,"synthetic-only",
                                max_calls=max_calls,wall_seconds=20,timeout=4,is_running=running)
        r=GitHubDocumentReader("fixture/project",f.grant.project,transport,cache_verified_trees=True)
        def repair():leaf_path.write_text(json.dumps(leaf))
        def calls():return marker.read_text().splitlines() if marker.exists() else []
        return r,transport,repair,calls

    def test_actual_children_keep_budget_across_explicit_recovery(self):
        r,t,repair,calls=self.process_fixture(11,lambda:True)
        with self.assertRaisesRegex(Refusal,"GITHUB_BLOB_INVALID"):self.read(r)
        self.assertEqual(len(calls()),6); self.assertEqual(t._remaining,5)
        repair(); self.nominal(r)
        observed=calls(); self.assertEqual(len(observed),11)
        self.assertEqual(t._remaining,0)
        self.assertEqual(observed.count(self.leaf_endpoint),2)
        with self.assertRaisesRegex(Refusal,"GH_CALL_BUDGET_EXHAUSTED"):self.read(r)
        self.assertEqual(calls(),observed)
        print("ACTUAL_CHILDREN first=6 recovery=5 remaining=0 no_extra=PASS",flush=True)

    def test_actual_children_stop_prevents_explicit_recovery(self):
        state=[True]
        r,t,repair,calls=self.process_fixture(11,lambda:state[0])
        with self.assertRaisesRegex(Refusal,"GITHUB_BLOB_INVALID"):self.read(r)
        observed=calls(); self.assertEqual(len(observed),6)
        repair(); state[0]=False
        with self.assertRaisesRegex(Refusal,"GH_CONTROLLER_REVOKED"):self.read(r)
        state[0]=True
        with self.assertRaisesRegex(Refusal,"GH_CONTROLLER_REVOKED"):self.read(r)
        self.assertEqual(calls(),observed); self.assertEqual(t._remaining,5)
        print("ACTUAL_CHILDREN stop=sticky no_extra=PASS remaining=5",flush=True)


if __name__=="__main__":unittest.main(verbosity=2)
