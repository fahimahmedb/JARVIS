#!/usr/bin/env python3
"""Offline deterministic package and platform-plan tests."""
import unittest,tempfile, pathlib, os, zipfile, stat, hashlib
import platform_package as P
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name);self.root.chmod(0o700)
        (self.root/"a.py").write_text("print('synthetic')\n")
        (self.root/"readme.md").write_text("fixture")
        self.z=self.root/"a.zip";self.pins=P.build(self.z,self.root,("a.py","readme.md"))
    def tearDown(self):self.tmp.cleanup()
    def verify(self,z=None,pins=None):
        pins=pins or self.pins;return P.verify(z or self.z,pins["package_sha256"],pins["manifest_sha256"])
    def test_repeatable(self):
        z=self.root/"b.zip";p=P.build(z,self.root,("a.py","readme.md"));self.assertEqual(p,self.pins);self.assertEqual(z.read_bytes(),self.z.read_bytes())
        self.assertEqual(self.verify()["status"],"VERIFIED_CANDIDATE_NOT_INSTALLED")
    def test_independent_pins(self):
        with self.assertRaises(P.Block):P.verify(self.z,"","")
    def test_archive_tamper(self):
        z=self.root/"b.zip";z.write_bytes(self.z.read_bytes()+b"tamper")
        with self.assertRaises(P.Block):self.verify(z)
    def test_manifest_tamper(self):
        with self.assertRaises(P.Block):P.verify(self.z,self.pins["package_sha256"],"0"*64)
    def forged(self,name,mode=stat.S_IFREG|0o600):
        z=self.root/"forged.zip"
        with zipfile.ZipFile(self.z) as old,zipfile.ZipFile(z,"w") as new:
            for i in old.infolist():new.writestr(i,old.read(i.filename))
            i=zipfile.ZipInfo(name);i.create_system=3;i.external_attr=mode<<16;new.writestr(i,b"bad")
        return z,{"package_sha256":P.digest(z.read_bytes()),"manifest_sha256":self.pins["manifest_sha256"]}
    def test_traversal(self):
        z,ps=self.forged("../outside")
        with self.assertRaises(P.Block):self.verify(z,ps)
    def test_duplicate(self):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore");z,ps=self.forged("a.py")
        with self.assertRaises(P.Block):self.verify(z,ps)
    def test_symlink(self):
        z,ps=self.forged("link",stat.S_IFLNK|0o600)
        with self.assertRaises(P.Block):self.verify(z,ps)
    def test_unmanifested(self):
        z,ps=self.forged("extra")
        with self.assertRaises(P.Block):self.verify(z,ps)
    def test_private_stage(self):
        dest=self.root/"new"
        r=P.stage(self.z,self.pins["package_sha256"],self.pins["manifest_sha256"],dest,self.root)
        self.assertEqual(r["status"],"STAGED_PRIVATE_NOT_INSTALLED");self.assertEqual((dest/"a.py").read_bytes(),(self.root/"a.py").read_bytes())
        self.assertEqual((dest/"a.py").stat().st_mode&0o777,0o600)
        with self.assertRaises(FileExistsError):P.stage(self.z,self.pins["package_sha256"],self.pins["manifest_sha256"],dest,self.root)
    def test_stage_outside(self):
        with self.assertRaises(P.Block):P.stage(self.z,self.pins["package_sha256"],self.pins["manifest_sha256"],self.root.parent/"bad",self.root)
    def test_bad_root_mode(self):
        self.root.chmod(0o755)
        with self.assertRaises(P.Block):P.stage(self.z,self.pins["package_sha256"],self.pins["manifest_sha256"],self.root/"new",self.root)
        self.root.chmod(0o700)
    def test_plan_ready_stage_not_active(self):
        o={"source_scope":"fixture","arch":"aarch64","python_version":[3,12],"free_bytes":50_000_000,"rollback_reserve_bytes":100000,"mem_available_bytes":3*1024**3,"stop_active":False,"scratch_private":True,"active_model":"QWEN"}
        p=P.plan(o,self.verify());self.assertEqual(p["staging_status"],"STAGE_ONLY_CANDIDATE");self.assertEqual(p["activation_status"],"BLOCK");self.assertIn("EXISTING_MODEL_DO_NOT_REPLACE_AUTOMATICALLY",p["activation_holds"])
    def test_plan_block(self):
        o={"source_scope":"fixture","arch":"unknown","python_version":[3,11],"free_bytes":12,"rollback_reserve_bytes":10000,"mem_available_bytes":0,"stop_active":True,"scratch_private":False}
        p=P.plan(o,self.verify());self.assertEqual(p["staging_status"],"BLOCK");self.assertEqual(len(p["staging_holds"]),6)
    def test_status(self):
        self.assertEqual(P.status({"stop_active":True})["status"],"STOPPED")
        self.assertEqual(P.status({"effect_unknown":True})["status"],"UNKNOWN_QUARANTINE")
        self.assertEqual(P.status({"provider_exact_free":False})["status"],"BLOCKED")
        self.assertEqual(P.status({"service_live":True})["status"],"DEGRADED_OR_UNKNOWN")
        r=P.status({k:True for k in ("service_live","receipt_fresh","rights_valid","provider_exact_free","quota_available","billing_current")})
        self.assertEqual(r["status"],"READY_FOR_ADMISSION_ONLY");self.assertEqual(r["availability"],"OBSERVED_AT_TEST_NOT_SLA")
if __name__=="__main__":unittest.main(verbosity=2)
