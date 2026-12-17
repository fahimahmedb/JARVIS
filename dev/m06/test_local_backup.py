"""Synthetic DEV regression only; requires M03 commit 140a8675."""
from pathlib import Path
from tempfile import TemporaryDirectory
from tools.m03_autonomy_dev import Scenario
from dev.m06.local_backup import inspect_backup
from unittest.mock import patch
from jarvis.core import Store
with TemporaryDirectory() as d:
 p=Path(d)
 for complete in (False,True):
  (p/str(complete)).mkdir()
  s=Scenario(p/str(complete))
  with s.store:
   batch=s.batch()
   if complete: batch.advance(limit=1)
   else:
    with patch.object(s.supervisor,"cycle",side_effect=RuntimeError("test interruption")):
     try: batch.advance()
     except RuntimeError as e: assert str(e)=="test interruption"
     else: raise AssertionError
   row,=s.store.status()["tasks"]
   backup=s.store.backup(p/(str(complete)+".sqlite"))
  old=backup.read_bytes()
  result=inspect_backup(backup,project=row["project"])
  expected="DOCUMENT_RECORDS_LOCALLY_CONSISTENT_UNATTESTED" if complete else "RESERVED_NOT_LEASED"
  assert result["tasks"]==[dict(task_id=row["id"],finding=expected)],result
  assert result["scope"]=="COPY_ONLY" and not any(result[k] for k in ("authority_granted","resume_allowed","replay_allowed"))
  assert backup.read_bytes()==old
  print(expected,"copy_unchanged=True")
  if complete:
   with Store(backup,p/"empty") as c:
    c.db.execute("UPDATE events SET detail='{}' WHERE kind='D04_FIXTURE_RENDERED'")
   result=inspect_backup(backup,project=row["project"])
   assert result["tasks"][0]["finding"]=="DOCUMENT_RECORDS_INCONSISTENT",result
   print("DOCUMENT_RECORDS_INCONSISTENT")
