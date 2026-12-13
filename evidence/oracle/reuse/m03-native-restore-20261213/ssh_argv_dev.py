"""DEV only: compare pinned native SSH argv with a strict, no-network candidate.
No remote connection, key access, runtime import, scheduler or production change.
"""
import ast
import hashlib
import pathlib
import subprocess
import sys
import tempfile
from typing import Iterable

PIN = "63a79dd164bc4489d7917fffcda5b35a59d155e5"


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def native_method(source):
    tree = ast.parse(source)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "SSHEnvironment")
    fn = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "_build_ssh_command")
    module = ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[]))
    scope = {"Iterable": Iterable, "_SSH_MULTIPLEX": True}
    exec(compile(module, "pinned-ssh-method", "exec"), scope)
    return scope["_build_ssh_command"]


class Fixture:
    user = "synthetic-worker"
    host = "worker.invalid"
    def _control_socket_for(self, send_env):
        return "/tmp/jarvis-synthetic-unused.sock"
    def _target_flags(self, port_flag):
        return []


def candidate(native, extra_args=None, send_env=()):
    # This is a candidate for the native method's DEV scope, not a second transport.
    # Refuse arbitrary extra options and env transfers. No implicit ssh config,
    # forwarding, agent or persistent connection; real host/key admission is separate.
    if extra_args or tuple(send_env):
        raise ValueError("BLOCK_UNADMITTED_SSH_OPTIONS_OR_ENV")
    argv = native(Fixture())
    prefix = ["ssh", "-F", "/dev/null", "-o", "ControlMaster=no", "-o", "ControlPath=none",
              "-o", "ControlPersist=no", "-o", "StrictHostKeyChecking=yes",
              "-o", "ForwardAgent=no", "-o", "ForwardX11=no", "-o", "ClearAllForwardings=yes",
              "-o", "PermitLocalCommand=no", "-o", "UpdateHostKeys=no", "-o", "IdentityAgent=none",
              "-o", "IdentitiesOnly=yes"]
    denied = {"controlpath", "controlmaster", "controlpersist", "stricthostkeychecking"}
    kept = []
    pos = 1
    while pos < len(argv):
        if argv[pos] == "-o":
            option = argv[pos + 1]
            if option.partition("=")[0].lower() not in denied:
                kept.extend(argv[pos:pos + 2])
            pos += 2
        else:
            kept.append(argv[pos])
            pos += 1
    return prefix + kept


def effective(argv):
    result = subprocess.run(["/usr/bin/ssh", "-G", *argv[1:]], capture_output=True, text=True, timeout=5)
    if result.returncode:
        raise RuntimeError("SSH_CONFIG_PARSE_FAILED " + result.stderr[:200])
    return dict(line.split(" ", 1) for line in result.stdout.splitlines() if " " in line)


def on(value):
    return value in ("yes", "true", "1")


def off(value):
    return value in ("no", "false", "0", "none")


def main():
    source = sys.stdin.buffer.read()
    assert git_blob(source) == PIN
    print("SOURCE_BLOB", PIN, flush=True)
    native = native_method(source)
    with tempfile.TemporaryDirectory(prefix="jarvis-ssh-config-") as tmp:
        cfg = pathlib.Path(tmp) / "config"
        cfg.write_text("Host *\n  StrictHostKeyChecking yes\n  ForwardAgent yes\n  ForwardX11 yes\n  PermitLocalCommand yes\n  SendEnv SYNTHETIC_SECRET\n")
        original = native(Fixture())
        baseline = effective([original[0], "-F", str(cfg), *original[1:]])
        assert baseline["stricthostkeychecking"] == "accept-new", baseline["stricthostkeychecking"]
        print("RED_NATIVE_HOST_TRUST", baseline["stricthostkeychecking"], flush=True)
        assert on(baseline["forwardagent"]) and on(baseline["forwardx11"])
        assert "SYNTHETIC_SECRET" in baseline.get("sendenv", "")
        print("RED_NATIVE_INHERITED_FORWARDING_AND_ENV", flush=True)
        hardened = effective(candidate(native))
        assert on(hardened["stricthostkeychecking"])
        for flag in ("controlmaster", "forwardagent", "forwardx11", "permitlocalcommand", "updatehostkeys"):
            assert off(hardened[flag]), (flag, hardened[flag])
        assert on(hardened["clearallforwardings"]) and on(hardened["identitiesonly"])
        assert hardened.get("identityagent") == "none"
        assert not hardened.get("sendenv")
        print("PASS_STRICT_NO_FORWARD_NO_AGENT_NO_MUX", flush=True)
        for kwargs in ({"extra_args": ["-o", "StrictHostKeyChecking=no"]}, {"send_env": ["SYNTHETIC_SECRET"]}):
            try:
                candidate(native, **kwargs)
            except ValueError:
                pass
            else:
                raise AssertionError("unadmitted options accepted")
        print("PASS_REFUSE_EXTRA_OPTIONS_AND_ENV_2_OF_2", flush=True)
    assert not pathlib.Path(tmp).exists()
    print("PASS_SCOPE_M03_SSH_ARGV_DEV_NO_NETWORK", flush=True)


if __name__ == "__main__":
    main()
