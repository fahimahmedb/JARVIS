"""Two-process custody rehearsal for pinned JARVIS DEV dependencies.

Run with python3 -I -S -B, adding only this pinned composition as the root
on sys.path, or use python3 -S -B -m dev.m06.dependency_roundtrip. No input
paths, credentials, actual service, scheduler or restored task.
"""
from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

from dev.m06.check_dependency_history import exercise
from dev.m06.dependency_history import compare_dependency_history
from jarvis.core import Store, canonical, digest
from jarvis.m06_review import ReviewError
from jarvis.memory import HEX64
from jarvis.model import strict_json


ROOT = Path(__file__).resolve().parents[2]
CASES = ("complete", "below", "unknown", "ignored_policy")
LIMIT = 384 * 1024
BOOT = """import os,sys
def guard(event,args):
    if event.startswith("socket."):
        raise RuntimeError("local fixture only")
    if event=="subprocess.Popen" and os.path.basename(args[0])!="git":
        raise RuntimeError("only local Git")
sys.addaudithook(guard)
sys.path.insert(0,sys.argv.pop(1))
from dev.m06.dependency_roundtrip import worker
worker()
"""
KEYS = {"case", "producer", "plan", "target", "outside", "retained"}


def require(ok, code):
    if not ok:
        raise ReviewError(code)


def as_text(raw):
    return base64.b64encode(raw).decode("ascii")


def as_bytes(raw):
    require(type(raw) is str and len(raw) <= LIMIT, "M06_TRANSFER_PACKET_LIMIT")
    return base64.b64decode(raw, validate=True)


def packet(case, bundle):
    retained = {}
    for key, evidence in bundle["gathered"].items():
        retained[key] = dict(
            sources={p: as_text(data) for p, data in evidence["sources"].items()},
            **{p: as_text(evidence[p]) for p in ("brief", "consultation", "brief_html")})
    data = dict(case=case, producer=os.getpid(), plan=as_text(bundle["raw"]),
                target=bundle["target"], outside=bundle["outside"], retained=retained)
    return canonical(data).encode()


def read_custody(path, expect):
    require(type(expect) is str and HEX64.fullmatch(expect), "M06_TRANSFER_EXTERNAL_PIN")
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= LIMIT, "M06_TRANSFER_NOT_REGULAR")
        raw = stream.read(LIMIT + 1)
    require(len(raw) <= LIMIT and digest(raw) == expect, "M06_TRANSFER_PIN_CHANGED")
    body = strict_json(raw.decode())
    require(type(body) is dict and body.keys() == KEYS and canonical(body).encode() == raw,
            "M06_TRANSFER_FORMAT")
    return body


def compare(case, expected_pin):
    saved = Path("custody") / (case + ".json")
    body = read_custody(saved, expected_pin)
    require(body["case"] == case and type(body["producer"]) is int
            and body["producer"] != os.getpid(), "M06_TRANSFER_WRONG_PROCESS")
    data = {}
    for tid, bundle in body["retained"].items():
        require(bundle.keys() == {"sources", "brief", "consultation", "brief_html"},
                "M06_TRANSFER_ARTIFACTS")
        data[tid] = dict(sources={p: as_bytes(s) for p, s in bundle["sources"].items()},
                         **{p: as_bytes(bundle[p]) for p in ("brief", "consultation", "brief_html")})

    def observed(project, task_id):
        # The rehearsal's controller envelope comes from the original process;
        # its permission fields are simulated, not authenticated production.
        require((project, task_id) == ("alpha", body["target"]), "M06_TRANSFER_SCOPE")
        return read_custody(saved, expected_pin)["outside"]

    with Store(Path("copies") / (case + ".sqlite"), Path("no-origin-cache")) as copy:
        checked = compare_dependency_history(copy, project="alpha", task_id=body["target"],
                                             frozen_policy=as_bytes(body["plan"]),
                                             expected_policy_sha256=body["outside"]["policy_sha256"],
                                             current=observed, retained=data)
    return dict(case=case, producer=body["producer"], verifier=os.getpid(), verdict=checked)


