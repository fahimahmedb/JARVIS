import os, pathlib, re, stat

# Outer wrapper only: the existing root-owned private scratch parent is the seal boundary.
def acceptance_path(scratch, phase):
 return scratch.parent/(scratch.name+"."+phase+".accepted")

def acceptance_payload(scratch, phase):
 fd=os.open(scratch/"sourceHash.txt",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 with os.fdopen(fd,"rb") as f:
  if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):raise ValueError("SOURCE_HASH_NOT_REGULAR")
  b=f.read(66)
 if not re.fullmatch(rb"[0-9a-f]{64}\n",b):raise ValueError("SOURCE_HASH_INVALID")
 return phase.encode("ascii")+b"\n"+b

def phase_accepted(scratch, phase):
 try:
  expected=acceptance_payload(scratch,phase)
  fd=os.open(acceptance_path(scratch,phase),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
  with os.fdopen(fd,"rb") as f:
   s=os.fstat(f.fileno())
   return stat.S_ISREG(s.st_mode) and s.st_uid==0 and stat.S_IMODE(s.st_mode)==0o600 and f.read(len(expected)+1)==expected
 except (OSError,ValueError):return False

def publish_acceptance(scratch, phase, returncode, reasons):
 if type(returncode) is not int or returncode!=0 or reasons!=():return False
 expected=acceptance_payload(scratch,phase)
 fd=os.open(acceptance_path(scratch,phase),os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 with os.fdopen(fd,"wb") as f:f.write(expected)
 return phase_accepted(scratch,phase)

# Inner runner only: require all exact consultation cases, not a generic exit-zero.
DOM_TITLES={
 "renders the complete M04 projection and preserves UNKNOWN on observed raw states",
 "clears immediately on refresh and does not restore an older response after 401",
 "clears on pagehide, rejects late data, and does not refetch after logout submission",
}

def dom_report_ok(report, expected_file):
 if not isinstance(report,dict) or report.get("success") is not True:return False
 for key,value in (("numTotalTests",3),("numPassedTests",3),("numFailedTests",0),("numPendingTests",0),("numTodoTests",0)):
  if type(report.get(key)) is not int or report[key]!=value:return False
 files=report.get("testResults")
 if not isinstance(files,list) or len(files)!=1 or not isinstance(files[0],dict):return False
 f=files[0]
 if f.get("name")!=str(expected_file) or f.get("status")!="passed":return False
 cases=f.get("assertionResults")
 if not isinstance(cases,list) or len(cases)!=3:return False
 if not all(isinstance(x,dict) and x.get("status")=="passed" and isinstance(x.get("title"),str) for x in cases):return False
 return {x["title"] for x in cases}==DOM_TITLES
