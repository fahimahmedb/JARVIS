"""Independent PR43 CLI challenge, no native payload/model/transport."""
import json,subprocess,sys,unittest
assert subprocess.check_output(['git','hash-object','accounting_candidate.py'],text=True).strip()=='f2b8667124f32f1c7d41c69c6ca197f0e7837395'
print('FULL_CANDIDATE_PIN_OK',flush=True)
VALID=(b'{"usage":{"prompt_tokens":64000,"prompt_tokens_details":{"cached_tokens":0},"completion_tokens":2,"total_tokens":64002},"timings":{"prompt_n":64000,"cache_n":0,"predicted_n":2},"choices":[{"finish_reason":"stop"}]}')
CMD=[sys.executable,'-I','-B','accounting_candidate.py','--slot','65536','--expected-prompt','64000','--output-budget','1024','--guard','128']
class Review(unittest.TestCase):
    def run_case(self,raw,code,status):
        p=subprocess.run(CMD,input=raw,capture_output=True,timeout=5)
        self.assertEqual(p.returncode,code);self.assertEqual(p.stderr,b'')
        out=json.loads(p.stdout);self.assertEqual(out['status'],status);self.assertIs(out['qualified'],False)
        return out
    def test_decoded_key_alias(self):
        raw=VALID.replace(b'"finish_reason":"stop"',b'"finish_reason":"length","finish_\\u0072eason":"stop"')
        self.run_case(raw,2,'BLOCK_RESPONSE_INPUT')
    def test_nested_unused_duplicate(self):
        self.run_case(VALID[:-1]+b',"extra":[{"x":1,"\\u0078":2}]}',2,'BLOCK_RESPONSE_INPUT')
    def test_exact_input_byte_boundary(self):
        raw=VALID+b' '*(65536-len(VALID));self.assertEqual(len(raw),65536)
        self.run_case(raw,0,'ACCOUNTING_CONSISTENT_UNQUALIFIED')
        self.run_case(raw+b' ',2,'BLOCK_RESPONSE_INPUT')
    def test_invalid_unicode_and_integer_limit(self):
        for raw in [VALID[:-1]+b',"extra":"\xff"}',VALID[:-1]+b',"extra":'+b'9'*5000+b'}']:
            self.run_case(raw,2,'BLOCK_RESPONSE_INPUT')
    def test_terminal_shape_deep_valid_json_refused(self):
        for depth in (950,2000,8000):
            raw=VALID.replace(b'"stop"',b'['*depth+b'0'+b']'*depth)
            self.run_case(raw,2,'BLOCK_INCOMPLETE_TURN')
if __name__=='__main__':unittest.main(verbosity=2)
