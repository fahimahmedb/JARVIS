import contextlib
import io
import json
import unittest
from unittest.mock import Mock,patch
from jarvis.core import Refusal
from jarvis.pilot import AuditedLocalBackend

class OracleAdapterTests(unittest.TestCase):
    def test_trace_valid_proposal(self):
        backend=Mock()
        backend.model="gpt-oss-10.2b-q4-k-m"
        task="a"*64
        backend.propose.return_value={"decision":"SELECT","task_id":task}
        candidates=[{"task_id":task,"label":"synthetic"}]
        out=io.StringIO()
        with contextlib.redirect_stderr(out):
            self.assertEqual(AuditedLocalBackend(backend).propose(candidates),backend.propose.return_value)
        backend.propose.assert_called_once_with(candidates)
        trace=json.loads(out.getvalue().removeprefix("REAL_MODEL_TRACE "))
        self.assertEqual(trace["status"],"VALID_PROPOSAL")
        self.assertEqual(trace["candidate_ids"],[task])
        self.assertNotIn("synthetic",out.getvalue())
    def test_refusal_propagates_no_fallback(self):
        backend=Mock()
        backend.model="gpt-oss-10.2b-q4-k-m"
        backend.propose.side_effect=Refusal("MODEL_UNAVAILABLE")
        out=io.StringIO()
        with contextlib.redirect_stderr(out),self.assertRaisesRegex(Refusal,"MODEL_UNAVAILABLE"):
            AuditedLocalBackend(backend).propose([{"task_id":"a"*64,"label":"fixture"}])
        self.assertEqual(json.loads(out.getvalue().removeprefix("REAL_MODEL_TRACE "))["status"],"REFUSED")
    def test_cli_partial_config_refused(self):
        from jarvis import pilot
        for options in (["--local-model","m"],["--model-port","1234"]):
            with patch.object(pilot,"Workspace"),patch.object(pilot.sys,"argv",["pilot","--workspace","synthetic-test","run",*options]),contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(pilot.main(),2)
