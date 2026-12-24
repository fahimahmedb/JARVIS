#!/usr/bin/env python3
"""No-network public artifact staging fixtures."""
import io,json,os,pathlib,stat,tempfile,unittest,zipfile
import release_stage as S
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.r=pathlib.Path(self.t.name).resolve();self.r.chmod(0o700)
        self.s=self.r/"src";self.s.mkdir(mode=0o700)
        (self.s/"app").mkdir(mode=0o700);(self.s/"app/module.py").write_text("fixture = 1\n")
        (self.s/"data.json").write_text("{}")
        self.pins={n:S.digest((self.s/n).read_bytes()) for n in ("app/module.py","data.json")}
        self.z=self.r/"pkg.zip";self.p=S.build(self.s,self.pins,self.z)
    def args(self,z=None,p=None):
        p=p or self.p;return (z or self.z,p["package_sha256"],p["manifest_sha256"])
    def test_build_verify(self):
        self.assertEqual(S.verify(*self.args())["files"],2)
        b=self.r/"two.zip";self.assertEqual(S.build(self.s,self.pins,b),self.p);self.assertEqual(b.read_bytes(),self.z.read_bytes())
    def test_nested_stage(self):
        p=S.stage(*self.args(),self.r,"new")
        self.assertTrue(p["no_activation"]);self.assertEqual((self.r/"new/app/module.py").read_text(),"fixture = 1\n")
        self.assertEqual((self.r/"new/app/module.py").stat().st_mode&0o777,0o600)
        self.assertEqual(S.parse((self.r/"new"/S.MARKER).read_bytes()),p)
        with self.assertRaises(FileExistsError):S.stage(*self.args(),self.r,"new")
    def test_independent_pins(self):
        with self.assertRaises(S.Block):S.verify(self.z,"","")
    def test_bad_source_pin(self):
        d=dict(self.pins);d["app/module.py"]="0"*64
        with self.assertRaises(S.Block):S.build(self.s,d,self.r/"bad.zip")
        self.assertFalse((self.r/"bad.zip").exists())
    def test_unknown_files_not_collected(self):
        (self.s/"not-in-inventory.txt").write_text("not copied")
        self.assertEqual(S.build(self.s,self.pins,self.r/"three.zip"),self.p)
    def test_tamper(self):
        z=self.r/"tampered.zip";z.write_bytes(self.z.read_bytes()+b"!")
        with self.assertRaises(S.Block):S.stage(*self.args(z),self.r,"bad")
        self.assertFalse((self.r/"bad").exists())
    def test_link_source(self):
        (self.s/"app/link.py").symlink_to(self.s/"data.json")
        with self.assertRaises(S.Block):S.build(self.s,{"app/link.py":self.pins["data.json"]},self.r/"bad.zip")
    def forge(self,n,mode=stat.S_IFREG|0o600):
        z=self.r/"forged.zip"
        with zipfile.ZipFile(self.z) as old,zipfile.ZipFile(z,"w") as new:
            for i in old.infolist():new.writestr(i,old.read(i.filename))
            i=zipfile.ZipInfo(n);i.create_system=3;i.external_attr=mode<<16;new.writestr(i,b"bad")
        p={**self.p,"package_sha256":S.digest(z.read_bytes())};return z,p
    def test_zip_path_traversal(self):
        z,p=self.forge("../outside")
        with self.assertRaises(S.Block):S.stage(*self.args(z,p),self.r,"bad")
        self.assertFalse((self.r/"bad").exists())
    def test_zip_symlink(self):
        z,p=self.forge("link",stat.S_IFLNK|0o600)
        with self.assertRaises(S.Block):S.verify(*self.args(z,p))
    def test_extra_file(self):
        z,p=self.forge("unknown")
        with self.assertRaises(S.Block):S.verify(*self.args(z,p))
    def test_duplicate(self):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore");z,p=self.forge("data.json")
        with self.assertRaises(S.Block):S.verify(*self.args(z,p))
    def test_private_parent(self):
        d=self.r/"shared";d.mkdir(mode=0o755)
        with self.assertRaises(S.Block):S.stage(*self.args(),d,"new")
    def test_bad_dest(self):
        with self.assertRaises(S.Block):S.stage(*self.args(),self.r,"../escape")
    def test_reserved_manifest_directory(self):
        self.assertFalse(S.name_ok(S.MANIFEST+"/member"))
    def test_manifest_path_conflict(self):
        z=self.r/"conflict.zip"
        files={"a":b"a","a/b":b"b"}
        m=S.canon({"schema":"jarvis.release.stage.v1","status":"CANDIDATE_NOT_ACTIVATED",
            "files":{n:{"sha256":S.digest(b),"bytes":len(b)} for n,b in files.items()}})
        with zipfile.ZipFile(z,"w") as archive:
            for n,b in {**files,S.MANIFEST:m}.items():
                i=zipfile.ZipInfo(n);i.create_system=3;i.external_attr=(stat.S_IFREG|0o600)<<16;archive.writestr(i,b)
        with self.assertRaises(S.Block):S.stage(z,S.digest(z.read_bytes()),S.digest(m),self.r,"bad")
        self.assertFalse((self.r/"bad").exists())
    def test_no_reopen_after_verified_snapshot(self):
        from unittest.mock import patch
        original=S.read_fd
        count=[]
        def one(p,*a):
            count.append(p);return original(p,*a)
        with patch.object(S,"read_fd",one):
            S.stage(*self.args(),self.r,"snapshot")
        self.assertEqual(count,[self.z])
if __name__=="__main__":unittest.main(verbosity=2)
