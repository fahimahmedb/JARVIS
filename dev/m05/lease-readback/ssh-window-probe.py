"""M05 OpenSSH wire/auth proof on loopback; fresh disposable keys, no disk writes."""
import datetime as dt
import errno
import fcntl
import json
import os
import pathlib
import pwd
import re
import signal
import socket
import subprocess
import threading

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def fmt(k):
    return (k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH,
                            serialization.NoEncryption()),
            k.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH))


def mem(data, name):
    fd = os.memfd_create(name, os.MFD_ALLOW_SEALING)
    os.fchmod(fd, 0o600)
    while data:
        data = data[os.write(fd,data):]
    os.lseek(fd,0,os.SEEK_SET)
    fcntl.fcntl(fd,getattr(fcntl,"F_ADD_SEALS",1033),15)
    return fd, f"/proc/{os.getpid()}/fd/{fd}"


def run_case(label, host, user_key, bad_user_key, name):
    fds=[]
    def private(data, label):
        fd,p=mem(data,label)
        fds.append(fd)
        return p
    holder={"server_exit":None,"server_cleanup":False,"server_refusal":False}
    sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    thread=None
    try:
        # Never a wildcard/interface address; this isn't a live route.
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
        sock.listen(1);sock.settimeout(4)
        host_path=private(host[0],"synthetic-host-key")
        identity=private(bad_user_key[0] if label=="wrong_key" else user_key[0],"synthetic-user-key")
        future=dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=(-90 if label=="expired" else 60))
        opts=f'from="127.0.0.1",restrict,expiry-time="{future:%Y%m%d%H%M%SZ}",command="/usr/bin/id -un" '
        key_file=private(opts.encode()+user_key[1]+b"\n","synthetic-authorized-keys")
        expected=bad_user_key[1] if label=="wrong_host" else host[1]
        knows=private(b"jarvis-fixture-loopback "+expected+b"\n","synthetic-known-hosts")
        cfg=f"""
HostKey {host_path}
AuthorizedKeysFile {key_file}
StrictModes no
UsePAM no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
AuthenticationMethods publickey
AllowUsers {name}
PermitRootLogin no
AllowTcpForwarding no
AllowAgentForwarding no
PermitTunnel no
X11Forwarding no
PermitTTY no
PrintMotd no
PermitUserEnvironment no
LogLevel ERROR
"""
        cfgp=private(cfg.encode(),"synthetic-sshd-config")
        def handle():
            try:
                conn,_=sock.accept()
                with conn:
                    sp=subprocess.run(["/usr/sbin/sshd","-i","-e","-f",cfgp],stdin=conn,stdout=conn,
                                      stderr=subprocess.PIPE,timeout=4)
                    holder["server_exit"]=sp.returncode
                    holder["server_cleanup"]=True
                    holder["server_refusal"]=any(x in sp.stderr.lower() for x in
                          (b"operation not permitted",b"permission denied",b"missing privilege"))
                    holder["failure_type"]=[word for token,word in ((b"host key", "HOST_KEY"),
                        (b"authorized keys", "AUTHORIZED_KEYS"), (b"chroot","PRIVSEP_DIRECTORY"),
                        (b"getpwnam", "FIXTURE_USER"), (b"re-exec", "REEXEC"))
                        if token in sp.stderr.lower()]
            except (subprocess.SubprocessError,OSError) as exc:
                holder["server_exception_kind"]=type(exc).__name__
        thread=threading.Thread(target=handle,daemon=True)
        thread.start()
        login="no-such-fixture-user" if label=="wrong_user" else name
        source="127.0.0.2" if label=="wrong_source" else "127.0.0.1"
        c=subprocess.run(["ssh","-F","/dev/null","-T","-b",source,"-p",str(port),"-o","BatchMode=yes",
                           "-o","StrictHostKeyChecking=yes","-o","GlobalKnownHostsFile=/dev/null",
                           "-o","UserKnownHostsFile="+knows,"-o","HostKeyAlias=jarvis-fixture-loopback",
                           "-o","HostKeyAlgorithms=ssh-ed25519","-o","IdentitiesOnly=yes",
                           "-o","ForwardAgent=no","-o","ClearAllForwardings=yes","-o","ConnectTimeout=3",
                           "-i",identity,"-l",login,"127.0.0.1","/usr/bin/printf UNEXPECTED"],
                         stdin=subprocess.DEVNULL,capture_output=True,timeout=5)
        client=c.stderr.lower()
        reason=("HOST_KEY_REFUSED" if any(x in client for x in
                    (b"remote host identification has changed",b"host key verification failed")) else
                "KEY_OR_USER_REFUSED" if b"permission denied" in client else
                "CLOSED_BEFORE_AUTH" if c.returncode and b"closed" in client else
                "OTHER_CLIENT_FAILURE" if c.returncode else "AUTH_AND_FIXED_ID_ONLY")
        sock.close();thread.join(timeout=5)
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as check:
            check.settimeout(.75)
            no_reconnect=check.connect_ex(('127.0.0.1',port))==errno.ECONNREFUSED
        out=dict(holder,case=label,client_exit=c.returncode,reason=reason,
                    expected_nonroot_user_only=c.stdout.strip()==name.encode(),
                    arbitrary_client_command_executed=b"UNEXPECTED" in c.stdout,local_listener_closed=no_reconnect,
                    process_reaped=not thread.is_alive() and holder["server_cleanup"])
        return out
    finally:
        sock.close()
        if thread:
            thread.join(timeout=5)
        for fd in fds:
            os.close(fd)



