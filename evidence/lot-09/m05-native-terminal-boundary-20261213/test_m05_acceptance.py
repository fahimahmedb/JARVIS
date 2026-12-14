import copy, os, pathlib, tempfile, unittest
from m05_acceptance import *

class Acceptance(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.s=pathlib.Path(self.tmp.name)/"scratch";self.s.mkdir()
  (self.s/"sourceHash.txt").write_bytes(b"a"*64+b"\n")
  (self.s/"DEPS_PASS").write_text("PASS_M05_NATIVE_DEPS_ONLY\n")
 def test_failed_terminal_cannot_advance(self):
  self.assertFalse(phase_accepted(self.s,"deps"))
  self.assertFalse(publish_acceptance(self.s,"deps",0,("ROOT_RESERVE",)))
  self.assertFalse(publish_acceptance(self.s,"deps",1,()))
  self.assertFalse(phase_accepted(self.s,"deps"))
 def test_pass_is_exact_phase_and_source(self):
  self.assertTrue(publish_acceptance(self.s,"deps",0,()))
  self.assertTrue(phase_accepted(self.s,"deps"))
  self.assertFalse(phase_accepted(self.s,"build"))
  (self.s/"sourceHash.txt").write_bytes(b"b"*64+b"\n")
  self.assertFalse(phase_accepted(self.s,"deps"))
 def test_duplicate_and_symlink_refused(self):
  self.assertTrue(publish_acceptance(self.s,"deps",0,()))
  with self.assertRaises(FileExistsError):publish_acceptance(self.s,"deps",0,())
  acceptance_path(self.s,"build").symlink_to(acceptance_path(self.s,"deps"))
  self.assertFalse(phase_accepted(self.s,"build"))
  with self.assertRaises(FileExistsError):publish_acceptance(self.s,"build",0,())
 def test_bad_source_hash_refused(self):
  (self.s/"sourceHash.txt").write_bytes(b"x"*65)
  with self.assertRaises(ValueError):publish_acceptance(self.s,"deps",0,())
  self.assertFalse(phase_accepted(self.s,"deps"))

class DOM(unittest.TestCase):
 def setUp(self):
  self.path=pathlib.Path("/scratch/src/.build/webapp-workspace/apps/desktop/src/app/shell/m05-consultation-view.test.tsx")
  self.report=dict(success=True,numTotalTests=3,numPassedTests=3,numFailedTests=0,numPendingTests=0,numTodoTests=0,testResults=[dict(name=str(self.path),status="passed",assertionResults=[dict(title=x,status="passed") for x in sorted(DOM_TITLES)])])
 def test_exact_cases(self):self.assertTrue(dom_report_ok(self.report,self.path))
 def test_zero_skipped_or_pending(self):
  for status in ("skipped","pending","todo","failed"):
   r=copy.deepcopy(self.report);r["testResults"][0]["assertionResults"][0]["status"]=status
   self.assertFalse(dom_report_ok(r,self.path))
  r=copy.deepcopy(self.report);r["numPendingTests"]=1;self.assertFalse(dom_report_ok(r,self.path))
 def test_wrong_file_empty_duplicate_title_or_false_success(self):
  for case in ("wrong_file","empty","duplicate","false_success","boolean_count","wrong_title"):
   r=copy.deepcopy(self.report);f=r["testResults"][0];a=f["assertionResults"]
   if case=="wrong_file":f["name"]="pagination.test.tsx"
   elif case=="empty":f["assertionResults"]=[]
   elif case=="duplicate":a[0]["title"]=a[1]["title"]
   elif case=="false_success":r["success"]=False
   elif case=="boolean_count":r["numFailedTests"]=False
   else:a[0]["title"]="unrelated passing test"
   self.assertFalse(dom_report_ok(r,self.path),case)

if __name__=="__main__":
 print("PID",os.getpid(),flush=True)
 unittest.main(verbosity=2)
