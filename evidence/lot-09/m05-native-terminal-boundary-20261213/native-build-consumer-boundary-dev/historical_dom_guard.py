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
