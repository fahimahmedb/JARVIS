"""RED/GREEN for ss IPv6 scope/crochets; reuse exact existing guard and diagnostic fixture."""
import hashlib
import ipaddress
import os
import pathlib
import re
import sys
import unittest
from unittest.mock import patch
import test_preopen_diagnostic as prior

ROOT=pathlib.Path(__file__).resolve().parent
HELPER=(ROOT/'listener_address.py.txt').read_text()
OLD=prior.VERIFY
BEFORE='addresses.add(str(ipaddress.ip_address(a.strip("[]").split("%")[0])))'
AFTER='addresses.add(listener_ip(a))'
assert OLD.count(BEFORE)==1
CANDIDATE=HELPER+OLD.replace(BEFORE,AFTER,1)

class ListenerFixture(prior.Fixture):
    def __init__(self,mode):
        super().__init__('nominal');self.address_mode=mode
    def run_bytes(self,args,timeout=8):
        if args[0]!='/usr/bin/ss':return super().run_bytes(args,timeout)
        self.reads+=1
        v4,v6=prior.OWN
        addresses={'outer':[v4+'%tailscale0','['+v6+']%tailscale0'],
                   'inner':[v4,'['+v6+'%tailscale0]'],
                   'bare':[v4,v6+'%tailscale0'],
                   'plain':[v4,'['+v6+']'],
                   'wildcard':[v4,'*'],
                   'unspecified':[v4,'[::]'],
                   'wrong_address':[v4,'[fd7a:115c:a1e0::99]%tailscale0'],
                   'malformed':[v4,'['+v6+']]%tailscale0'],
                   'wrong_pid':[v4,'['+v6+']%tailscale0'],
                   'wrong_port':[v4,'['+v6+']%tailscale0'],
                   'missing':[v4],
                   'extra':[v4,'['+v6+']%tailscale0','100.64.0.99']}[self.address_mode]
        # Observe both addresses even while shielded, as in the actual failing guard path.
        pid=os.getpid()+(1 if self.address_mode=='wrong_pid' else 0)
        port='444' if self.address_mode=='wrong_port' else '443'
        return ('\n'.join('LISTEN 0 128 '+a+':'+port+' *:* users:(("tailscaled",pid='+str(pid)+',fd=1))' for a in addresses)+'\n').encode()
    def call(self,guard):
        with patch.object(prior,'VERIFY',guard):
            return self.execute(prior.NEW)

class TestListenerAddress(unittest.TestCase):
    def test_exact_old_counterexample_and_fixed(self):
        old=ListenerFixture('outer');out,err=old.call(OLD)
        self.assertEqual(str(err),'BLOCK_FOREGROUND_PREOPEN')
        self.assertIn('LISTENER_BIND 41 VALUE',out);self.assertEqual(old.mutations,[])
        fixed=ListenerFixture('outer');out,err=fixed.call(CANDIDATE)
        self.assertIsNone(err);self.assertEqual(out,'');self.assertEqual(len(fixed.mutations),1)
        print('RED_OLD_OUTER_SCOPE_REFUSED_GREEN_EXACT_EXPECTED_BINDINGS',flush=True)
    def test_all_numeric_representations(self):
        for mode in ('inner','bare','plain'):
            with self.subTest(mode=mode):
                f=ListenerFixture(mode);out,err=f.call(CANDIDATE)
                self.assertIsNone(err);self.assertEqual(len(f.mutations),1)
    def test_valid_nominal_equivalence(self):
        for mode in ('inner','bare','plain'):
            a,b=ListenerFixture(mode),ListenerFixture(mode)
            self.assertIsNone(a.call(OLD)[1]);self.assertIsNone(b.call(CANDIDATE)[1])
            self.assertEqual((a.reads,a.mutations,a.clock),(b.reads,b.mutations,b.clock))
    def test_unexpected_binding_and_wildcards_rejected(self):
        for mode in ('wildcard','unspecified','wrong_address','malformed','missing','extra'):
            with self.subTest(mode=mode):
                f=ListenerFixture(mode);out,err=f.call(CANDIDATE)
                self.assertEqual(str(err),'BLOCK_FOREGROUND_PREOPEN');self.assertIn('LISTENER_BIND',out);self.assertEqual(f.mutations,[]);self.assertTrue(f.shield)
    def test_wrong_owner_and_port_still_rejected(self):
        for mode in ('wrong_pid','wrong_port'):
            f=ListenerFixture(mode);out,err=f.call(CANDIDATE)
            self.assertEqual(str(err),'BLOCK_FOREGROUND_PREOPEN');self.assertIn('LISTENER_BIND 40 ASSERT',out);self.assertEqual(f.mutations,[])
    def test_no_scope_guess_or_bracket_trimming_of_malformed(self):
        ns=dict(re=re,ipaddress=ipaddress);exec(compile(HELPER,'listener_ip','exec'),ns);parse=ns['listener_ip']
        for raw in ('*','0.0.0.0','::','[::]%tailscale0','not-a-number','[100.64.0.1]','[fd00::1]]%tailscale0','[fd00::1%tailscale0]%other','fd00::1%','fd00::1%bad/zone','fd00::1%zone%other','[fd00::1','fd00::1]',None,1):
            with self.subTest(raw=raw):
                with self.assertRaisesRegex(ValueError,'^BLOCK_LISTENER_ADDRESS_FORMAT$'):parse(raw)
        self.assertEqual(parse('[fd00::1]%tailscale0'),'fd00::1')
        self.assertEqual(parse('[fd00::1%tailscale0]'),'fd00::1')
        self.assertEqual(parse('fd00::1%2'),'fd00::1')
        self.assertEqual(parse('100.64.0.1%tailscale0'),'100.64.0.1')
    def test_source_offsets_unchanged(self):
        fixed=OLD.replace(BEFORE,AFTER,1)
        a,b=OLD.splitlines(),fixed.splitlines();self.assertEqual(len(a),len(b))
        self.assertEqual([i for i,(x,y) in enumerate(zip(a,b)) if x!=y],[41])

if __name__=='__main__':
    print('PRIMARY',os.getpid(),sys.version.split()[0],flush=True)
    print('OLD_VERIFY',prior.check_pin(OLD,3626,0x76ec2291),flush=True)
    print('HELPER_SHA256',hashlib.sha256(HELPER.encode()).hexdigest(),flush=True)
    print('CANDIDATE_SHA256',hashlib.sha256(CANDIDATE.encode()).hexdigest(),flush=True)
    unittest.main(verbosity=2)
