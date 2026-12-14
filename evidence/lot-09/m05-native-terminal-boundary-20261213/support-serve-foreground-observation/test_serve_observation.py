import copy
import json
import os
import sys
import unittest
from serve_observation import inspect_serve_json

HOST = "fixture.example.ts.net"
SOCK = "/run/jarvis-test/fixture.sock"
SID = "synthetic-session"


def active():
    return {"Foreground": {SID: {"TCP": {"443": {"HTTPS": True}},
            "Web": {HOST + ":443": {"Handlers": {"/": {"Proxy": "unix:" + SOCK}}}}}}}


def verdict(obj, **kw):
    opts = dict(returncode=0, hostname=HOST, socket_path=SOCK, session_id=SID)
    opts.update(kw)
    raw = obj if type(obj) is bytes else json.dumps(obj).encode()
    return inspect_serve_json(raw, **opts)


class TestServeObservation(unittest.TestCase):
    def test_closed_representations(self):
        for value in (None, {}, {"TCP": {}, "Foreground": {}, "AllowFunnel": {}}):
            self.assertEqual(verdict(value), "CONFIG_EMPTY_ONLY")

    def test_exact_foreground_not_closed(self):
        self.assertEqual(verdict(active()), "CONFIG_EXPECTED_FOREGROUND_ONLY")
        self.assertEqual(verdict(active(), session_id=None), "CONFIG_EXPECTED_FOREGROUND_ONLY")

    def test_top_level_only_check_misses_foreground(self):
        x = active()
        self.assertFalse(any(x.get(k) for k in ("TCP", "Web", "Services", "AllowFunnel")))
        self.assertNotEqual(verdict(x), "CONFIG_EMPTY_ONLY")

    def test_background_or_second_session(self):
        x = active(); x["TCP"] = {"443": {"HTTPS": True}}
        self.assertEqual(verdict(x), "UNEXPECTED_CONFIG")
        x = active(); x["Foreground"]["other"] = copy.deepcopy(x["Foreground"][SID])
        self.assertEqual(verdict(x), "UNEXPECTED_CONFIG")

    def test_funnel_and_nested_service_refused(self):
        for key, value in (("AllowFunnel", {HOST + ":443": True}),
                           ("Services", {"svc:other": {"Tun": True}}),
                           ("Foreground", {"other": {}})):
            x = active(); x["Foreground"][SID][key] = value
            self.assertEqual(verdict(x), "UNEXPECTED_CONFIG")
        x = active(); x["AllowFunnel"] = {HOST + ":443": True}
        self.assertEqual(verdict(x), "UNEXPECTED_CONFIG")

    def test_wrong_session_and_socket(self):
        self.assertEqual(verdict(active(), session_id="old"), "UNEXPECTED_CONFIG")
        self.assertEqual(verdict(active(), socket_path="/run/other.sock"), "UNEXPECTED_CONFIG")
        self.assertEqual(verdict(active(), hostname="other.example.ts.net"), "UNEXPECTED_CONFIG")

    def test_extra_mount_and_app_caps(self):
        for key, value in (("Path", "/tmp/private"), ("AcceptAppCaps", ["x"]),
                           ("Redirect", "https://example.invalid")):
            x = active(); x["Foreground"][SID]["Web"][HOST + ":443"]["Handlers"]["/"][key] = value
            self.assertEqual(verdict(x), "UNEXPECTED_CONFIG")
        x = active(); x["Foreground"][SID]["Web"][HOST + ":443"]["Handlers"]["/extra"] = {"Text": "x"}
        self.assertEqual(verdict(x), "UNEXPECTED_CONFIG")

    def test_https_bool_not_int(self):
        x = active(); x["Foreground"][SID]["TCP"]["443"]["HTTPS"] = 1
        self.assertEqual(verdict(x), "UNEXPECTED_CONFIG")

    def test_malformed_and_command_error(self):
        for raw in (b'', b'No serve config', b'{"Foreground":{},"Foreground":{}}',
                    b'{"TCP":null}', b'{"NewField":{}}', b'{"TCP":NaN}', b'[]'):
            self.assertEqual(verdict(raw), "UNKNOWN")
        self.assertEqual(verdict({}, returncode=1), "UNKNOWN")
        self.assertEqual(verdict({}, returncode=False), "UNKNOWN")

    def test_no_identifier_in_verdict(self):
        x = active(); x["Foreground"][SID]["Web"][HOST + ":443"]["Handlers"]["/"]["Proxy"] = "unix:/secret/path"
        out = verdict(x)
        self.assertEqual(out, "UNEXPECTED_CONFIG")
        for sensitive in (HOST, SOCK, SID, "secret"):
            self.assertNotIn(sensitive, out)


if __name__ == "__main__":
    print("PRIMARY", os.getpid(), sys.version.split()[0], flush=True)
    unittest.main(verbosity=2)
