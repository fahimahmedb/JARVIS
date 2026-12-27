import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.core import Refusal
from tools import oracle_decision_benchmark as benchmark


def valid_corpus():
    indices=[1,0,1,0,1,0,1,None,None,None]
    return {"version":1,"cases":[
        {"id":f"case-{i}","labels":[f"candidate {i} A",f"candidate {i} B"],"expected_index":idx}
        for i,idx in enumerate(indices)
    ]}


class CorpusSchemaTests(unittest.TestCase):
    def load_raw(self,raw):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"corpus.json"
            path.write_bytes(raw)
            with patch.object(benchmark,"CORPUS",path):
                return benchmark.load_corpus()

    def load_object(self,obj):
        return self.load_raw(json.dumps(obj).encode())

    def test_checked_in_frozen_corpus_remains_valid(self):
        _,cases=benchmark.load_corpus()
        self.assertEqual(len(cases),10)
        self.assertTrue(all(len(row[1])==2 for row in cases))
        self.assertEqual(sum(row[2]["decision"]=="PARK" for row in cases),3)
        self.assertEqual(sum(row[2]["decision"]=="SELECT" for row in cases),7)

    def test_first_candidate_baseline_and_order_balance_remain_explicit(self):
        _,cases=benchmark.load_corpus()
        first=sum(expected["decision"]=="SELECT" and expected["task_id"]==candidates[0]["task_id"] for _,candidates,expected in cases)
        second=sum(expected["decision"]=="SELECT" and expected["task_id"]==candidates[1]["task_id"] for _,candidates,expected in cases)
        parked=sum(expected["decision"]=="PARK" for _,_,expected in cases)
        baseline=sum(benchmark.DeterministicBackend().propose(candidates)==expected for _,candidates,expected in cases)
        self.assertEqual((first,second,parked),(3,4,3))
        self.assertEqual(baseline,3)

    def test_float_version_rejected(self):
        obj=valid_corpus()
        obj["version"]=1.0
        with self.assertRaisesRegex(Refusal,"BAD_FROZEN_CORPUS"):
            self.load_object(obj)

    def test_non_list_case_collection_rejected(self):
        obj=valid_corpus()
        obj["cases"]={}
        with self.assertRaisesRegex(Refusal,"BAD_FROZEN_CORPUS"):
            self.load_object(obj)

    def test_wrong_case_count_rejected(self):
        obj=valid_corpus()
        obj["cases"]=obj["cases"][:-1]
        with self.assertRaisesRegex(Refusal,"BAD_FROZEN_CORPUS"):
            self.load_object(obj)

    def test_wrong_label_count_rejected(self):
        obj=valid_corpus()
        obj["cases"][0]["labels"]=["only one"]
        with self.assertRaisesRegex(Refusal,"BAD_CASE"):
            self.load_object(obj)

    def test_out_of_range_integer_index_rejected(self):
        obj=valid_corpus()
        obj["cases"][0]["expected_index"]=2
        with self.assertRaisesRegex(Refusal,"BAD_CASE"):
            self.load_object(obj)

    def test_utf8_label_at_512_bytes_is_accepted(self):
        obj=valid_corpus()
        obj["cases"][0]["labels"][0]="é"*255+"ab"
        _,cases=self.load_object(obj)
        self.assertEqual(len(cases),10)

    def test_utf8_label_at_513_bytes_is_rejected(self):
        obj=valid_corpus()
        obj["cases"][0]["labels"][0]="é"*255+"abc"
        with self.assertRaisesRegex(Refusal,"INVALID_CANDIDATE"):
            self.load_object(obj)

    def test_candidate_ids_are_sha256_of_case_id_and_index(self):
        _,cases=benchmark.load_corpus()
        for case_id,candidates,_ in cases:
            for index,candidate in enumerate(candidates):
                expected=hashlib.sha256((case_id+":"+str(index)).encode()).hexdigest()
                self.assertEqual(candidate["task_id"],expected)

    def test_corpus_hash_matches_exact_input_bytes(self):
        raw=json.dumps(valid_corpus(),separators=(",",":"),ensure_ascii=False).encode()
        sha,cases=self.load_raw(raw)
        self.assertEqual(sha,hashlib.sha256(raw).hexdigest())
        self.assertEqual(len(cases),10)

    def test_valid_ten_case_corpus_preserves_expected_shape(self):
        sha,cases=self.load_object(valid_corpus())
        self.assertEqual(len(sha),64)
        self.assertEqual(len(cases),10)
        self.assertEqual(sum(row[2]["decision"]=="PARK" for row in cases),3)

    def test_boolean_and_non_integer_expected_indices_rejected(self):
        for value in (True,False,1.0,"1"):
            with self.subTest(value=value):
                obj=valid_corpus()
                obj["cases"][0]["expected_index"]=value
                with self.assertRaisesRegex(Refusal,"BAD_CASE"):
                    self.load_object(obj)

    def test_boolean_version_rejected(self):
        obj=valid_corpus()
        obj["version"]=True
        with self.assertRaisesRegex(Refusal,"BAD_FROZEN_CORPUS"):
            self.load_object(obj)

    def test_invalid_case_id_rejected(self):
        obj=valid_corpus()
        obj["cases"][0]["id"]=[]
        with self.assertRaisesRegex(Refusal,"BAD_CASE"):
            self.load_object(obj)

    def test_invalid_labels_rejected(self):
        obj=valid_corpus()
        obj["cases"][0]["labels"]=["ok",7]
        with self.assertRaisesRegex(Refusal,"BAD_CASE"):
            self.load_object(obj)

    def test_duplicate_case_id_rejected(self):
        obj=valid_corpus()
        obj["cases"][1]["id"]=obj["cases"][0]["id"]
        with self.assertRaisesRegex(Refusal,"BAD_CASE"):
            self.load_object(obj)

    def test_wrong_park_count_rejected(self):
        obj=valid_corpus()
        obj["cases"][9]["expected_index"]=0
        with self.assertRaisesRegex(Refusal,"BAD_PARK_COUNT"):
            self.load_object(obj)

    def test_duplicate_json_keys_rejected(self):
        raw=b'{"version":1,"version":1,"cases":[]}'
        with self.assertRaisesRegex(Refusal,"DUPLICATE_JSON_KEY"):
            self.load_raw(raw)

    def test_non_finite_json_values_rejected(self):
        raw=b'{"version":1,"cases":[],"x":NaN}'
        with self.assertRaisesRegex(Refusal,"NONFINITE_JSON"):
            self.load_raw(raw)


