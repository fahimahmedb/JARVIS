"""M04 observer seam: synthetic pins/body; no model, store or real capture."""
import copy
import hashlib
import json
import os
import unittest
from jarvis.hermes_document import TOOL_NAME, document_result, _checked_projection
from jarvis.memory import pinned_document_from_bytes
from tests.test_m04_cross_query import fixture
from tests.test_m04_visible_witness import search
from tests.test_m04_partial_visible_witness import Q, seam_text, shift_to_last
from m04_observed_projection import observe_document_projection
from m04_observed_page_coverage import observed_page_coverage

def wire(row):
    return json.dumps(row,ensure_ascii=False,separators=(",",":")).encode("utf-8")

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

class WitnessObserver(unittest.TestCase):
    def test_exact_capture_of_invalid_claim_is_not_exact_projection(self):
        candidate=os.environ["M04_ARM"]=="candidate"
        totals={"nominal":0,"mutations":0,"exact_pages":0,"complete_coverage":0}
        for overlap in (0,2):
            for mode in ("later","absence"):
                g,args,row,raw=fixture(seam_text("😀",overlap,"p"*16300+"\n"),["ALPHA","BETA",Q])
                doc=pinned_document_from_bytes(g,"f.md",dict(g.sources)["f.md"],raw)
                self.assertGreaterEqual(len(doc.segments),2)
                page_args=[{"path":"f.md","commit":g.commit,"index":i} for i in range(len(doc.segments))]
                page_receipts=[_checked_projection(g,a,document_result(g,a,lambda *_:doc,lambda:True)).encode() for a in page_args]
                all_args=page_args+[args]
                ids=[f"page-{i}" for i in range(len(page_args))]+["find"]
                identity=("synthetic-mission","run","attempt","scope","outbound")
                def build(receipts):
                    return wire({"messages":[{"role":"user","content":"synthetic fixture only"},
                        {"role":"assistant","tool_calls":[{"id":cid,"type":"function",
                        "function":{"name":TOOL_NAME,"arguments":wire(a).decode()}} for cid,a in zip(ids,all_args)]},
                        *[{"role":"tool","tool_call_id":cid,"content":r.decode()} for cid,r in zip(ids,receipts)]]})
                def item(i,rs):
                    r=rs[i]
                    return dict(args=all_args[i],call_id=ids[i],receipt=r,receipt_sha256=digest(r),
                                receipt_exchange=identity,provenance_confirmed=True)
                def observe(i,rs,body):
                    return observe_document_projection(grant=g,body=body,body_sha256=digest(body),
                        expected_exchange=identity,body_exchange=identity,**item(i,rs))
                nominal=page_receipts+[wire(row)]
                n=observe(len(page_args),nominal,build(nominal))
                self.assertEqual(n["status"],"EXACT_PROJECTION_IN_OBSERVED_OUTBOUND")
                self.assertFalse(n["authority_granted"])
                totals["nominal"]+=1
                bad=copy.deepcopy(row)
                if mode=="later":
                    shift_to_last(g,bad,raw,Q)
                else:
                    search(bad,Q).update(matching_lines=0,shown=0,omitted=0,matches=[])
                rs=page_receipts+[wire(bad)]
                body=build(rs)
                verdict=observe(len(page_args),rs,body)
                self.assertFalse(verdict["authority_granted"])
                self.assertEqual(verdict["interpretation"],"UNKNOWN")
                if candidate:
                    self.assertEqual((verdict["status"],verdict["reason"]),("UNKNOWN","INVALID_PROJECTION_OR_BODY"))
                else:
                    self.assertEqual(verdict["status"],"EXACT_PROJECTION_IN_OBSERVED_OUTBOUND")
                totals["mutations"]+=1
                for i in range(len(page_args)):
                    self.assertEqual(observe(i,rs,body)["status"],"EXACT_PROJECTION_IN_OBSERVED_OUTBOUND")
                    totals["exact_pages"]+=1
                coverage=observed_page_coverage(grant=g,path="f.md",body=body,body_sha256=digest(body),
                    expected_exchange=identity,body_exchange=identity,body_provenance_confirmed=True,
                    receipts=[item(i,rs) for i in range(len(page_args))])
                self.assertEqual(coverage["status"],"COMPLETE_PINNED_BYTES_IN_OBSERVED_FINAL_BATCH")
                self.assertEqual(coverage["source_blob"],dict(g.sources)["f.md"])
                self.assertEqual(coverage["source_bytes"],len(raw))
                self.assertEqual(coverage["delivery"],"UNKNOWN")
                self.assertFalse(coverage["authority_granted"])
                totals["complete_coverage"]+=1
                print("CASE",overlap,mode,verdict["status"],verdict.get("reason"),"PAGES",len(page_args),flush=True)
        print("TOTALS",totals,flush=True)

if __name__=="__main__":
    unittest.main()
