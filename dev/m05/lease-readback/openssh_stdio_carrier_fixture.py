"""M05 DEV-only proof: real OpenSSH client/server through anonymous pipes.

This runner cannot open a route. It has no destination parameter, does not read
existing keys, and blocks all sockets except unnamed AF_UNIX pairs in the process tree.
"""
import contextlib
import ctypes
import errno
import fcntl
import json
import os
import pathlib
import pwd
import re
import shlex
import socket
import subprocess
import sys

from cryptography.hazmat.primitives import serialization as Z
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def deny_addressable_sockets():
    # Keep the effective environment's existing policies. This is additive:
    # default ALLOW outside socket creation; no syscall is newly permitted.
    for fd in pathlib.Path("/proc/self/fd").iterdir():
        try:
            if os.readlink(fd).startswith("socket:["):
                raise RuntimeError("an existing socket was inherited")
        except FileNotFoundError:
            pass
    L = ctypes.CDLL("libseccomp.so.2")
    L.seccomp_init.argtypes = [ctypes.c_uint32]
    L.seccomp_init.restype = ctypes.c_void_p
    L.seccomp_release.argtypes = [ctypes.c_void_p]
    L.seccomp_release.restype = None
    L.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    L.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    class Arg(ctypes.Structure):
        _fields_=[("arg",ctypes.c_uint),("op",ctypes.c_uint),("a",ctypes.c_uint64),("b",ctypes.c_uint64)]
    L.seccomp_rule_add_array.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint,ctypes.POINTER(Arg)]
    L.seccomp_load.argtypes = [ctypes.c_void_p]
    ctx = L.seccomp_init(0x7fff0000)
    if not ctx:
        raise RuntimeError("seccomp library refused initialization")
    try:
        # Never pass externally supplied syscall names. Block io_uring setup as
        # well, so the fixture cannot create a socket using that interface.
        for name in (b"socket", b"io_uring_setup"):
            number = L.seccomp_syscall_resolve_name(name)
            if number < 0 or L.seccomp_rule_add(ctx, 0x00050000 | errno.EPERM, number, 0):
                raise RuntimeError("seccomp library refused a guard rule")
        # SSH pre-auth privilege separation needs anonymous IPC, never a
        # named Unix socket or a listener. SCMP_CMP_NE = 1.
        pair=L.seccomp_syscall_resolve_name(b"socketpair")
        rule=Arg(0,1,socket.AF_UNIX,0)
        if pair<0 or L.seccomp_rule_add_array(ctx,0x00050000 | errno.EPERM,pair,1,ctypes.byref(rule)):
            raise RuntimeError("seccomp library refused the pair-specific guard")
        if L.seccomp_load(ctx):
            raise RuntimeError("kernel refused the additive guard")
    finally:
        L.seccomp_release(ctx)

    for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
        try:
            with socket.socket(family, socket.SOCK_STREAM):
                pass
        except PermissionError as e:
            if e.errno == errno.EPERM:
                continue
        raise RuntimeError("socket creation was not denied")
    try:
        a, b = socket.socketpair(socket.AF_INET)
        a.close(); b.close()
    except PermissionError as e:
        if e.errno != errno.EPERM:
            raise RuntimeError("wrong failure for socketpair") from e
    else:
        raise RuntimeError("socketpair creation was not denied")
    a,b=socket.socketpair(socket.AF_UNIX)
    with a,b:
        a.sendall(b"fixture")
        if b.recv(7)!=b"fixture":
            raise RuntimeError("anonymous privilege separation IPC failed")
    check = subprocess.run([sys.executable, "-IB", "-c",
        "import errno,socket,sys\n"
        "try: socket.socket(socket.AF_INET,socket.SOCK_STREAM)\n"
        "except PermissionError as e: sys.exit(0 if e.errno==errno.EPERM else 2)\n"
        "sys.exit(1)\n"], capture_output=True, timeout=2, env=EMPTY_ENV)
    if check.returncode:
        raise RuntimeError("the block did not carry to a newly executed child")


