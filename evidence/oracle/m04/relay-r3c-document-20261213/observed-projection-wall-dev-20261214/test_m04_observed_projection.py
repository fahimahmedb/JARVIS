"""DEV only: byte-pinned synthetic projections and synthetic outbound captures."""
import copy
import hashlib
import json
import os
import sys
import unittest
from jarvis.memory import DocumentGrant, pinned_document_from_bytes, verify_document_pages
from jarvis.hermes_document import TOOL_NAME, document_result, _checked_projection
from m04_observed_projection import observe_document_projection


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


class ObservedProjection(unittest.TestCase):
    def setUp(self):
        self.raw = b"x" * 16382 + "€".encode() + b"\nBLOCK_LATE\nPASS_FIXTURE\n"
        blob = hashlib.sha1(b"blob " + str(len(self.raw)).encode() + b"\0" + self.raw).hexdigest()
        self.path = "docs/fixture.md"
        self.grant = DocumentGrant("fixture", "1" * 40, ((self.path, blob),))
        self.doc = pinned_document_from_bytes(self.grant, self.path, blob, self.raw)
        self.assertEqual(len(self.doc.segments), 2)
        self.args = [{"path": self.path, "commit": self.grant.commit, **kw}
                     for kw in ({"index": 0}, {"index": 1}, {"find_many": ["BLOCK_LATE", "ABSENT"]})]
        self.ids = ["p0", "p1", "multi"]
        self.rows = [document_result(self.grant, a, lambda g,p: self.doc, lambda: True) for a in self.args]
        self.receipts = [_checked_projection(self.grant, a, r).encode() for a,r in zip(self.args,self.rows)]
        self.body = {"messages": [{"role": "user", "content": "fixture only"},
                     {"role": "assistant", "tool_calls": [
                         {"id": cid, "type": "function", "function": {"name": TOOL_NAME, "arguments": wire(a).decode()}}
                         for cid,a in zip(self.ids,self.args)]},
                     *[{"role": "tool", "tool_call_id": cid, "content": r.decode()}
                       for cid,r in zip(self.ids,self.receipts)]]}
        self.exchange = ("fixture-mission", "run", "attempt", "scope", "next-body")

    def observe(self, i, body=None, raw=None, **kw):
        r = self.receipts[i]
        b = raw if raw is not None else wire(self.body if body is None else body)
        opts = dict(grant=self.grant, args=self.args[i], call_id=self.ids[i], receipt=r, body=b,
                    receipt_sha256=digest(r), body_sha256=digest(b), expected_exchange=self.exchange,
                    receipt_exchange=self.exchange, body_exchange=self.exchange, provenance_confirmed=True)
        opts.update(kw)
        return observe_document_projection(**opts)

    def exact(self, result, kind):
        self.assertEqual(result, {"status": "EXACT_PROJECTION_IN_OBSERVED_OUTBOUND", "kind": kind,
                                 "interpretation": "UNKNOWN", "authority_granted": False})

    def unknown(self, result, reason=None):
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertIs(result["authority_granted"], False)
        self.assertEqual(result["interpretation"], "UNKNOWN")
        if reason is not None: self.assertEqual(result["reason"], reason)
        self.assertNotIn("BLOCK_LATE", json.dumps(result))
        self.assertNotIn("content", result)

    def test_exact_mixed_batch_and_independent_complete_pages(self):
        for i,k in enumerate(["PAGE", "PAGE", "FIND_MANY"]): self.exact(self.observe(i), k)
        # Coverage is a separate operation using the existing full-page verifier.
        self.assertEqual(verify_document_pages(self.grant,self.path,self.rows[:2]), self.doc)
        self.assertEqual(self.rows[2]["model_coverage"], "EXCERPTS_ONLY")
        self.assertEqual([x["matching_lines"] for x in self.rows[2]["searches"]], [1,0])

    def test_preview_or_spill_does_not_promote_and_other_exact_survives(self):
        b = copy.deepcopy(self.body)
        b["messages"][-2]["content"] = "preview only; persisted path /fixture/spill"
        self.unknown(self.observe(1,b), "PROJECTION_NOT_REINJECTED_EXACTLY")
        self.exact(self.observe(0,b),"PAGE")
        self.exact(self.observe(2,b),"FIND_MANY")

    def test_missing_or_reordered_batch_refuses(self):
        b = copy.deepcopy(self.body); del b["messages"][-2]
        self.unknown(self.observe(0,b),"CURRENT_BATCH_INCOMPLETE")
        b = copy.deepcopy(self.body); b["messages"][-2],b["messages"][-1] = b["messages"][-1],b["messages"][-2]
        self.unknown(self.observe(0,b),"CURRENT_BATCH_AMBIGUOUS")

    def test_duplicate_current_id_in_old_history_refuses(self):
        b = copy.deepcopy(self.body)
        b["messages"][0:0] = [copy.deepcopy(b["messages"][1]),copy.deepcopy(b["messages"][2])]
        self.unknown(self.observe(2,b),"CALL_AMBIGUOUS_OR_REPLAYED")

    def test_same_bytes_wrong_exchange_and_hash(self):
        self.unknown(self.observe(2,body_exchange=(*self.exchange[:-1],"stale")),"EXCHANGE_UNBOUND")
        self.unknown(self.observe(2,provenance_confirmed=1),"EXCHANGE_UNBOUND")
        self.unknown(self.observe(2,body_sha256="0"*64),"CAPTURE_DRIFT")
        self.unknown(self.observe(2,receipt_sha256="0"*64),"CAPTURE_DRIFT")

    def test_wrong_typed_arguments_and_grant(self):
        for bad in [True,1.0,0]:
            b = copy.deepcopy(self.body)
            b["messages"][1]["tool_calls"][1]["function"]["arguments"] = wire(dict(self.args[1],index=bad)).decode()
            self.unknown(self.observe(1,b))
        self.unknown(self.observe(1,args=dict(self.args[1],commit="0"*40)))

    def test_reordered_multifind_and_invalid_receipt(self):
        b=copy.deepcopy(self.body)
        b["messages"][1]["tool_calls"][2]["function"]["arguments"]=wire(dict(self.args[2],find_many=["ABSENT","BLOCK_LATE"])).decode()
        self.unknown(self.observe(2,b),"CALL_DRIFT")
        row=copy.deepcopy(self.rows[2]);row["searches"][0]["shown"]=True
        r=wire(row)
        self.unknown(self.observe(2,receipt=r,receipt_sha256=digest(r)))

    def test_duplicate_json_and_unsupported_shapes(self):
        self.unknown(self.observe(0,raw=wire(self.body)[:-1]+b',"messages":[]}'))
        b=copy.deepcopy(self.body);b["messages"][-1]["content"]=[{"type":"text","text":self.receipts[2].decode()}]
        self.unknown(self.observe(2,b),"PROJECTION_NOT_REINJECTED_EXACTLY")
        b=copy.deepcopy(self.body);b["messages"][1]["tool_calls"][1]["function"]["name"]="other"
        self.unknown(self.observe(0,b),"CURRENT_BATCH_AMBIGUOUS")

    def test_single_find_stays_observation_not_literal_evaluator(self):
        a=dict(self.args[0]);del a["index"];a["find"]="BLOCK_LATE"
        row=document_result(self.grant,a,lambda g,p:self.doc,lambda:True)
        r=_checked_projection(self.grant,a,row).encode()
        b={"messages":[{"role":"assistant","tool_calls":[{"id":"single","type":"function","function":{"name":TOOL_NAME,"arguments":wire(a).decode()}}]},
                       {"role":"tool","tool_call_id":"single","content":r.decode()}]}
        self.exact(self.observe(0,b,args=a,call_id="single",receipt=r,receipt_sha256=digest(r)),"FIND")

    def test_new_assistant_and_noncanonical_receipt_do_not_infer(self):
        b=copy.deepcopy(self.body);b["messages"].append({"role":"assistant","content":"later"})
        self.unknown(self.observe(2,b))
        r=json.dumps(self.rows[2],ensure_ascii=False,sort_keys=True).encode()
        self.unknown(self.observe(2,receipt=r,receipt_sha256=digest(r)),"RECEIPT_DRIFT")

if __name__ == "__main__":
    print("PRIMARY_PID",os.getpid(),"PYTHON",sys.version.split()[0],flush=True)
    unittest.main(verbosity=2)
