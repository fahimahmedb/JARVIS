DOM_TITLES={
 "renders the reported M04 summary, exact proof on demand and UNKNOWN on observed raw states",
 "clears immediately on refresh and does not restore an older response after 401",
 "clears on pagehide, rejects late data, and does not refetch after logout submission",
 "refuses to present inconsistent reported counts, even though transport returned 200",
 "preserves disclosure preference only for a continuous successful read of the same proof",
 "does not reopen changed decoded proof under identical advertised pins",
 "keeps reported summary but hides raw detail containing unrecognized evaluator-only fields",
 "keeps the summary but hides raw detail when a search has an unrecognized evaluator-only field",
 "keeps the summary but hides raw detail when a match has an unrecognized evaluator-only field",
 "consults without WebCrypto, but does not restore an earlier raw detail automatically",
 "distinguishes the browser network hint from actual source availability",
}

def dom_report_ok(report, expected_file):
 if not isinstance(report,dict) or report.get("success") is not True:return False
 for key,value in (("numTotalTests",len(DOM_TITLES)),("numPassedTests",len(DOM_TITLES)),("numFailedTests",0),("numPendingTests",0),("numTodoTests",0)):
  if type(report.get(key)) is not int or report[key]!=value:return False
 files=report.get("testResults")
 if not isinstance(files,list) or len(files)!=1 or not isinstance(files[0],dict):return False
 f=files[0]
 if f.get("name")!=str(expected_file) or f.get("status")!="passed":return False
 cases=f.get("assertionResults")
 if not isinstance(cases,list) or len(cases)!=len(DOM_TITLES):return False
 if not all(isinstance(x,dict) and x.get("status")=="passed" and isinstance(x.get("title"),str) for x in cases):return False
 return {x["title"] for x in cases}==DOM_TITLES
