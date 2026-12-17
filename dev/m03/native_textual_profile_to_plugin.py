"""M03: carry one real textual DEV wake into the exact M05/Hermes plugin test."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
M05_ROOT=ROOT/"dev/m05/lease-readback"
sys.path[:0]=[str(ROOT),str(M05_ROOT)]
from tests.test_m03_authorized_textual_profile import NativeTextualSelectionTest, run
from jarvis.model import strict_json

M03="7663408aa4e011efa1aab95f09d136c6304c309c"
M04="08717c5e5558ee6e04aaedb6feb5332166ecd867"
M05="b1272694264c8e0446faff55df63386561e310a9"
PINS={
    "jarvis/authorized_advice_wake.py":"74c83c37ef19743be2af7b430e23d345bc93aadc",
    "jarvis/core.py":"7f5aa278268eb3a60720dbdedd2e8add80f33d27",
    "jarvis/authorized_documents.py":"bb0c6790e9edad415f6439193249377a843ec62b",
    "dev/m04/textual_evidence_cards.py":"48308d1e0702d7c2b51432cf8fb26410e976111d",
    "dev/m04/bound_tool_advice.py":"1ac677855c21a9964d125043e95f46dddc3dff9b",
    "dev/m04/l06_tool_advice.py":"fbbf895f0e6c4ac0717c21c1e24110232dbe5b81",
    "tests/test_m03_authorized_textual_profile.py":"ffff743e870bbe2b869bf18310cd3b621f8215c7",
    "tests/test_m03_authorized_advice_wake.py":"0b3b9f7c27321c61862962db7ea5ce1b8a74d7cd",
    "dev/m05/lease-readback/test_native_decision_plugin.py":"368230c09f3538e2007eeca46eace6243d2ff0cc",
    "dev/m05/lease-readback/native_decision_router.py":"da9824181a9a1f9c1d39cdbb5da7ef6294fe60b0",
    "dev/m05/lease-readback/test_native_browser_http.py":"60eb636dcff0ee44c0cf2a5384a9ba64dfafb43b",
    "dev/m05/lease-readback/test_authorized_advice_view.py":"e51f29ce5b6ffa32e9d2ab8a1d56583e581cd4b9",
    "dev/m05/lease-readback/native_release.py":"7391cf7524bcc5673ae7c872ad5de986731ed77b",
    "dev/m05/lease-readback/render_lease_document_check.py":"8ff935533b812126f385af8a8791a05dd5d41959",
    "dev/m05/lease-readback/native_browser_bridge.py":"8038a8b668fa9b5c5f1e1fdb757b0300d9bbef94",
    "dev/m05/lease-readback/private_trial_window.py":"87988655b50ce1d689c7282e75ccb267ce007e23",
    "dev/m05/lease-readback/native_browser_response.py":"50f1555a46b92ba91a7a761bee238c9a2abeb50e",
    "dev/m05/lease-readback/documentary_advice_view.py":"454c55f46cdcdd671939d660b6cd8227a31d79b4",
    "dev/m05/mobile_readback_response.py":"fc3a808858284451b6722cd4bb9427c0da970799",
}


def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()


def proof(hermes):
    for name,pin in PINS.items():
        assert git_blob((ROOT/name).read_bytes())==pin,name
    script=M05_ROOT/"test_native_decision_plugin.py"
    spec=importlib.util.spec_from_file_location("m03_exact_m05_plugin",script)
    plugin=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=plugin
    spec.loader.exec_module(plugin)
    plugin.inspect_checkout(hermes)
    original_run_path=runpy.run_path
    m05_fixture=M05_ROOT/"test_authorized_advice_view.py"
    with tempfile.TemporaryDirectory(prefix="m03-profile-plugin-") as directory:
        root=Path(directory).resolve()
        t=NativeTextualSelectionTest()
        t.root=root
        subject,state,wire,pin=t.prepare("source-fixture")
        worker=run(subject,"wake",pin)
        assert worker.returncode==0,worker.stderr.decode(errors="replace")
        native=strict_json(worker.stdout)
        assert native["companion"]==["PRIVATE_COMPANION_CHECKPOINTED"]
        assert native["read_wire_absent"] and native["verified_source_reads"]==7
        status,attempts,leases,receipts=t.snapshot(subject)
        assert status=="DONE_VERIFIED" and attempts==leases==len(receipts)==1
        exact_receipt=strict_json(receipts[0]["evidence"])["receipt_sha256"]
        shutil.rmtree(state["checkout"])
        before=(subject/"native.db").read_bytes()
        expected={}

        def compose(path,*args,**kwargs):
            fixture_data=original_run_path(path,*args,**kwargs)
            if Path(path).resolve()!=m05_fixture:
                return fixture_data
            def signed_fixture(_,setup,_scenario):
                fixture_obj=fixture_data["Example"](subject,setup,"textual",signed_wire=wire)
                assert fixture_obj.original.receipt_sha256==exact_receipt
                frame=fixture_obj.serve()
                assert b"git.source" in frame and b"#avis-justification-2" in frame
                assert "Un résultat positif".encode() in frame and "Un résultat négatif".encode() in frame
                assert exact_receipt.encode() not in frame and wire not in frame
                expected.update(frame_sha256=hashlib.sha256(frame).hexdigest(),body_bytes=len(frame))
                # Reuse the exact plugin assertions. Its fixture reference must
                # now be the direct readback of *this* signed receipt, not the
                # rendered body captured from the plugin under test.
                plugin.PREVIOUS_BODIES={**plugin.PREVIOUS_BODIES,"nominal":git_blob(frame)}
                return fixture_obj
            return {**fixture_data,"Example":signed_fixture,"demo":lambda *_:
                       (subject/"native.db",subject/"fixtures",state)}
        with patch.object(runpy,"run_path",side_effect=compose):
            flags=plugin.run(root,hermes)
        assert flags.pop("same_verified_nominal_bytes") and flags["sqlite_unchanged"]
        assert flags["consent_withdrawn_after_prepare_returns_neutral"] and flags["refuses_anonymous"]
        assert flags["plugin_not_imported_without_profile_consent"] and flags["native_hot_mount_after_consent"]
        assert t.snapshot(subject)==(status,attempts,leases,receipts)
        assert (subject/"native.db").read_bytes()==before
        assert not (subject/"read-wire").exists()
        output={"scope":"DEV_SYNTHETIC_L06_TEXTUAL_PROFILE_TO_NATIVE_HERMES_PLUGIN",
           "m03":M03,"m04":M04,"m05":M05,"lease_count":leases,"attempts":attempts,
           "receipt_sha256":exact_receipt,"source_removed_before_sending":True,
           "real_native_wake":native,"source_profile":{"selected_from_trusted_config":True,"marker_free":True},
           "same_authenticated_frame_as_direct_signed_readback":True,
           "synthetic_decision_contains_both_textual_test_results":True,
           "frame":expected,"plugin":flags,"official_device_test_subject_changed":False}
    assert not root.exists()
    return output


if __name__=="__main__":
    assert sys.flags.optimize==0 and len(sys.argv)==2
    print(json.dumps(proof(Path(sys.argv[1]).resolve(strict=True)),sort_keys=True,indent=2))