def abort_stalled(host, name):
    """Deadline closes a half-open connection, not just future key grants."""
    fds=[]
    def private(data, label):
        fd,p=mem(data,label);fds.append(fd);return p
    child=None
    try:
        key=private(host[0],"synthetic-deadline-host-key")
        cfg=private(f"HostKey {key}\nUsePAM no\nPermitRootLogin no\nAllowUsers {name}\nLoginGraceTime 30\n".encode(),
                    "synthetic-deadline-sshd-config")
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1",0));listener.listen(1)
            port=listener.getsockname()[1]
            with socket.create_connection(("127.0.0.1",port),timeout=.75) as peer:
                accepted,_=listener.accept()
                with accepted:
                    child=subprocess.Popen(["/usr/sbin/sshd","-i","-e","-f",cfg],stdin=accepted,stdout=accepted,
                                           stderr=subprocess.DEVNULL,start_new_session=True)
                # Fails closed if a real SSH banner wasn't emitted.
                banner=peer.recv(256)
                live=b"SSH-2.0-" in banner and child.poll() is None
                absolute_deadline_hit=False
                try:
                    child.wait(timeout=.25)
                except subprocess.TimeoutExpired:
                    absolute_deadline_hit=True
                    listener.close()
                    # A contained process group created by this fixture.
                    os.killpg(child.pid,signal.SIGTERM)
                    try:
                        child.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid,signal.SIGKILL)
                        child.wait(timeout=1)
                try:
                    eof=peer.recv(256)==b""
                except ConnectionResetError:
                    eof=True
                except TimeoutError:
                    eof=False
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as check:
            check.settimeout(.75)
            closed=check.connect_ex(("127.0.0.1",port))==errno.ECONNREFUSED
        return dict(case="stalled_killed_at_deadline",observed_live_handshake=live,
                    absolute_deadline_hit=absolute_deadline_hit,process_reaped=child.poll() is not None,
                    active_connection_closed=eof,new_connection_refused=closed)
    finally:
        if child is not None and child.poll() is None:
            try: os.killpg(child.pid,signal.SIGKILL)
            except ProcessLookupError: pass
            child.wait(timeout=1)
        for fd in fds:
            os.close(fd)


def main():
    name=pwd.getpwuid(os.geteuid()).pw_name
    if not os.geteuid() or name not in {"ubuntu","agent"}:
        raise SystemExit("REFUSED_UNEXPECTED_ACCOUNT")
    host,user,bad=(fmt(Ed25519PrivateKey.generate()) for _ in range(3))
    first=run_case("nominal",host,user,bad,name)
    results=[first]
    if first["reason"]=="AUTH_AND_FIXED_ID_ONLY" and first["expected_nonroot_user_only"]:
        results.extend(run_case(n,host,user,bad,name) for n in ("wrong_host","wrong_user","wrong_key","wrong_source","expired"))
    passed=(len(results)==6 and first["reason"]=="AUTH_AND_FIXED_ID_ONLY"
            and first["expected_nonroot_user_only"] and results[1]["reason"]=="HOST_KEY_REFUSED"
            and all(x["reason"]=="KEY_OR_USER_REFUSED" for x in results[2:])
            and all(x["local_listener_closed"] and x["process_reaped"]
                    and not x["arbitrary_client_command_executed"] for x in results))
    timed=abort_stalled(host,name)
    passed=passed and all(v for k,v in timed.items() if k!="case")
    print(json.dumps({"passed":passed,"deadline_control":timed,"scope":"REAL_OPENSSH_LOCAL_SYNTHETIC_KEYS","outer_route_opened":False,
                      "ordinary_user_config_modified":False,"local_results":results},sort_keys=True))


if __name__=="__main__":
    main()
