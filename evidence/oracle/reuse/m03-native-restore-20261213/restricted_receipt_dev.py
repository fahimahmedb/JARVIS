"""DEV only: fixed synthetic SSH operation, native argv reuse, no board writes.

No model input, arbitrary command, scheduler, retries, or completion authority.
Not a full Hermes terminal backend. The owner-side task/run gate remains separate.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import types

WITNESS_PIN = "5eb6232bfc0bd30fc25c5f26d07ba22f38d9ac2b"
NATIVE_PIN = "63a79dd164bc4489d7917fffcda5b35a59d155e5"
EXPECTED = "a6bdefaafb29cc187d0c57337f422689132f4f86a488fff994faf5c6bd2b9786"
HOSTS = {"amd01": "10.0.0.201", "amd02": "10.0.0.11"}
ROOT = Path("/var/lib/jarvis-qual/m03-ssh-dev-20261213")
COMMAND = "m03-compare-fixture-v1"


def need(ok, label):
    if not ok:
        raise ValueError(label)


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def unique_object(items):
    result = {}
    for key, value in items:
        need(key not in result, "BLOCK_DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def checked_report(rc, stdout, stderr):
    need(rc == 0 and not stderr.strip(), "BLOCK_SSH_RESULT")
    need(isinstance(stdout, str) and len(stdout.encode()) <= 8192, "BLOCK_REPORT_SIZE")
    report = json.loads(stdout, object_pairs_hook=unique_object)
    need(type(report) is dict and set(report) == {
        "case_sha256", "cases", "cleanup", "execution_authorized", "gid", "pid", "scope", "uid"
    }, "BLOCK_REPORT_FIELDS")
    need(report["scope"] == "SYNTHETIC_COMPARISON_ONLY" and
         report["cleanup"] is True and report["execution_authorized"] is False, "BLOCK_SCOPE")
    need(type(report["uid"]) is int and report["uid"] == 996 and
         type(report["gid"]) is int and report["gid"] == 989 and
         type(report["pid"]) is int and report["pid"] > 0, "BLOCK_WORKER_IDENTITY")
    cases = report["cases"]
    need(type(cases) is list and len(cases) == 3 and
         all(type(c) is dict and c.get("resume_authorized") is False for c in cases), "BLOCK_CASES")
    digest = hashlib.sha256(canonical(cases)).hexdigest()
    need(report["case_sha256"] == digest == EXPECTED, "BLOCK_CASE_BYTES")
    # Positive proof of this exact comparison only; never permission or task completion.
    return {"case_sha256": digest, "remote_pid": report["pid"],
            "comparison_verified": True, "execution_authorized": False,
            "resume_authorized": False}


def argv_for(alias, witness_source, native_source):
    need(alias in HOSTS, "BLOCK_TARGET")
    need(blob(witness_source.encode()) == WITNESS_PIN and
         blob(native_source.encode()) == NATIVE_PIN, "BLOCK_SOURCE_PIN")
    witness = types.ModuleType("pinned_m03_ssh_argv_dev")
    exec(compile(witness_source, "pinned-ssh-argv-dev", "exec"), witness.__dict__)
    native = witness.native_method(native_source)
    class Binding:
        user = "jarvis-m03-worker"
        host = HOSTS[alias]
        def _control_socket_for(self, send_env):
            return "/nonexistent/m03-dev-no-mux.sock"
        def _target_flags(self, port_flag):
            return ["-i", str(ROOT / "id_ed25519")]
    argv = witness.candidate(lambda _fixture: native(Binding()))
    need(argv[-1] == "jarvis-m03-worker@" + HOSTS[alias], "BLOCK_NATIVE_TARGET")
    argv[0] = "/usr/bin/ssh"
    argv[1:1] = [
        "-o", "UserKnownHostsFile=" + str(ROOT / "known_hosts"),
        "-o", "GlobalKnownHostsFile=/dev/null",
        "-o", "HostKeyAlgorithms=ssh-ed25519",
        "-o", "PasswordAuthentication=no",
        "-o", "KbdInteractiveAuthentication=no",
        "-o", "NumberOfPasswordPrompts=0",
        "-o", "ConnectTimeout=5",
        "-o", "ConnectionAttempts=1",
        "-o", "RequestTTY=no",
    ]
    return argv


def verify_effective(argv):
    result = subprocess.run([argv[0], "-G", *argv[1:]], capture_output=True,
                            text=True, timeout=5, check=True)
    config = dict(line.split(" ", 1) for line in result.stdout.splitlines() if " " in line)
    for name in ("controlmaster", "forwardagent", "forwardx11", "permitlocalcommand",
                 "updatehostkeys", "passwordauthentication", "kbdinteractiveauthentication"):
        need(config.get(name) in ("no", "false", "none", "0"), "BLOCK_SSH_OPTION_" + name)
    for name in ("batchmode", "stricthostkeychecking", "identitiesonly", "clearallforwardings"):
        need(config.get(name) in ("yes", "true", "1"), "BLOCK_SSH_OPTION_" + name)
    need(config.get("identityagent") == "none" and not config.get("sendenv") and
         config.get("userknownhostsfile") == str(ROOT / "known_hosts") and
         config.get("hostkeyalgorithms") == "ssh-ed25519", "BLOCK_SSH_TRUST_OR_ENV")


def selftest(witness_source, native_source):
    cases = [
        {"exit":0,"issues":[],"reconcile_task_ids":[],"resume_authorized":False,
         "runs":1,"scenario":"clean","tasks":4,"verdict":"CLEAR_COMPARISON_ONLY"},
        {"exit":2,"issues":[],"reconcile_task_ids":["new"],"resume_authorized":False,
         "runs":2,"scenario":"interrupted","tasks":4,"verdict":"BLOCK"},
        {"exit":2,"issues":["ATTACHMENT_BYTES_CHANGED:1"],"reconcile_task_ids":[],
         "resume_authorized":False,"runs":1,"scenario":"tampered","tasks":4,"verdict":"BLOCK"}
    ]
    report = dict(case_sha256=EXPECTED, cases=cases, cleanup=True, execution_authorized=False,
                  gid=989, pid=123, scope="SYNTHETIC_COMPARISON_ONLY", uid=996)
    raw = canonical(report).decode()
    need(checked_report(0, raw, "")["comparison_verified"], "NOMINAL")
    print("PASS_NOMINAL_REPORT", flush=True)
    variants = [
        ("nonzero", 64, raw, ""),
        ("stderr", 0, raw, "synthetic warning"),
        ("wrong_uid", 0, canonical({**report, "uid": 1001}).decode(), ""),
        ("wrong_scope", 0, canonical({**report, "scope":"OTHER"}).decode(), ""),
        ("false_authority", 0, canonical({**report, "execution_authorized":True}).decode(), ""),
        ("unclean", 0, canonical({**report, "cleanup":False}).decode(), ""),
        ("bool_pid", 0, canonical({**report, "pid":True}).decode(), ""),
        ("extra_field", 0, canonical({**report, "task_id":"untrusted"}).decode(), ""),
        ("duplicate", 0, '{"uid":996,' + raw[1:], ""),
        ("altered_case", 0, canonical({**report, "cases":[{**cases[0],"tasks":5},*cases[1:]]}).decode(), ""),
        ("altered_digest", 0, canonical({**report,"case_sha256":"0"*64}).decode(), ""),
        ("oversize", 0, raw + " "*8193, ""),
        ("malformed", 0, "{", ""),
    ]
    for label, rc, out, err in variants:
        try:
            checked_report(rc, out, err)
        except (ValueError, TypeError):
            print("REFUSED", label, flush=True)
        else:
            raise AssertionError("ACCEPTED_INVALID_" + label)
    for alias in HOSTS:
        verify_effective(argv_for(alias, witness_source, native_source))
        print("PASS_EFFECTIVE_SSH_CONFIG", alias, flush=True)
    for label, args in (
        ("target", ("unadmitted", witness_source, native_source)),
        ("pin", ("amd01", witness_source+"\n", native_source)),
    ):
        try:
            argv_for(*args)
        except ValueError:
            print("REFUSED", label, flush=True)
        else:
            raise AssertionError("ACCEPTED_INVALID_" + label)
    print("PASS_SCOPE_M03_RESTRICTED_RECEIPT_COMPONENT_18_OF_18", flush=True)


def live(witness_source, native_source):
    need(os.getuid() == 994 and os.getgid() == 987, "BLOCK_SOURCE_IDENTITY")
    # No generic SSHEnvironment initialization: its probe and shell are not admitted.
    for alias in HOSTS:
        argv = argv_for(alias, witness_source, native_source)
        verify_effective(argv)
        result = subprocess.run(argv + [COMMAND], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=35)
        proof = checked_report(result.returncode, result.stdout, result.stderr)
        print(json.dumps({"target":alias, **proof}, sort_keys=True), flush=True)
    print("PASS_SCOPE_M03_NATIVE_ARGV_RESTRICTED_SSH_REPORT_2_OF_2", flush=True)


if __name__ == "__main__":
    sources = json.load(sys.stdin)
    mode = sys.argv[1:] 
    if mode == ["--selftest"]:
        selftest(*sources)
    elif mode == ["--live"]:
        live(*sources)
    else:
        raise SystemExit("BLOCK_MODE")
