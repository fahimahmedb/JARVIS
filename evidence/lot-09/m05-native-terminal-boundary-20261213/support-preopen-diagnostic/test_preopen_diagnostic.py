"""Pinned native guard + real parser; all host, clock and command inputs are doubles."""
import contextlib
import copy
import hashlib
import io
import ipaddress
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
from serve_observation import inspect_serve_json

ROOT=pathlib.Path(__file__).resolve().parent
OLD=(ROOT/'old_enable.py.txt').read_text()
NEW=(ROOT/'new_enable.py.txt').read_text()
VERIFY=(ROOT/'verify_transport.py.txt').read_text()

def check_pin(src,length,expected):
    b=src.encode();h=2166136261
    for c in b:h=((h^c)*16777619)&0xffffffff
    assert (len(b),h)==(length,expected),(len(b),hex(h))
    return hashlib.sha256(b).hexdigest()

HOST='synthetic.example.ts.net'; SOCKET='/run/synthetic-private/bridge.sock'
OWN=['100.64.0.10','fd7a:115c:a1e0::10']; PEER=['100.64.0.11','fd7a:115c:a1e0::11']
SESSION='synthetic-session-private'; SECRET='SYNTHETIC_SECRET_MUST_NOT_LEAK'

class Fixture:
    def __init__(self,mode='nominal'):
        self.mode=mode;self.shield=True;self.clock=0;self.mutations=[];self.reads=0;self.peer_reads=0;self.config_reads=0
    def monotonic(self):return self.clock
    def sleep(self,delay):self.clock+=delay
    def get(self,*args):
        self.reads+=1
        if args==('version','--json'):
            return {'short':'1.106.5','gitCommit':'051131ddb8d04fc5d29b248c27f5705ca55266d7'}
        if args==('status','--json'):
            self.peer_reads+=1
            return {'Self':{'DNSName':HOST+'.','Online':True,'UserID':1,'TailscaleIPs':OWN},
                    'Peer':{'dummy':{'OS':'iOS','Online':self.mode!='peer','UserID':1,'TailscaleIPs':PEER}},
                    'BackendState':'Running','CertDomains':[HOST]}
        if args==('debug','prefs'):
            if self.mode=='read_timeout':raise subprocess.TimeoutExpired([SECRET],8)
            return {'ShieldsUp':self.shield,'RunSSH':False,'RouteAll':False,'CorpDNS':False,'NetfilterMode':0}
        if args==('debug','netmap'):
            if self.mode=='missing_acl':return {SECRET:[]}
            one=lambda src,dst,k:{'IPProto':[6],src:[str(ipaddress.ip_address(a))+'/{}'.format(ipaddress.ip_address(a).max_prefixlen) for a in PEER],dst:[{k:str(ipaddress.ip_address(a))+'/{}'.format(ipaddress.ip_address(a).max_prefixlen),'Ports':{'First':443,'Last':443}} for a in OWN]}
            row={'PacketFilter':[one('Srcs','Dsts','Net')],'PacketFilterRules':[one('SrcIPs','DstPorts','IP')]}
            if self.mode=='acl':row['PacketFilter'][0]['Dsts'][0]['Ports']['First']=444
            return row
        raise AssertionError('unexpected command')
    def run_bytes(self,args,timeout=8):
        self.reads+=1
        if args[0]=='/usr/sbin/nft':
            rows=[]
            for name in ('input','forward'):
                rows.append({'chain':{'name':name,'hook':name,'prio':-10,'type':'filter','policy':'accept'}})
                rows.append({'rule':{'chain':name,'expr':[{'match':{'op':'==','left':{'meta':{'key':'iifname'}},'right':'tailscale0'}},{'drop':None}]}})
            if self.mode=='nft':rows.pop()
            return json.dumps({'nftables':rows}).encode()
        if args[1:]==['serve','status','--json']:
            self.config_reads+=1
            if self.mode=='serve' or (self.mode=='transient' and self.config_reads==1):return b'{}'
            return json.dumps({'Foreground':{SESSION:{'TCP':{'443':{'HTTPS':True}},'Web':{HOST+':443':{'Handlers':{'/':{'Proxy':'unix:'+SOCKET}}}}}}}).encode()
        if args[1:]==['funnel','status','--json']:
            return json.dumps({'AllowFunnel':{HOST+':443':True}}).encode() if self.mode=='funnel' else b'{}'
        if args[0]=='/usr/bin/ss':
            if self.shield:return b''
            if self.mode=='post_listener':return b''
            return ('\n'.join('LISTEN 0 128 '+('['+a+']' if ':' in a else a)+':443 *:* users:(("tailscaled",pid='+str(os.getpid())+',fd=1))' for a in OWN)+'\n').encode()
        if args[0]=='/usr/bin/systemctl':return str(os.getpid()).encode()
        raise AssertionError('unexpected command')
    def run(self,args,**kwargs):
        assert args==['synthetic-ts','set','--shields-up=false']
        self.mutations.append(tuple(args));self.shield=False
    def execute(self,source):
        def host(s):
            z=ipaddress.ip_network(s,strict=True)
            if z.num_addresses!=1:raise RuntimeError('BLOCK_ACL_PREFIX')
            return str(z.network_address)
        ns=dict(get=self.get,run_bytes=self.run_bytes,inspect_serve_json=inspect_serve_json,TS='synthetic-ts',
                json=json,re=re,ipaddress=ipaddress,pathlib=pathlib,host=host)
        exec(compile(VERIFY,'pinned_verify_transport','exec'),ns)
        out=io.StringIO();error=None
        with patch.object(sys,'argv',['synthetic',SOCKET]),patch.object(time,'monotonic',self.monotonic),patch.object(time,'sleep',self.sleep),patch.object(subprocess,'run',self.run),contextlib.redirect_stdout(out):
            try:exec(compile(source,'enable_excerpt','exec'),ns)
            except Exception as exc:error=exc
        return out.getvalue(),error