def sealed(data, label, stack):
    fd = os.memfd_create(label, os.MFD_ALLOW_SEALING)
    stack.callback(os.close, fd)
    os.fchmod(fd, 0o600)
    while data:
        data = data[os.write(fd, data):]
    os.lseek(fd, 0, os.SEEK_SET)
    fcntl.fcntl(fd, fcntl.F_ADD_SEALS, 15)
    return f"/proc/{os.getpid()}/fd/{fd}"


def secret(key):
    return key.private_bytes(Z.Encoding.PEM, Z.PrivateFormat.OpenSSH, Z.NoEncryption())


def public(key):
    return key.public_key().public_bytes(Z.Encoding.OpenSSH, Z.PublicFormat.OpenSSH)


EMPTY_ENV=dict(PATH="/usr/bin:/bin", LC_ALL="C", USER="m05-fixture")
PIPE_PROXY = (
    "import os,stat,sys\n"
    "if not all(stat.S_ISFIFO(os.fstat(i).st_mode) for i in (0,1)):"
    " sys.exit('REFUSED_NON_PIPE_TRANSPORT')\n"
    "os.write(2,b'M05_ANONYMOUS_PIPES_CONFIRMED\\n')\n"
    "os.execv('/usr/sbin/sshd',('/usr/sbin/sshd','-i','-e','-f',sys.argv[1]))\n"
)


def one(account, *, wrong_client=False, wrong_host=False, pretend_ip_origin=False, request="command"):
    key, host, other = (Ed25519PrivateKey.generate() for _ in range(3))
    with contextlib.ExitStack() as stack:
        key_path=sealed(secret(other if wrong_client else key), "m05-client-fixture", stack)
        host_path=sealed(secret(host), "m05-host-fixture", stack)
        origin=b'from="127.0.0.1",' if pretend_ip_origin else b""
        allowed=sealed(origin+b"restrict "+public(key)+b"\n", "m05-allowed-fixture", stack)
        known=sealed(b"m05-pipe-fixture "+public(other if wrong_host else host)+b"\n",
                     "m05-host-pin-fixture", stack)
        config=sealed(f"""
HostKey {host_path}
AuthorizedKeysFile {allowed}
StrictModes no
UsePAM no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
AuthenticationMethods publickey
AllowUsers {account}
PermitRootLogin no
DisableForwarding yes
AllowTcpForwarding no
AllowStreamLocalForwarding no
AllowAgentForwarding no
PermitTunnel no
X11Forwarding no
PermitTTY no
PrintMotd no
PermitUserEnvironment no
PermitUserRC no
LogLevel ERROR
ForceCommand /usr/bin/id -un
""".encode(), "m05-sshd-config-fixture", stack)
        proxy = shlex.join((sys.executable, "-IB", "-c", PIPE_PROXY, config))
        cli, command = {
           "command": (["-v","-T","-o","ClearAllForwardings=yes"],["/usr/bin/printf UNEXPECTED"]),
           "tcp_forward": (["-v","-T","-W","127.0.0.1:9"],[]),
           "remote_streamlocal": (["-v","-T","-N","-o","ExitOnForwardFailure=yes",
             "-R","/tmp/m05-stdio-no-listener.invalid:/tmp/m05-stdio-no-target.invalid"],[]),
           "pty": (["-v","-tt","-o","ClearAllForwardings=yes"],["/usr/bin/printf UNEXPECTED"]),
        }[request]
        p = subprocess.run(["/usr/bin/ssh", "-F", "/dev/null", *cli,
            "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "GlobalKnownHostsFile=/dev/null",
            "-o", "UserKnownHostsFile="+known, "-o", "HostKeyAlias=m05-pipe-fixture",
            "-o", "HostKeyAlgorithms=ssh-ed25519", "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
            "-o", "ForwardAgent=no", "-o", "ConnectTimeout=3",
            "-o", "ProxyCommand="+proxy, "-i", key_path, "-l", account,
            "fixture.invalid", *command],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=7, env=EMPTY_ENV)
    e=p.stderr.lower()
    return {
        "command_observed":p.stdout==account.encode()+b"\n",
        "sshd_stdin_stdout_were_anonymous_pipes":b"M05_ANONYMOUS_PIPES_CONFIRMED" in p.stderr,
        "untrusted_command_not_run":b"UNEXPECTED" not in p.stdout,
        "authentication_refused":b"permission denied" in e,
        "host_refused":b"host key verification failed" in e or b"remote host identification has changed" in e,
        "socket_policy_refusal_reported":b"operation not permitted" in e,
        "classified_errors":[label for term,label in ((b"socketpair","PAIR_CREATION"),(b"getpeername","PEER_ADDRESS"),(b"socket:","SOCKET_CREATION"),(b"privsep","PRIVILEGE_SEPARATION"),(b"monitor","MONITOR"),(b"could not","RESOURCE"),(b"fatal","FATAL")) if term in e],
        "stdio_closed_early":b"connection closed" in e or b"connection reset" in e,
        "exit":p.returncode,
        "valid_key_authenticated":b"authenticated to " in e,
        "tcp_forward_administratively_refused":b"administratively prohibited" in e,
        "unix_forward_policy_refused":b"server has disabled streamlocal forwarding" in e,
        "pty_refused":b"pty allocation request failed" in e,
    }


