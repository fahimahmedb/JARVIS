"""QA native exact-head PR acceptance with API responses as fixtures, no gh subprocess."""
from __future__ import annotations
import copy,hashlib,importlib.util,sys,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("graph_qa",ROOT/"03_graph_qa.py")
guard=importlib.util.module_from_spec(spec);sys.modules[spec.name]=guard;spec.loader.exec_module(guard)
guard.sandbox_canary()
path=ROOT/"src"/"kanban_pr_acceptance.py"
raw=path.read_bytes()
assert hashlib.sha1(("blob "+str(len(raw))+"\0").encode()+raw).hexdigest()=="73ea1a5698b23233980047885f074166999b94a7"
spec=importlib.util.spec_from_file_location("native_pr",path)
pr=importlib.util.module_from_spec(spec);sys.modules[spec.name]=pr;spec.loader.exec_module(pr)
REPO="fixture-owner/fixture-repo"
URL="https://github.com/"+REPO+"/pull/1"
HEAD="a"*40
OLD="b"*40
PROFILE=str(ROOT/"home"/"profiles"/"qa")
APP=123
CTX="fixture-required-check"

def check(**changes):
    base={"id":1,"name":CTX,"head_sha":HEAD,"app":{"id":APP},"status":"completed","conclusion":"success",
          "html_url":"https://example.invalid/check"}
    base.update(changes);return base

def data():
    p={"headRefOid":HEAD,"baseRefName":"main","state":"OPEN",
       "baseRef":{"branchProtectionRule":{"requiredStatusChecks":[{"context":CTX,"app":{"databaseId":APP}}]}}}
    return {
        "graphql":{"data":{"repository":{"pullRequest":p}}},
        f"repos/{REPO}/rules/branches/main?per_page=100":[[]],
        f"repos/{REPO}/commits/{HEAD}/check-runs?per_page=100&filter=latest":[{"total_count":1,"check_runs":[check()]}],
        f"repos/{REPO}/commits/{HEAD}/statuses?per_page=100":[[]],
        f"repos/{REPO}/pulls/1":{"head":{"sha":HEAD},"base":{"ref":"main"},"state":"open","merged":False}
    }

