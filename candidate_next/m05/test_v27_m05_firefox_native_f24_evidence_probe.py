import sys, pathlib, unittest, types
from unittest.mock import patch, MagicMock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m05_firefox_native_f24_evidence_probe import (
    probe_firefox_native_f24, chat_py_caller, ProbeReceipt, ChatPyIntegrationError)

NATIVE_F24_UA = "Mozilla/5.0 (Windows NT 6.1; Win64; x64; rv:24.0) Gecko/20100101 Firefox/24.0"
SYNTHETIC_UA = "Mozilla/5.0 (Windows NT 6.1) Firefox/24.0"
PRE_F24_UA = "Mozilla/5.0 (Windows NT 5.1; rv:12.0) Gecko/20100101 Firefox/12.0"
SAFARI_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.0 Safari/605.1.15"
IPHONE_FF_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) Gecko/20100101 Firefox/24.0"
MALFORMED_UA = "Mozilla/5.0 Gecko/20100101 Firefox/abc"


def _mock_chat(mod_attr="record_conversation_turn"):
    m = MagicMock()
    mod = types.ModuleType("deploy.conversation.chat")
    setattr(mod, mod_attr, m if mod_attr != "__non_callable__" else "bad")
    return m, {"deploy": types.ModuleType("deploy"),
               "deploy.conversation": types.ModuleType("deploy.conversation"),
               "deploy.conversation.chat": mod}


class TestNativeEvidence(unittest.TestCase):
    def test_native_f24(self):
        r = probe_firefox_native_f24(NATIVE_F24_UA)
        self.assertTrue(r.native_f24_marker); self.assertEqual(r.verdict, "NATIVE_F24_CONFIRMED")

    def test_digest_sha256(self):
        self.assertEqual(len(probe_firefox_native_f24(NATIVE_F24_UA).evidence_digest), 64)

    def test_boundary_24(self):
        self.assertTrue(probe_firefox_native_f24("Mozilla/5.0 Gecko/20100101 Firefox/24.0").native_f24_marker)

    def test_boundary_23(self):
        self.assertEqual(probe_firefox_native_f24("Mozilla/5.0 Gecko/20100101 Firefox/23.0").verdict, "FIREFOX_PRE_F24")


class TestNegative(unittest.TestCase):
    def test_synthetic_fails_closed(self):
        r = probe_firefox_native_f24(SYNTHETIC_UA)
        self.assertFalse(r.native_f24_marker); self.assertEqual(r.verdict, "SYNTHETIC_FIREFOX_NO_GECKO")

    def test_no_safari_claim_from_firefox(self):
        r = probe_firefox_native_f24(NATIVE_F24_UA)
        self.assertFalse(r.claims_safari); self.assertFalse(r.claims_iphone)

    def test_firefox_on_iphone_no_claim(self):
        r = probe_firefox_native_f24(IPHONE_FF_UA)
        self.assertFalse(r.claims_iphone); self.assertFalse(r.claims_safari)

    def test_malformed_version(self):
        r = probe_firefox_native_f24(MALFORMED_UA)
        self.assertEqual(r.verdict, "MALFORMED_FIREFOX_VERSION"); self.assertIsNone(r.firefox_major_version)

    def test_real_safari_claims(self):
        self.assertTrue(probe_firefox_native_f24(SAFARI_UA).claims_safari)

    def test_invalid_input(self):
        r = probe_firefox_native_f24(None)
        self.assertEqual(r.verdict, "FAIL_INVALID_INPUT")


class TestIntegration(unittest.TestCase):
    def test_unavailable_reports_status(self):
        d = chat_py_caller(NATIVE_F24_UA)
        self.assertEqual(d["integration_status"], "MODULE_UNAVAILABLE")

    def test_records_when_chat_present(self):
        mock_fn, mods = _mock_chat()
        with patch.dict(sys.modules, mods):
            d = chat_py_caller(NATIVE_F24_UA)
        mock_fn.assert_called_once_with("firefox_native_f24_probe", d)
        self.assertEqual(d["integration_status"], "RECORDED")

    def test_bad_signature_raises(self):
        mod = types.ModuleType("deploy.conversation.chat")
        mod.record_conversation_turn = lambda x: None
        mods = {"deploy": types.ModuleType("deploy"),
                "deploy.conversation": types.ModuleType("deploy.conversation"),
                "deploy.conversation.chat": mod}
        with patch.dict(sys.modules, mods):
            with self.assertRaises(ChatPyIntegrationError):
                chat_py_caller(NATIVE_F24_UA)

    def test_non_callable_raises(self):
        mod = types.ModuleType("deploy.conversation.chat")
        mod.record_conversation_turn = "not_callable"
        mods = {"deploy": types.ModuleType("deploy"),
                "deploy.conversation": types.ModuleType("deploy.conversation"),
                "deploy.conversation.chat": mod}
        with patch.dict(sys.modules, mods):
            with self.assertRaises(ChatPyIntegrationError):
                chat_py_caller(NATIVE_F24_UA)

    def test_receipt_stored_has_digest(self):
        mock_fn, mods = _mock_chat()
        with patch.dict(sys.modules, mods):
            chat_py_caller(SYNTHETIC_UA)
        stored = mock_fn.call_args[0][1]
        self.assertEqual(len(stored["digest"]), 64)
        self.assertFalse(stored["native_f24"])


if __name__ == "__main__":
    unittest.main()
