#!/usr/bin/env python3
"""F24 independent bridge: exact cold-copy candidate -> existing bounded
GnuPG envelope -> fresh quarantine -> engine receipt and revoke readback.
Synthetic only; no external storage, no network/model, no durable key.
"""
import contextlib,hashlib,json,os,pathlib,secrets,sqlite3,subprocess,tempfile,unittest,socket
from unittest.mock import patch
import chat,engine_boundary as E,qualification_restore as restoration
import m06_f24_encrypted_dev as enc
from test_restore_repair import RestoreWitness
class Bridge(RestoreWitness):
 def test_bounded_cold_copy_roundtrip(self):
  d=self.admit(self.data());self.assertTrue(chat.process());original=self.read(d)['receipt']
  self.ctx.__exit__(None,None,None);self.ctx=contextlib.nullcontext()
  with tempfile.TemporaryDirectory() as root:
   r=pathlib.Path(root);cold=r/'cold';a=restoration.rehearse(chat.HOME,cold)
   self.assertEqual(a['state'],'COLD_COPY_VERIFIED_NOT_ACTIVATED')
   inventory={p.relative_to(cold).as_posix():enc.sha(p.read_bytes()) for p in cold.rglob('*') if p.is_file()}
   size=sum(p.stat().st_size for p in cold.rglob('*') if p.is_file())
   print('COLD_FIXTURE_FILES',len(inventory),'BYTES',size,flush=True)
   self.assertLessEqual(len(inventory),enc.MAX_FILES);self.assertLessEqual(size,enc.LIMIT//2)
   home=r/'gpg';home.mkdir(mode=0o700);key=secrets.token_urlsafe(32).encode()
   try:
    ciphertext=enc.seal(cold,inventory,key,home);image=r/'cold.gpg';image.write_bytes(ciphertext);image.chmod(0o600)
    expected=enc.sha(ciphertext)
    self.assertNotIn(b'SQLite format 3',ciphertext)
    self.assertTrue(enc.open_bundle(image.read_bytes(),inventory,key,home,r/'nominal'))
    target=r/'nominal';self.assertTrue((target/'STOP').is_file())
    with contextlib.closing(sqlite3.connect((target/'control.db').as_uri()+'?mode=ro',uri=True)) as db:
     db.row_factory=sqlite3.Row;x=json.loads(db.execute('SELECT receipt FROM turns WHERE tid=?',(d['tid'],)).fetchone()[0]);self.assertEqual(original,x);E.verify(db,d['tid'],x)
     self.assertEqual(db.execute('SELECT count(*) FROM engine_grants WHERE revoked=0').fetchone()[0],0)
     self.assertEqual(db.execute('SELECT count(*) FROM engine_accounts WHERE quarantined=0').fetchone()[0],0)
    cases=[('tampered',ciphertext[:-12]+bytes([ciphertext[-12]^1])+ciphertext[-11:],key,inventory),('wrong_key',ciphertext,secrets.token_urlsafe(32).encode(),inventory),('wrong_manifest',ciphertext,key,{**inventory,'unexpected':enc.sha(b'fixture')}),('truncated',ciphertext[:len(ciphertext)//2],key,inventory)]
    for name,payload,secret,inv in cases:
     with self.subTest(case=name):
      with self.assertRaises(enc.Refused):enc.open_bundle(payload,inv,secret,home,r/name)
      self.assertFalse((r/name).exists())
    self.assertEqual(enc.sha(image.read_bytes()),expected)
    self.assertEqual(inventory,{p.relative_to(cold).as_posix():enc.sha(p.read_bytes()) for p in cold.rglob('*') if p.is_file()})
    self.assertEqual(self.post_count(),1)
    print('BRIDGE_NOMINAL_AND_4_NEGATIVE_PASS', 'cipher_bytes',len(ciphertext),flush=True)
   finally:
    result=subprocess.run([enc.GPGCONF,'--homedir',str(home),'--kill','gpg-agent'],capture_output=True,timeout=5,check=False)
    self.assertEqual(result.returncode,0)
if __name__=='__main__':
 def deny(*a,**k):raise AssertionError('NETWORK_FORBIDDEN_IN_BRIDGE')
 # GPG communication via its temporary local Unix sockets is deliberately not
 # Python network access; the project transport mocks cannot create sockets.
 with patch.object(socket.socket,'connect',deny),patch.object(socket.socket,'connect_ex',deny):
  r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([Bridge('test_bounded_cold_copy_roundtrip')]))
 raise SystemExit(0 if r.wasSuccessful() else 1)
