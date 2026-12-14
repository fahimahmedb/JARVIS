import json, os, unittest
from unittest.mock import patch
from types import SimpleNamespace
from m05_final_ingress import *

UNIT = 'jarvis-m05-deps-6v8agy2_.service'
INV = '147f34fe7f28457ebdff3cf5273c8b31'
# Fixture reconstructed from the hyphenated kernel UUID; not raw journal bytes.
BOOT = '4aa3fb04-ff14-49fa-8f08-0171d41c6701'.replace('-', '')
START = 4690544038953
ROW = {'MESSAGE_ID':RESOURCE_MESSAGE_ID,'UNIT':UNIT,'INVOCATION_ID':INV,'_BOOT_ID':BOOT,'_PID':'1','_UID':'0','__MONOTONIC_TIMESTAMP':'4690593900967','IP_METRIC_INGRESS_BYTES':'184028132'}

class FinalIngress(unittest.TestCase):
    def read(self, row=ROW, sampled=184028132):
        return final_ingress(json.dumps(row),UNIT,INV,BOOT,START,sampled)
    def test_exact_historical_record(self):
        self.assertEqual(self.read(),184028132)
    def test_late_overshoot(self):
        row = dict(ROW,IP_METRIC_INGRESS_BYTES='351000000')
        with self.assertRaisesRegex(ValueError,'FINAL_DOWNLOAD_CAP'):
            self.read(row,349000000)
    def test_cap_exact(self):
        self.assertEqual(self.read(dict(ROW,IP_METRIC_INGRESS_BYTES='350000000'),349000000),350000000)
    def test_missing_duplicate_record_and_field(self):
        for text in ('',json.dumps(ROW)+'\n'+json.dumps(ROW),json.dumps(ROW)[:-1]+',"_PID":"1"}'):
            with self.assertRaises(ValueError):
                final_ingress(text,UNIT,INV,BOOT,START,0)
    def test_wrong_identity_and_stale(self):
        for k,v in (('_PID','2'),('_UID','994'),('UNIT','foreign'),('INVOCATION_ID','a'*32),('_BOOT_ID','b'*32),('MESSAGE_ID','c'*32),('__MONOTONIC_TIMESTAMP',str(START-1))):
            with self.assertRaises(ValueError):self.read(dict(ROW,**{k:v}))
    def test_missing_invalid_or_regressive_counter(self):
        for x in (None,True,184028132,'-1','184028131','9223372036854775808',['184028132']):
            with self.assertRaises(ValueError):self.read(dict(ROW,IP_METRIC_INGRESS_BYTES=x))
    def test_absent_invocation(self):
        for invalid in ('','0'*32,'a'*33):
            with self.assertRaisesRegex(ValueError,'UNVERIFIED_INVOCATION_OR_BOOT'):
                final_ingress(json.dumps(ROW),UNIT,invalid,BOOT,START,0)
    def test_reader_bounded_wait_and_exact_query(self):
        with patch('m05_final_ingress.subprocess.run',side_effect=[SimpleNamespace(stdout=''),SimpleNamespace(stdout=json.dumps(ROW))]) as run, patch('m05_final_ingress.time.sleep') as sleep:
            self.assertEqual(read_final_ingress(UNIT,INV,BOOT,START,0),184028132)
            self.assertEqual(run.call_count,2);sleep.assert_called_once_with(0.25)
            self.assertIn('INVOCATION_ID='+INV,run.call_args.args[0]);self.assertIn('_PID=1',run.call_args.args[0]);self.assertEqual(run.call_args.kwargs['timeout'],3)
        with patch('m05_final_ingress.subprocess.run',return_value=SimpleNamespace(stdout='')) as run, patch('m05_final_ingress.time.sleep'):
            with self.assertRaisesRegex(ValueError,'MISSING_OR_MULTIPLE_FINAL_RECORDS'):read_final_ingress(UNIT,INV,BOOT,START,0)
            self.assertEqual(run.call_count,3)

if __name__ == '__main__':
    print('PID',os.getpid(),flush=True)
    unittest.main(verbosity=2)
