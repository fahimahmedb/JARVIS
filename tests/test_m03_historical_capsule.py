"""The offline manual 7/18 artifact may never turn into a live receipt."""
from concurrent.futures import ThreadPoolExecutor
import copy
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.m03_historical_capsule import PINS, Reject, build, canonical, pinned_capsule, publish, sha


@unittest.skipUnless(os.getenv("JARVIS_M03_CAPSULE_INPUTS"),"provide the four redacted artifacts")
class HistoricalCapsule(unittest.TestCase):
    def setUp(self):
        source=Path(os.environ["JARVIS_M03_CAPSULE_INPUTS"])
        self.files={k:source/(k+".json") for k in PINS}
        self.inputs={k:path.read_bytes() for k,path in self.files.items()}
        self.packet=build(**self.inputs)

    def test_exact_input_answers_and_scope_match(self):
        p=self.packet
        self.assertEqual(p["status"],"HISTORICAL_ONLY_NOT_A_TASK")
        self.assertEqual((p["historical_source"]["documents"],p["historical_source"]["references"]),(7,18))
        self.assertEqual(len(p["public_brief"]["reponses"]),5)
        self.assertEqual(canonical(p["public_brief"])+b"\n",self.inputs["brief"])
        self.assertFalse(p["authority_granted"] or p["current_status_established"]
                         or p["current_stop_established"] or p["delivery_to_user_established"]
                         or p["automatic_readmission"])
        self.assertIsNone(p["workflow_transition"])
        self.assertNotIn("task_id",p)
        self.assertNotIn("request_id",p)
        self.assertEqual(p["live_mission_finish"],"NOT_EXECUTED")
        self.assertEqual(self.packet,build(**self.inputs))

    def test_each_component_substitution_refused_even_when_counts_constant(self):
        for k in PINS:
            altered=dict(self.inputs)
            altered[k]+=b"\n"
            with self.subTest(k=k), self.assertRaisesRegex(Reject,"PIN_"+k.upper()):
                build(**altered)

    def test_resigned_brief_or_live_scope_cannot_be_substituted(self):
        for view in (True,False):
            p=copy.deepcopy(self.packet)
            if view:
                p["public_brief"]["reponses"][0]["reponse"]="Un monde fictif."
            else:
                p["workflow_transition"]="DONE_VERIFIED"
            p.pop("capsule_sha256")
            p["capsule_sha256"]=sha(canonical(p))
            with self.assertRaisesRegex(Reject,"CAPSULE_SCOPE"):
                pinned_capsule(canonical(p),p["capsule_sha256"])

    def test_concurrent_local_publishes_are_idempotent_and_one_file(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/"deliveries"
            with ThreadPoolExecutor(max_workers=2) as pool:
                results=list(pool.map(lambda _:publish(folder,self.packet),range(2)))
            self.assertEqual(results[0],results[1])
            self.assertEqual([x.name for x in folder.iterdir()],results[:1])
            path=folder/results[0]
            self.assertEqual(path.stat().st_mode&0o077,0)
            raw=path.read_bytes()
            self.assertEqual(pinned_capsule(raw,self.packet["capsule_sha256"]),self.packet)
            with self.assertRaisesRegex(Reject,"CAPSULE_PIN"):
                pinned_capsule(raw,"0"*64)

    def test_corrupt_file_conflict_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/"local"
            folder.mkdir(mode=0o700)
            target=folder/("l06-history-"+self.packet["capsule_sha256"]+".json")
            target.write_bytes(b"synthetic-conflict")
            with self.assertRaisesRegex(Reject,"EXISTING_FILE_DIFFERS"):
                publish(folder,self.packet)
            self.assertEqual(target.read_bytes(),b"synthetic-conflict")
            self.assertEqual(len(list(folder.iterdir())),1)

    @unittest.skipUnless(os.getenv("JARVIS_M03_CAPSULE_RENDERER_INPUTS"),"provide the pinned M05 files")
    def test_readback_passes_original_mobile_renderer_without_creating_a_live_view(self):
        p=Path(os.environ["JARVIS_M03_CAPSULE_RENDERER_INPUTS"])
        pins={"render_m03_delivery.py":"9198effe0cb50a4748ea21fe4a34bc1a1bb1a89d","render_m04_documentary_brief.py":"e064f7e0c5a9af19a962902129bca2e0cf3443a4","render_m04_publication.py":"a3b58ed0ed5d1eb7342629a35f3590c9dea0622d","m04-l06-brief-preview.html":"c4c6addbc8628ddaa850b2469bcde91c23498bf8","m04-brief-unavailable-preview.html":"444a97074f84ae79a889d69986d085ce9a8f8749"}
        for name,oid in pins.items():
            raw=(p/name).read_bytes()
            self.assertEqual(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest(),oid)
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)/"private"
            name=publish(folder,self.packet)
            cmd=[sys.executable,"-B","-S","-m","tools.m03_historical_capsule","read","--capsule",str(folder/name),
                 "--expected-capsule-sha256",self.packet["capsule_sha256"],"--brief-only"]
            brief=subprocess.check_output(cmd,timeout=6)
        markup=subprocess.check_output([sys.executable,"-I","-B","-S",str(p/"render_m04_documentary_brief.py"),
                          "--case","l06","--brief-sha256",PINS["brief"]["sha256"]],input=brief,timeout=6)
        self.assertEqual(markup,(p/"m04-l06-brief-preview.html").read_bytes())
        unavailable=subprocess.check_output([sys.executable,"-I","-B","-S",str(p/"render_m04_publication.py"),
                               "--receipt-sha256",PINS["hermes"]["sha256"],"--case","wrong_references"],
                              input=self.inputs["hermes"],timeout=6)
        self.assertEqual(unavailable,(p/"m04-brief-unavailable-preview.html").read_bytes())
        self.assertNotIn(b"18 r",unavailable)

    def test_git_only_recipe_reads_exact_local_objects_not_working_copy(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            env=dict(PATH=os.defpath, LANG="C", GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL="/dev/null")
            prefix=["git","-c","protocol.allow=never","-C",str(root)]
            subprocess.run(prefix+["init","-q","--object-format=sha1"],env=env,check=True,timeout=6)
            command=[sys.executable,"-B","-S","-m","tools.m03_historical_capsule",
                     "build-from-git","--git-repo",str(root)]
            missing=subprocess.run(command,capture_output=True,check=False,timeout=6)
            self.assertEqual((missing.returncode,missing.stdout),(2,b""))
            for k,raw in self.inputs.items():
                oid=subprocess.check_output(prefix+["hash-object","-w","--stdin"],env=env,input=raw,timeout=6)
                self.assertEqual(oid.strip().decode("ascii"),PINS[k]["blob"])
                worktree=root/PINS[k]["path"]
                worktree.parent.mkdir(parents=True,exist_ok=True)
                worktree.write_bytes(b"not the approved object")
            accepted=subprocess.check_output(command,timeout=6)
            self.assertEqual(accepted,canonical(self.packet)+b"\n")

    def test_cli_build_and_read_in_independent_processes(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/"new"
            cmd=[sys.executable,"-B","-S","-m","tools.m03_historical_capsule"]
            arguments=[t for k,v in self.files.items() for t in ("--"+k,str(v))]
            p=subprocess.check_output(cmd+["build",*arguments,"--publish-dir",str(folder)],timeout=6)
            self.assertEqual(p,canonical(self.packet)+b"\n")
            name=next(folder.iterdir())
            answer=subprocess.check_output(cmd+["read","--capsule",str(name),"--expected-capsule-sha256",
                                             self.packet["capsule_sha256"],"--brief-only"],timeout=6)
            self.assertEqual(answer,self.inputs["brief"])
            invalid=subprocess.run(cmd+["read","--capsule",str(name),"--expected-capsule-sha256","f"*64],
                                   capture_output=True,check=False,timeout=6)
            self.assertEqual(invalid.returncode,2)
            self.assertFalse(invalid.stdout)
            self.assertIn(b"HISTORY_WITHHELD",invalid.stderr)


if __name__=="__main__":
    unittest.main()
