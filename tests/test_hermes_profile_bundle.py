import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from tools.prepare_hermes_profiles import ROOT,ROLES,build,verify

class ProfileBundleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.output=Path(self.temp.name)/"profiles"
        self.release=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    def tearDown(self):self.temp.cleanup()
    def test_native_roles_exact_sources_and_safe_staging(self):
        m=build(self.release,self.output)
        self.assertEqual(verify(self.output),m)
        self.assertEqual(set(m["roles"]),set(ROLES))
        self.assertNotIn("owner",m["roles"])
        for role in ROLES:
            p=self.output/"profiles"/role
            cfg=json.loads((p/"config.yaml").read_text())
            self.assertFalse(cfg["kanban"]["dispatch_in_gateway"])
            self.assertEqual(cfg["kanban"]["dispatch_profiles"],[])
            self.assertEqual(cfg["fallback_providers"],[])
            self.assertNotIn("model",cfg)
            self.assertIn("delegation",cfg["agent"]["disabled_toolsets"])
            self.assertIn("search",cfg["agent"]["disabled_toolsets"])
            self.assertTrue((p/".no-bundled-skills").is_file())
            self.assertTrue((p/"skills/security/SKILL.md").is_file())
            self.assertTrue((p/"skills/zero-cost/SKILL.md").is_file())
        self.assertFalse(any(p.name in (".env","auth.json","mcp.json") for p in self.output.rglob("*")))
    def test_no_overwrite(self):
        build(self.release,self.output)
        with self.assertRaises(FileExistsError):build(self.release,self.output)
    def test_modified_skill_rejected(self):
        build(self.release,self.output)
        p=self.output/"profiles/qa/skills/testing/SKILL.md"
        p.write_text("changed")
        with self.assertRaisesRegex(ValueError,"FILE_MISMATCH"):verify(self.output)
    def test_extra_credentials_rejected(self):
        build(self.release,self.output)
        (self.output/"profiles/qa/.env").write_text("synthetic marker")
        with self.assertRaisesRegex(ValueError,"TREE_MISMATCH"):verify(self.output)
    def test_manifest_symlink_rejected(self):
        build(self.release,self.output)
        m=self.output/"manifest.json"
        moved=Path(self.temp.name)/"manifest-copy.json"
        m.rename(moved);m.symlink_to(moved)
        with self.assertRaisesRegex(ValueError,"UNSAFE_MANIFEST_FILE"):verify(self.output)
    def test_bad_release_rejected(self):
        with self.assertRaises(ValueError):build("main",self.output)
        self.assertFalse(self.output.exists())
if __name__=="__main__":unittest.main()
