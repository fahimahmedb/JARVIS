#!/usr/bin/env python3
"""M06 repair acceptance on synthetic profiles only. No live model or deploy."""
import contextlib,sqlite3,tempfile,pathlib,json,unittest,socket
from unittest.mock import patch
import chat,engine_boundary as E,qualification_restore as restoration
import os
import test_engine_boundary as F

class RestoreWitness(F.Native):
 def setUp(self):
  with patch.dict(os.environ,{"JARVIS_PROJECTS":"{}"}):super().setUp()
  # Match production-shaped three-store layout using ONLY our TemporaryDirectory.
  self.ctx.__exit__(None,None,None)
  sub=chat.HOME/"hermes";sub.mkdir()
  for n in ("state.db","state.db-wal","state.db-shm","state.db.fts_rebuild.lock","state.db.quarantine.lock","cache"):
   a=chat.HOME/n
   if a.exists():a.rename(sub/n)
  (chat.HOME/"projects.json").write_text("{}\n")
  self.ctx=chat.open_persistence(chat.profile_scope(home=sub),eager=True);chat.STORE=self.ctx.__enter__()


class Restored(RestoreWitness):
 def close_fixture(self):self.ctx.__exit__(None,None,None);self.ctx=contextlib.nullcontext()
 def corrupt_effect(self,d):
  with chat.tx() as db:
   x=json.loads(db.execute('SELECT evidence FROM engine_effects WHERE tid=?',(d['tid'],)).fetchone()[0]);x['content_sha256']='f'*64
   db.execute('UPDATE engine_effects SET evidence=? WHERE tid=?',(chat.canonical(x),d['tid']))
 def test_valid_strong_archive_receipt_preserved_authority_revoked(self):
  d=self.admit(self.data());self.assertTrue(chat.process());before=self.read(d)['receipt'];self.close_fixture()
  with tempfile.TemporaryDirectory() as root:
   dest=pathlib.Path(root)/'restore';out=restoration.rehearse(chat.HOME,dest);self.assertEqual(out['state'],'COLD_COPY_VERIFIED_NOT_ACTIVATED');self.assertEqual(out['revoked_engine_grants'],1);self.assertEqual(out['quarantined_engine_accounts'],1);self.assertEqual(out['archived_engine_effects'],1)
   with contextlib.closing(sqlite3.connect((dest/'control.db').as_uri()+'?mode=ro',uri=True)) as db:
    db.row_factory=sqlite3.Row;x=json.loads(db.execute('SELECT receipt FROM turns WHERE tid=?',(d['tid'],)).fetchone()[0]);self.assertEqual(x,before);E.verify(db,d['tid'],x);self.assertEqual(db.execute('SELECT count(*) FROM engine_grants WHERE revoked=0').fetchone()[0],0);self.assertEqual(db.execute('SELECT count(*) FROM engine_accounts WHERE quarantined=0').fetchone()[0],0);self.assertTrue((dest/'STOP').exists())
  self.assertEqual(self.post_count(),1)
 def test_modified_engine_receipt_refused_no_destination(self):
  d=self.admit(self.data());self.assertTrue(chat.process());self.corrupt_effect(d);self.close_fixture()
  with tempfile.TemporaryDirectory() as root:
   dest=pathlib.Path(root)/'restore'
   with self.assertRaisesRegex(ValueError,'archived engine receipt mismatch'):restoration.rehearse(chat.HOME,dest)
   self.assertFalse(dest.exists());self.assertEqual(self.post_count(),1)
 def test_binding_damaged_refused(self):
  d=self.admit(self.data());self.assertTrue(chat.process())
  with chat.tx() as db:db.execute('DELETE FROM engine_turns WHERE tid=?',(d['tid'],))
  self.close_fixture()
  with tempfile.TemporaryDirectory() as root:
   dest=pathlib.Path(root)/'restore'
   with self.assertRaisesRegex(ValueError,'archived engine route mismatch'):restoration.rehearse(chat.HOME,dest)
   self.assertFalse(dest.exists())
 def test_unknown_preserved_quarantine_never_replay(self):
  a=self.admit(self.data());self.assertTrue(chat.process());self.mock.mode='timeout';b=self.admit(self.data());self.assertTrue(chat.process());self.assertEqual(self.effects(b)[0]['state'],'UNKNOWN');self.close_fixture()
  with tempfile.TemporaryDirectory() as root:
   dest=pathlib.Path(root)/'restore';out=restoration.rehearse(chat.HOME,dest);self.assertEqual(out['unknown_engine_effects'],1)
   with contextlib.closing(sqlite3.connect((dest/'control.db').as_uri()+'?mode=ro',uri=True)) as db:
    self.assertEqual(db.execute('SELECT state FROM engine_effects WHERE tid=?',(b['tid'],)).fetchone()[0],'UNKNOWN');self.assertEqual(db.execute('SELECT quarantined FROM engine_accounts').fetchone()[0],1)
   self.assertEqual(self.post_count(),2)
 def test_unreconciled_sent_refused(self):
  d=self.admit(self.data());self.assertTrue(chat.process())
  with chat.tx() as db: db.execute("UPDATE engine_effects SET state='SENT' WHERE tid=?",(d['tid'],))
  self.close_fixture()
  with tempfile.TemporaryDirectory() as root:
   dest=pathlib.Path(root)/'restore'
   with self.assertRaisesRegex(ValueError,'unresolved active engine effect'):restoration.rehearse(chat.HOME,dest)
   self.assertFalse(dest.exists());self.assertEqual(self.post_count(),1)

if __name__=='__main__':
 def deny(*a,**k):raise AssertionError('NETWORK_FORBIDDEN_IN_RESTORE_RUN')
 suite=unittest.TestSuite(Restored(n) for n in Restored.__dict__ if n.startswith('test_'))
 with patch.object(socket.socket,'connect',deny),patch.object(socket.socket,'connect_ex',deny):r=unittest.TextTestRunner(verbosity=2).run(suite)
 raise SystemExit(0 if r.wasSuccessful() else 1)