class PrQA(unittest.TestCase):
    def collect(self,responses=None,contract=REPO,url=URL,assignee="qa",profile_error=None):
        d=data() if responses is None else responses
        calls=[]
        def api(endpoint,**kw):
            calls.append((endpoint,kw))
            self.assertEqual(kw.get("profile_home"),PROFILE)
            if endpoint not in d:raise AssertionError("unexpected endpoint "+endpoint)
            value=d[endpoint]
            if isinstance(value,Exception):raise value
            return copy.deepcopy(value)
        with patch.object(pr,"_api",side_effect=api),patch.object(pr,"_assignee_profile_home",return_value=PROFILE,side_effect=profile_error) as home,patch.object(pr.subprocess,"run",side_effect=AssertionError("REAL_SUBPROCESS_FORBIDDEN")):
            receipt=pr.collect_acceptance(contract,url,assignee=assignee)
            home.assert_called_once_with(assignee)
        return receipt,calls
    def verdict(self,expected,**kwargs):
        r,calls=self.collect(**kwargs)
        self.assertEqual(r["classification"],expected,r)
        self.assertEqual(r["ok"],expected=="success",r)
        return r,calls
    def test_exact_head_app_success_and_reread(self):
        r,calls=self.verdict("success")
        self.assertEqual(r["head_sha"],HEAD)
        self.assertEqual(r["required"],[{"context":CTX,"app_id":APP}])
        self.assertEqual([k for k,_ in calls],list(data()))
        self.assertIn('owner:"fixture-owner"',calls[0][1]["query"])
        self.assertEqual(r["checks"][0]["head_sha"],HEAD)
        for endpoint,kw in calls[1:4]:
            self.assertIs(kw.get("paginate"),True)
    def test_validate_contract_and_wrong_publication(self):
        self.assertEqual(pr.validate_contract(None),"local-only")
        self.assertEqual(pr.validate_contract(REPO),REPO)
        self.assertEqual(pr.validate_contract(URL),URL)
        for c in ("https://example.invalid/x/pull/1",URL+"?x=1",URL+"/",REPO+"/x",False,1):
            with self.subTest(c=c),self.assertRaises(ValueError):pr.validate_contract(c)
        for contract,url in ((REPO,"https://github.com/other/repo/pull/1"),(URL,URL[:-1]+"2"),(REPO,None)):
            r,calls=self.verdict("missing",contract=contract,url=url)
            self.assertEqual(calls,[])
    def test_no_required_checks(self):
        d=data();d["graphql"]["data"]["repository"]["pullRequest"]["baseRef"]["branchProtectionRule"]["requiredStatusChecks"]=[]
        self.verdict("missing",responses=d)
    def test_required_check_missing(self):
        d=data();d[f"repos/{REPO}/commits/{HEAD}/check-runs?per_page=100&filter=latest"]=[{"total_count":0,"check_runs":[]}]
        self.verdict("missing",responses=d)
    def test_stale_pending_failed_check(self):
        k=f"repos/{REPO}/commits/{HEAD}/check-runs?per_page=100&filter=latest"
        for changes,verdict in (({"head_sha":OLD},"stale"),({"status":"in_progress","conclusion":None},"pending"),({"conclusion":"failure"},"failure")):
            d=data();d[k]=[{"total_count":1,"check_runs":[check(**changes)]}]
            with self.subTest(verdict=verdict):self.verdict(verdict,responses=d)
    def test_wrong_app_or_status_not_attributable(self):
        d=data();d[f"repos/{REPO}/commits/{HEAD}/check-runs?per_page=100&filter=latest"]=[{"total_count":1,"check_runs":[check(app={"id":APP+1})]}]
        self.verdict("missing",responses=d)
        d[f"repos/{REPO}/commits/{HEAD}/statuses?per_page=100"]=[[{"context":CTX,"id":2,"state":"success","target_url":"https://example.invalid/status"}]]
        self.verdict("unverifiable_app",responses=d)
    def test_incomplete_pagination(self):
        d=data();d[f"repos/{REPO}/commits/{HEAD}/check-runs?per_page=100&filter=latest"][0]["total_count"]=2
        self.verdict("infra",responses=d)
    def test_head_base_changes_during_collection(self):
        for delta in ({"head":{"sha":OLD}},{"base":{"ref":"other"}},{"state":"closed","merged":False}):
            d=data();d[f"repos/{REPO}/pulls/1"].update(delta)
            with self.subTest(delta=delta):self.verdict("stale",responses=d)
    def test_closed_pr_initial(self):
        d=data();d["graphql"]["data"]["repository"]["pullRequest"]["state"]="CLOSED"
        self.verdict("infra",responses=d)
    def test_auth_failure_is_not_green(self):
        d=data();d["graphql"]=pr._GateAuthError("HTTP 403 on fixture")
        r,calls=self.verdict("auth",responses=d)
        self.assertIn("assignee profile 'qa'",r["detail"])
        r,calls=self.verdict("auth",profile_error=pr._GateAuthError("unresolved profile"))
        self.assertEqual(calls,[])
    def test_ruleset_required_checks_merge(self):
        d=data();d[f"repos/{REPO}/rules/branches/main?per_page=100"]=[[{"type":"required_status_checks","parameters":{"required_status_checks":[{"context":"second","integration_id":APP}]}}]]
        self.verdict("missing",responses=d)
    def test_local_only_does_not_prove_completion(self):
        r,calls=self.verdict("missing",contract="local-only",url=None)
        self.assertEqual(calls,[])
        print("OBS: native PR collection does not turn local-only into proof; terminal integration not tested")

if __name__=="__main__":unittest.main(verbosity=2)