def main():
    uid=os.geteuid()
    account=pwd.getpwuid(uid).pw_name
    if not uid or not re.fullmatch(r"[a-z][a-z0-9_-]{0,30}",account):
        raise SystemExit("REFUSED_UNEXPECTED_ACCOUNT")
    if os.path.lexists("/etc/ssh/sshrc"):
        raise SystemExit("REFUSED_EXISTING_SYSTEM_SSH_RC")
    deny_addressable_sockets()
    choices=(("correct",{}),("wrong_client",{"wrong_client":True}),("wrong_host",{"wrong_host":True}),
             ("no_ip_identity_to_claim",{"pretend_ip_origin":True}),("tcp_forward",{"request":"tcp_forward"}),
             ("remote_streamlocal",{"request":"remote_streamlocal"}),("pty",{"request":"pty"}))
    cases={name:one(account,**flags) for name,flags in choices}
    receipt={
        "scope":"DEV_OPENSSH_STDIO_CARRIER",
        "blocked_ip_and_named_unix_socket_creation":True,
        "allowed_anonymous_unix_pair_for_ssh_privsep":True,
        "socket_block_inherited_by_exec":True,
        "used_real_keys":False,
        "real_iphone_exercised":False,
        "run_on_oracle":False,
        "opened_route":False,
        "cases":cases,
    }
    receipt["passed"]=(cases["correct"]["exit"]==0 and cases["correct"]["command_observed"]
                        and cases["correct"]["valid_key_authenticated"]
                        and cases["wrong_client"]["authentication_refused"]
                        and cases["wrong_host"]["host_refused"]
                        and cases["no_ip_identity_to_claim"]["authentication_refused"]
                        and all(cases[k]["valid_key_authenticated"] and cases[k][x] and cases[k]["exit"]!=0
                                and not cases[k]["socket_policy_refusal_reported"]
                                for k,x in (("tcp_forward","tcp_forward_administratively_refused"),
                                            ("remote_streamlocal","unix_forward_policy_refused"),
                                            ("pty","pty_refused")))
                        and all(x["untrusted_command_not_run"] and x["sshd_stdin_stdout_were_anonymous_pipes"]
                                for x in cases.values()))
    print(json.dumps(receipt,sort_keys=True))
    raise SystemExit(0 if receipt["passed"] else 1)


if __name__=="__main__":
    main()