class TestDiagnostic(unittest.TestCase):
    def failure(self,mode,detail,kind='ASSERT'):
        f=Fixture(mode);out,err=f.execute(NEW)
        self.assertIsInstance(err,RuntimeError);self.assertEqual(str(err),'BLOCK_FOREGROUND_PREOPEN')
        self.assertTrue(err.__suppress_context__);self.assertIn('BLOCK_FOREGROUND_DETAIL_LAST '+detail,out)
        self.assertIn(' '+kind+'\n',out);self.assertEqual(f.mutations,[]);self.assertTrue(f.shield)
        for secret in (HOST,SOCKET,SESSION,SECRET,*OWN,*PEER):self.assertNotIn(secret,out)
        return out
    def test_old_aggregates_reason(self):
        f=Fixture('acl');out,err=f.execute(OLD)
        self.assertEqual(str(err),'BLOCK_FOREGROUND_PREOPEN');self.assertEqual(out,'');self.assertEqual(f.mutations,[])
    def test_peer(self):self.failure('peer','OWNER_PEER 5')
    def test_acl(self):self.failure('acl','ACL_RULES 15')
    def test_missing_acl_key(self):self.failure('missing_acl','ACL_RULES 12','KEY')
    def test_nft(self):self.failure('nft','NFT_RULES 18')
    def test_serve(self):self.failure('serve','SERVE_CONFIG 27')
    def test_funnel(self):self.failure('funnel','FUNNEL_CONFIG 29')
    def test_timeout_redacted(self):self.failure('read_timeout','STATUS_PREFS_NETMAP_READ 3','TIMEOUT')
    def test_postopen_failure_redacted(self):
        f=Fixture('post_listener');out,err=f.execute(NEW)
        self.assertEqual(str(err),'BLOCK_FOREGROUND_POSTOPEN');self.assertIn('LISTENER_BIND 42 ASSERT',out)
        self.assertTrue(err.__suppress_context__);self.assertEqual(len(f.mutations),1)
    def test_nominal_and_retry_equal(self):
        for mode in ('nominal','transient'):
            a,b=Fixture(mode),Fixture(mode)
            x,e=a.execute(OLD);y,f=b.execute(NEW)
            self.assertIsNone(e);self.assertIsNone(f);self.assertEqual((x,y),('',''))
            self.assertEqual(a.mutations,b.mutations);self.assertEqual(a.reads,b.reads);self.assertEqual(a.clock,b.clock)
    def test_failure_reads_equal(self):
        for mode in ('peer','acl','missing_acl','nft','serve','funnel','read_timeout'):
            a,b=Fixture(mode),Fixture(mode);a.execute(OLD);b.execute(NEW)
            self.assertEqual((a.reads,a.clock,a.mutations),(b.reads,b.clock,b.mutations))

if __name__=='__main__':
    print('PRIMARY',os.getpid(),sys.version.split()[0],flush=True)
    print('OLD',check_pin(OLD,503,0x0f2e4ee4),flush=True)
    print('VERIFY',check_pin(VERIFY,3626,0x76ec2291),flush=True)
    raw=(ROOT/'serve_observation.py').read_bytes()
    assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()=='018974a8c4d585d0e05fa54aba0a6c7f9eb9ccd2'
    unittest.main(verbosity=2)
