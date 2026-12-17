"""Reproduce the whole M03 offline synthetic round trip without mixing branches.

Input is a private clone already containing the pinned objects, or an exact
flat source assembly whose bytes are checked against the same manifest.
No network, no checkout, no real dossier, no model, no deployed service.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

MANIFEST_SHA = "846c832254db4f33cc0d44a7fcf9020d25513a69a5c1731f4cec956880ed1490"
NAME = "D04-synthetic-readback"
PLAN = "4872af8202d3fc1087c1aaa30dca04946c3be05a3bb7f5efb9ed88b925e362aa"
DELIVERY = "ce5cd449229cfce6b68440746b1ef39cd0d4a3607ee536a1eb0cf14210da60c7"
MAX_FILE = 150_000

DRIVER = '''
import base64,json,sys
from pathlib import Path
from tempfile import TemporaryDirectory
root=Path(sys.argv[1])
sys.path.insert(0,str(root))
name,pin,delivery=sys.argv[2:]
from jarvis.core import canonical,digest
from jarvis.m03_dossier_delivery import Delivery
from tests.test_m06_literal_archive import archived_fixture
from dev.m03.run_delivery_queue_witness import run as exercise_queue
from dev.m05.render_m03_delivery import render
def need(reason, ok):
    if not ok:
        raise ValueError(reason)
with TemporaryDirectory(dir=root) as work:
    private=Path(work)/"private"
    with TemporaryDirectory(dir=root) as directory:
        cap, _, plan, raw = archived_fixture(Path(directory))
        need("plan_pin",digest(raw)==pin)
        written=Delivery(private).run(name,raw,pin,root=cap,mode=plan["mode"])
    need("archive_still_present",not cap.exists())
    raw=canonical(Delivery(private).readback(name,pin,expected_delivery=delivery)).encode("utf-8")
    published=(root/"dev/m03/fixtures/historical-readback.synthetic.json").read_bytes()
    need("same_delivered_bytes",raw==published.rstrip(b"\\n") and written["delivery_sha256"]==delivery)
    witness=exercise_queue(raw,delivery,require_ambiguous_quarantine=True)
    view=render(raw,request=name,attempt=1,plan_pin=pin,delivery_pin=delivery)
    if type(view) is str:
        view=view.encode("utf-8")
    need("renderer_output",type(view) is bytes and b"</html>" in view)
    report=json.loads(raw)["report"]
    receipt=dict(schema="JARVIS-M03-SYNTHETIC-DEMO/1",status="PIPELINE_REPRODUCED_DEV",
                 request_id=name,attempt=1,plan_sha256=pin,delivery_sha256=delivery,
                 manual_report_sha256=report["report_sha256"],queue_witness_sha256=witness["witness_sha256"],
                 sole_queue_receipt=witness["queue_receipts"],native_queue_attempts=witness["queue_attempts"],
                 previous_attempt=witness["ambiguous_attempt"],replayed=witness["replay_worker_verified"],
                 source_removed_before_readback=True,render_html_sha256=digest(view),render_html_bytes=len(view),
                 model_used=False,production_qualified=False,real_documents_read=False,
                 checked_on_ios=False,webkit_executed_by_this_command=False,synthetic_only=True)
    print(canonical(dict(result=receipt,html=base64.b64encode(view).decode("ascii"))))
'''


class Rejection(ValueError):
    pass


def need(ok, code):
    if not ok:
        raise Rejection(code)


def canonical(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def object_digest(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\x00" + raw).hexdigest()


def checked_read(file, *, max_bytes=MAX_FILE):
    fd = os.open(file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_size <= max_bytes, "INPUT_NOT_REGULAR")
        data = stream.read(max_bytes + 1)
    need(0 < len(data) <= max_bytes, "INPUT_SIZE")
    return data


def pinned_manifest():
    data = checked_read(Path(__file__).with_name("full-recipe-pins.json"), max_bytes=32768)
    need(sha(data) == MANIFEST_SHA, "MANIFEST_CHANGED")
    body = json.loads(data)
    need(body["schema"] == "JARVIS-M03-DEV-RECIPE-PINS/1", "MANIFEST_SCHEMA")
    seen = set()
    for entry in body["files"]:
        path = PurePosixPath(entry["path"])
        need(not path.is_absolute() and ".." not in path.parts and str(path) == entry["path"]
             and path.parts[0] in {"jarvis", "dev", "tests"} and path not in seen
             and all(re.fullmatch(r"[a-f0-9]{40}", entry[k]) for k in ("ref", "blob")), "MANIFEST_ITEM")
        seen.add(path)
    return body["files"]


def local_git_blob(repo, entry):
    # No inherited config, custom transport, silent lazy fetch or replacements.
    env = dict(PATH=os.defpath, LANG="C", GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL="/dev/null", GIT_NO_LAZY_FETCH="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(["git","-c","protocol.allow=never","-C",str(repo),
                             "cat-file","blob",entry["ref"]+":"+entry["path"]],
                            check=False,capture_output=True,env=env,timeout=10)
    need(result.returncode == 0, "PINNED_GIT_OBJECT_MISSING")
    return result.stdout


def assembled_blob(directory, entry):
    rel = PurePosixPath(entry["path"])
    target = directory / rel
    need(target.resolve(strict=True).is_relative_to(directory), "INPUT_OUTSIDE_ASSEMBLY")
    return checked_read(target)


def run(*, git_repo=None, assembly=None):
    need((git_repo is None) != (assembly is None), "CHOOSE_INPUT")
    if assembly is not None:
        assembly = Path(assembly).resolve(strict=True)
        need(assembly.is_dir(), "ASSEMBLY_NOT_DIRECTORY")
    # Read and verify all objects before starting any code from the assembly.
    items = {}
    manifest = pinned_manifest()
    for entry in manifest:
        raw = (local_git_blob(git_repo,entry) if assembly is None else assembled_blob(assembly,entry))
        need(0 < len(raw) <= MAX_FILE and object_digest(raw)==entry["blob"], "PINNED_OBJECT_MISMATCH")
        items[entry["path"]] = raw
    with TemporaryDirectory(prefix="jarvis-pinned-dev-recipe-") as directory:
        root = Path(directory)
        for key,data in items.items():
            dest = root / key
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(data)
        proc = subprocess.run([sys.executable,"-I","-B","-S","-c",DRIVER,str(root),NAME,PLAN,DELIVERY],
                              check=False,capture_output=True,cwd=root,timeout=40,
                              env={"PATH":os.defpath,"LANG":"C.UTF-8"})
        need(proc.returncode==0, "PINNED_RECIPE_FAILED")
        packet = json.loads(proc.stdout)
        out=packet["result"]
        html=base64.b64decode(packet["html"],validate=True)
        need(sha(html)==out["render_html_sha256"] and len(html)==out["render_html_bytes"], "OUTPUT_CHANGED")
        ref=json.loads(items["dev/m05/qa/m03_delivery_webkit_receipt.json"])
        metadata=ref["m03_fixture"]
        widths=ref["validation"]
        need(metadata["request"] == out["request_id"] and metadata["attempt"] == out["attempt"]
             and metadata["report_sha256"] == out["manual_report_sha256"]
             and metadata["delivery_sha256"] == out["delivery_sha256"]
             and ref["html_git_blob"] == object_digest(html)
             and widths["positive_webkit_widths"] == widths["positive_200_percent_webkit_widths"] == [320,393,430],
             "HISTORICAL_WEBKIT_REFERENCE_MISMATCH")
        out["previous_macos_webkit_exact_bytes"]=True
        out["previous_macos_webkit_widths"]=widths["positive_webkit_widths"]
        out["previous_macos_webkit_ref_sha256"]=sha(items["dev/m05/qa/m03_delivery_webkit_receipt.json"])
        out["pinned_inputs"]=len(manifest)
        out["input_manifest_sha256"]=MANIFEST_SHA
        return dict(out,recipe_sha256=sha(canonical(out).encode("utf-8"))),html


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--git-repo")
    source.add_argument("--assembly")
    parser.add_argument("--emit-html",action="store_true",help="Print only the generated synthetic preview")
    args=parser.parse_args()
    try:
        report, html=run(git_repo=args.git_repo,assembly=args.assembly)
    except Rejection as exc:
        print(canonical(dict(status="NO_DEMO",reason=str(exc))),file=sys.stderr)
        return 2
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
        print('{"status":"NO_DEMO","reason":"INPUT_OR_RUNTIME_REFUSED"}',file=sys.stderr)
        return 2
    if args.emit_html:
        sys.stdout.buffer.write(html)
    else:
        print(canonical(report))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