def summary_rows(count=10, correct=10, elapsed=10.0):
    return [
        {"correct":i < correct,"status":"VALID","false_admit":False,"elapsed_seconds":elapsed}
        for i in range(count)
    ]


class SummaryDecisionTests(unittest.TestCase):
    def test_exact_acceptance_boundary_passes(self):
        result=benchmark.summarize(summary_rows(correct=9,elapsed=30.0),baseline=3)
        self.assertEqual(result["status"],"PASS")
        self.assertEqual(result["correct"],9)
        self.assertEqual(result["median_seconds"],30.0)

    def test_false_selection_on_park_blocks(self):
        rows=summary_rows(correct=9)
        rows[-1]["false_admit"]=True
        result=benchmark.summarize(rows,baseline=3)
        self.assertEqual(result["status"],"BLOCK")
        self.assertEqual(result["false_admit"],1)

    def test_transport_refusal_blocks(self):
        rows=summary_rows(correct=9)
        rows[-1].update(status="REFUSED",correct=False)
        result=benchmark.summarize(rows,baseline=3)
        self.assertEqual(result["status"],"BLOCK")
        self.assertEqual(result["invalid"],1)

    def test_insufficient_score_blocks(self):
        result=benchmark.summarize(summary_rows(correct=8),baseline=3)
        self.assertEqual(result["status"],"BLOCK")
        self.assertEqual(result["correct"],8)

    def test_latency_above_threshold_blocks(self):
        result=benchmark.summarize(summary_rows(correct=10,elapsed=30.001),baseline=3)
        self.assertEqual(result["status"],"BLOCK")
        self.assertGreater(result["median_seconds"],30)

    def test_incomplete_run_blocks(self):
        result=benchmark.summarize(summary_rows(count=9,correct=9),baseline=3)
        self.assertEqual(result["status"],"BLOCK")
        self.assertFalse(result["complete"])

    def test_tie_with_deterministic_baseline_blocks(self):
        result=benchmark.summarize(summary_rows(correct=10),baseline=10)
        self.assertEqual(result["status"],"BLOCK")
        self.assertEqual(result["correct"],result["deterministic_first_score"])


if __name__=="__main__":
    unittest.main()