def worker():
    require(len(sys.argv) == 3 and sys.argv[2] in CASES, "M06_TRANSFER_FIXED_CASE")
    phase, case = sys.argv[1:]
    require(phase in ("assemble", "compare"), "M06_TRANSFER_PHASE")
    try:
        if phase == "assemble":
            payload = packet(case, exercise(Path("copies"), case))
            require(0 < len(payload) <= LIMIT, "M06_TRANSFER_PACKET_LIMIT")
        else:
            pin = sys.stdin.buffer.read(66).decode("ascii").strip()
            payload = canonical(compare(case, pin)).encode()
        sys.stdout.buffer.write(payload + b"\n")
    except ReviewError as exc:
        # Machine-readable refusal only, not the contents of the transfer.
        print(canonical(dict(status="REFUSED", reason=str(exc))))
        sys.exit(2)


def call(here, phase, case, *, pin=b"", expected=0):
    env = dict(PATH=os.defpath, LANG="C", LC_ALL="C", HOME=here, TMPDIR=here,
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
               GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")
    p = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", BOOT, str(ROOT), phase, case],
                       cwd=here, input=pin, capture_output=True, check=False, env=env, timeout=60)
    require(p.returncode == expected and not p.stderr and 0 < len(p.stdout) <= LIMIT + 1,
            "M06_TRANSFER_WORKER_STATUS")
    return p.stdout.rstrip(b"\n")


def hash_file(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def run():
    results = []
    with tempfile.TemporaryDirectory(prefix="m06-dependent-roundtrip-") as work:
        root = Path(work)
        (root / "copies").mkdir(mode=0o700)
        (root / "custody").mkdir(mode=0o700)
        for case in CASES:
            raw = call(work, "assemble", case)  # Returns only after the producer exits.
            candidate = root / "custody" / (case + ".json")
            copy = root / "copies" / (case + ".sqlite")
            snapshot = hash_file(copy)
            pin = digest(raw).encode() + b"\n"
            with candidate.open("xb") as f:
                f.write(raw)
            status = 2 if case == "ignored_policy" else 0
            verdict = strict_json(call(work, "compare", case, pin=pin, expected=status).decode())
            require(hash_file(copy) == snapshot and candidate.read_bytes() == raw,
                    "M06_TRANSFER_COPY_CHANGED")
            if status:
                require(verdict == dict(reason="M06_HISTORY_ORDER", status="REFUSED"),
                        "M06_TRANSFER_EXPECTED_ORDER_REFUSAL")
                results.append(dict(case=case, **verdict))
            else:
                report = verdict["verdict"]
                require(verdict["case"] == case and verdict["producer"] != verdict["verifier"]
                        and report["authority_granted"] is report["resume_allowed"]
                        is report["admission_allowed"] is report["replay_allowed"] is False,
                        "M06_TRANSFER_UNEXPECTED")
                actual = ("DEV_RETAINED_PREREQUISITE_HISTORY_MATCH" if case == "complete"
                          else "DEV_WITHHELD_WITHOUT_ADMISSION")
                require(report["status"] == actual, "M06_TRANSFER_EXPECTED_OUTCOME")
                results.append(dict(case=case, **report))
            if case == "complete":
                bad = strict_json(call(work, "compare", case, pin=b"f"*64+b"\n", expected=2).decode())
                require(bad == dict(status="REFUSED", reason="M06_TRANSFER_PIN_CHANGED"),
                        "M06_TRANSFER_EXPECTED_PIN_REFUSAL")
                results.append(dict(case="different_custody_pin", **bad))
    require(not root.exists(), "M06_TRANSFER_TEMP_REMAINS")
    return dict(producer_and_verifier="SEPARATE_PROCESSES",
                copy_and_custody="SYNTHETIC_ISOLATED_TEMPORARY_DIRECTORIES",
                original_git_cache="DISCARDED_BEFORE_REVIEW",
                copy_unchanged=True, results=results, model_calls=0)


if __name__ == "__main__":
    require(not sys.argv[1:], "M06_TRANSFER_NO_EXTERNAL_INPUT")
    print(canonical(run()))
