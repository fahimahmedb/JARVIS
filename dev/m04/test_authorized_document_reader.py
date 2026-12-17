import copy
import hashlib
import unittest

from jarvis.core import Refusal, canonical, digest
from jarvis.authorized_document_reader import make_adapter, V1_PUBLIC


def oid(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()


def fixture():
    body={f"sample/p{i}.md":f"Élément {i} : VALIDÉ VALIDÉ.\nTrace supplémentaire.\n".encode() for i in range(7)}
    docs=[dict(path=k,blob_oid=oid(v),terms=["VALIDÉ","absent"],sha256=digest(v)) for k,v in body.items()]
    request=dict(owner="fixture-owner",repository="fixture/atlas",commit="a"*40,task_id="b"*64,
                 recipient="fixture-recipient",files=docs)
    lease=dict(task_id=request["task_id"],generation=1,attempt_count=1,
               request_sha256=digest(canonical(request).encode()),lease_id="controller-fixture")
    return request,lease,body


class ScopedReader(unittest.TestCase):
    def setUp(self):
        self.req,self.lease,self.raw=fixture()
        self.calls=[]
        self.live=True
        self.adapter=make_adapter(self.load,lambda _:self.live)

    def load(self,path,blob):
        self.calls.append((path,blob))
        data=self.raw[path]
        self.assertEqual(oid(data),blob)
        return data

    def change(self,req):
        return {**self.lease,"request_sha256":digest(canonical(req).encode())}

    def test_exact_source_and_recomputed_redacted_counts(self):
        witness=self.adapter.read(self.req,self.lease)
        self.assertEqual(len(self.calls),7)
        public=self.adapter.verify(self.req,self.lease,witness)
        self.assertEqual(len(self.calls),14)
        self.assertEqual(public,dict(schema=V1_PUBLIC,status="LITERAL_FIELDS_RECOMPUTED",documents=7,
                    queries=14,matched_terms=7,distinct_matched_lines=7,total_occurrences=14))
        payload=canonical(public)
        for private in ("VALIDÉ","fixture-owner","fixture-recipient","sample/",self.lease["request_sha256"],self.lease["lease_id"]):
            self.assertNotIn(private,payload)

    def test_changed_lease_never_reopens_a_source(self):
        witness=self.adapter.read(self.req,self.lease)
        for key,value in (("generation",2),("attempt_count",2),("lease_id","other"),
                          ("request_sha256","c"*64),("generation",True)):
            with self.subTest(key=key),self.assertRaises(Refusal):
                self.adapter.verify(self.req,{**self.lease,key:value},witness)
        self.assertEqual(len(self.calls),7)

    def test_wrong_document_count_order_paths_or_terms_refused(self):
        bad=copy.deepcopy(self.req)
        bad["files"]=bad["files"][:-1]
        one=copy.deepcopy(self.req)
        one["files"][0]["path"]="../unexpected"
        two=copy.deepcopy(self.req)
        two["files"][0]["terms"]=["VISIBLE\nACTUAL"]
        for req in (bad,one,two):
            with self.assertRaises(Refusal):
                self.adapter.read(req,self.change(req))
        switched={**self.req,"files":list(reversed(self.req["files"]))}
        with self.assertRaises(Refusal):
            self.adapter.read(switched,self.lease)
        self.assertEqual(self.calls,[])

    def test_resigned_fabricated_observation_does_not_pass(self):
        observation=self.adapter.read(self.req,self.lease)
        for key,val in (("total_occurrences",15),("documents",6)):
            altered=copy.deepcopy(observation)
            altered["found"][key]=val
            altered.pop("observation_sha256")
            altered["observation_sha256"]=digest(canonical(altered).encode())
            with self.assertRaises(Refusal):
                self.adapter.verify(self.req,self.lease,altered)

    def test_wrong_blob_and_optional_sha_are_not_references(self):
        changed=copy.deepcopy(self.req)
        changed["files"][0]["sha256"]="9"*64
        with self.assertRaises(Refusal):
            self.adapter.read(changed,self.change(changed))
        wrong=make_adapter(lambda *args:"VALIDÉ forgé".encode("utf-8"),lambda _:True)
        with self.assertRaises(Refusal):
            wrong.read(self.req,self.lease)

    def test_stop_after_a_read_and_before_confirmation(self):
        witness=self.adapter.read(self.req,self.lease)
        self.live=False
        with self.assertRaises(Refusal):
            self.adapter.verify(self.req,self.lease,witness)
        read=[]
        def stop_in_read(path,blob):
            read.append(path)
            return self.raw[path]
        guarded=make_adapter(stop_in_read,lambda _:not read)
        with self.assertRaises(Refusal):
            guarded.read(self.req,self.lease)
        self.assertEqual(len(read),1)

    def test_loader_error_cannot_echo_private_data_in_the_refusal(self):
        def fake_loader(*a):
            raise OSError("private-owner/path")
        with self.assertRaisesRegex(Refusal,"^M04_BOUND_DOCUMENT_REFUSED$"):
            make_adapter(fake_loader,lambda _:True).read(self.req,self.lease)
