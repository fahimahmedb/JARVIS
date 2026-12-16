"""One-shot OWNER live reader: real Git objects, offline gh executable fixture."""
import contextlib
import getpass
import io
import json
import os
import pty
import select
import subprocess
import sys
import termios
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant
from jarvis import owner_document as owner
import test_m04_github_reader as prior

FAKE = "github_pat_SYNTHETIC_ONLY_NOT_A_SECRET"

class LiveOwnerTests(unittest.TestCase):
    def setUp(self):
        self.f = prior.GitHubReaderTests("test_exact_membership_and_pagination")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.grant = DocumentGrant("JARVIS", self.f.commit, ((self.f.path, self.f.blob),))
        self.base = ["--github-live","--confirm-read-only","--commit",self.grant.commit,
                     "--source",self.f.path+"="+self.f.blob]
        self.objects = {}
        ref = self.f.get(self.f.prefix+"ref/heads/main")
        commit = self.f.get(self.f.prefix+"commits/"+self.f.commit)
        self.objects["ref/heads/main"] = ref
        self.objects["commits/"+self.f.commit] = commit
        oid = commit["tree"]["sha"]
        for name in self.f.path.split("/"):
            tree = self.f.get(self.f.prefix+"trees/"+oid)
            self.objects["trees/"+oid] = tree
            oid = next(e["sha"] for e in tree["tree"] if e["path"] == name)
        self.objects["blobs/"+oid] = self.f.get(self.f.prefix+"blobs/"+oid)
        self.gh = self.f.root/"gh-fixture"
        self.calls = self.f.root/"calls.jsonl"

    def fake_gh(self, fail=False, drift=False):
        code = ("#!"+sys.executable+"\n"
                "import json,os,sys,pathlib\n"
                "objects="+repr(self.objects)+"\n"
                "calls=pathlib.Path("+repr(str(self.calls))+")\n"
                "assert os.environ.get('GH_TOKEN')=="+repr(FAKE)+"\n"
                "assert 'GITHUB_TOKEN' not in os.environ and 'M04_AMBIENT' not in os.environ\n"
                "assert sys.argv[1:-1]==['api','--hostname','github.com','--method','GET',"
                "'--header','Accept: application/vnd.github+json','--header','X-GitHub-Api-Version: 2022-11-28']\n"
                "assert sys.argv[-1].startswith('repos/fahimahmedb/JARVIS/git/')\n"
                "suffix=sys.argv[-1].split('/git/',1)[1]\n"
                "home=pathlib.Path(os.environ['HOME'])\n"
                "assert home.stat().st_mode & 0o777==0o700 and (home/'gh').stat().st_mode & 0o777==0o700\n"
                "assert not list((home/'gh').iterdir())\n"
                "with calls.open('a') as f:f.write(json.dumps({'suffix':suffix,'home':str(home)})+'\\n')\n"
                "if "+repr(fail)+":print(os.environ['GH_TOKEN'],file=sys.stderr);sys.exit(1)\n"
                "obj=objects[suffix]\n"
                "if "+repr(drift)+" and suffix=='ref/heads/main' and len(calls.read_text().splitlines())>2:obj['object']['sha']='0'*40\n"
                "print(json.dumps(obj))\n")
        self.gh.write_text(code)
        self.gh.chmod(0o700)

    def cli(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = owner.main(args)
            except SystemExit as exc:
                rc = exc.code
        self.assertNotIn(FAKE,out.getvalue()+err.getvalue())
        return rc,out.getvalue(),err.getvalue()

    def test_trusted_live_gh_rejects_setid_bits(self):
        gh = Path("/synthetic/gh")

        def passwd(name):
            return type("Passwd", (), {"pw_uid": 1000 if name == "ubuntu" else 1001})()

        def verify(mode, accepted):
            info = type("Stat", (), {"st_uid": 0, "st_mode": owner.stat.S_IFREG | mode})()
            with patch.object(owner, "LIVE_GH", gh), \
                 patch.object(owner.pwd, "getpwnam", side_effect=passwd), \
                 patch.object(owner.os, "getuid", return_value=1000), \
                 patch.object(owner.os, "geteuid", return_value=1000), \
                 patch.object(owner.os, "access", return_value=True), \
                 patch.object(Path, "is_file", return_value=True), \
                 patch.object(Path, "is_symlink", return_value=False), \
                 patch.object(Path, "stat", return_value=info):
                if accepted:
                    self.assertEqual(owner._trusted_live_gh(), gh)
                else:
                    with self.assertRaisesRegex(Refusal, "GH_EXECUTABLE_NOT_TRUSTED"):
                        owner._trusted_live_gh()

        for mode in (0o755, 0o1755):
            with self.subTest(mode=oct(mode)):
                verify(mode, True)
        for mode in (0o4755, 0o2755, 0o6755, 0o775):
            with self.subTest(mode=oct(mode)):
                verify(mode, False)

    def test_exact_live_get_and_no_persistence(self):
        self.fake_gh()
        with patch.object(owner,"_trusted_live_gh",return_value=self.gh),patch.object(owner,"_read_live_token",return_value=FAKE),patch.dict(os.environ,{"GITHUB_TOKEN":"ambient-fixture","M04_AMBIENT":"1"}):
            rc,out,err=self.cli(self.base+["--find","BLOCK_LATE"])
        self.assertEqual((rc,err),(0,""))
        report=json.loads(out)
        self.assertEqual(report["mode"],"LIVE_GITHUB_GET_ONLY")
        self.assertEqual(report["remote_freshness"],"PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY")
        self.assertEqual(report["credential_scope"],"OWNER_CONFIRMED_NOT_INDEPENDENTLY_VERIFIED")
        self.assertFalse(report["runtime_admitted"])
        self.assertFalse(report["model_used"])
        self.assertEqual(report["sources"][0]["search"][0]["matching_lines"],1)
        self.assertEqual(report["total_bytes"],len(self.f.raw))
        calls=[json.loads(line) for line in self.calls.read_text().splitlines()]
        self.assertEqual(len(calls),9)
        self.assertEqual(calls[0]["suffix"],"ref/heads/main")
        self.assertEqual(calls[-1]["suffix"],"ref/heads/main")
        self.assertTrue(all(not Path(c["home"]).exists() for c in calls))

    def test_missing_confirmation_and_invalid_grant_before_secret(self):
        with patch.object(owner,"_trusted_live_gh") as gh,patch.object(owner,"_read_live_token") as token:
            for args in ([x for x in self.base if x!="--confirm-read-only"],
                         self.base+["--page","outside.md=0"],
                         self.base+["--find","bad\nquery"]):
                rc,out,err=self.cli(args)
                self.assertEqual((rc,out),(2,""))
            gh.assert_not_called();token.assert_not_called()
        self.assertFalse(self.calls.exists())

    def test_no_terminal_and_echo_fallback_refused(self):
        with patch.object(owner.sys.stdin,"isatty",return_value=False),patch.object(owner.getpass,"getpass") as ask:
            with self.assertRaisesRegex(Refusal,"PRIVATE_TERMINAL"):
                owner._read_live_token()
            ask.assert_not_called()
        import warnings
        def fallback(*a,**kw):
            warnings.warn("synthetic echo fallback",getpass.GetPassWarning)
            raise AssertionError("must not reach input")
        with patch.object(owner.sys.stdin,"isatty",return_value=True),patch.object(owner.sys.stderr,"isatty",return_value=True),patch.object(owner.getpass,"getpass",side_effect=fallback):
            with self.assertRaises(getpass.GetPassWarning):owner._read_live_token()

    def test_classic_token_and_accidental_arg_not_echoed(self):
        with patch.object(owner.sys.stdin,"isatty",return_value=True),patch.object(owner.sys.stderr,"isatty",return_value=True),patch.object(owner.getpass,"getpass",return_value="ghp_SYNTHETIC"):
            with self.assertRaisesRegex(Refusal,"FINE_GRAINED"):
                owner._read_live_token()
        rc,out,err=self.cli(self.base+["--token",FAKE])
        self.assertEqual((rc,out),(2,""))
        self.assertEqual(json.loads(err)["reason"],"OWNER_DOCUMENT_ARGUMENTS_INVALID")

    def test_transport_refusal_and_drift_no_partial_output(self):
        for fail,drift in ((True,False),(False,True)):
            self.calls.unlink(missing_ok=True)
            self.fake_gh(fail=fail,drift=drift)
            with patch.object(owner,"_trusted_live_gh",return_value=self.gh),patch.object(owner,"_read_live_token",return_value=FAKE):
                rc,out,err=self.cli(self.base)
            self.assertEqual((rc,out),(2,""))
            self.assertEqual(json.loads(err)["status"],"BLOCK")
            calls=[json.loads(line) for line in self.calls.read_text().splitlines()]
            self.assertTrue(all(not Path(c["home"]).exists() for c in calls))

    def test_real_pty_hidden_input(self):
        root=Path(owner.__file__).resolve().parents[1]
        script=("import sys;sys.path.insert(0,"+repr(str(root))+");"
                "from jarvis.owner_document import _read_live_token;"
                "assert _read_live_token()=="+repr(FAKE)+";print('PTY_HIDDEN_OK',flush=True)")
        master,slave=pty.openpty()
        transcript=bytearray()
        p=None
        try:
            p=subprocess.Popen([sys.executable,"-I","-B","-u","-c",script],
                               stdin=slave,stdout=slave,stderr=slave,start_new_session=True,
                               env={"PATH":os.defpath,"LANG":"C.UTF-8"})
            until=time.monotonic()+8
            sent=False
            while time.monotonic()<until:
                ready,_,_=select.select([master],[],[],0.1)
                if ready:
                    try:chunk=os.read(master,4096)
                    except OSError:break
                    if not chunk:break
                    transcript.extend(chunk)
                if not sent and b"(hidden):" in transcript:
                    self.assertFalse(termios.tcgetattr(slave)[3] & termios.ECHO)
                    os.write(master,FAKE.encode()+b"\n")
                    sent=True
                if b"PTY_HIDDEN_OK" in transcript:break
            self.assertTrue(sent)
            self.assertEqual(p.wait(timeout=3),0)
            self.assertIn(b"PTY_HIDDEN_OK",transcript)
            self.assertNotIn(FAKE.encode(),transcript)
            self.assertTrue(termios.tcgetattr(slave)[3] & termios.ECHO)
        finally:
            if p is not None and p.poll() is None:p.kill();p.wait(timeout=3)
            os.close(master);os.close(slave)

if __name__=="__main__":unittest.main()
