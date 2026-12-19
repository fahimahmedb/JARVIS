"""M05 DEV-only proof: an independent SSH client survives the fixture cgroup timeout.

One fresh transient user unit and owned loopback listener. No real user/host key,
tailscaled, Oracle service config, external network traffic, or iPhone.
"""
import contextlib
import errno
import fcntl
import json
import os
import pathlib
import pwd
import re
import select
import socket
import stat
import subprocess
import sys
import time

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


BASE = r'''
import fcntl, json, os, pwd, re, socket, subprocess, sys
from cryptography.hazmat.primitives import serialization as Z
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

pub = sys.argv[1]
assert re.fullmatch(r'ssh-ed25519 [A-Za-z0-9+/=]+',pub)
assert pwd.getpwuid(os.geteuid()).pw_name==sys.argv[2] and os.geteuid()!=0
fds=[]
def mem(data,name):
    f=os.memfd_create(name,os.MFD_ALLOW_SEALING)
    fds.append(f);os.fchmod(f,0o600)
    while data:
        data=data[os.write(f,data):]
    os.lseek(f,0,os.SEEK_SET);fcntl.fcntl(f,getattr(fcntl,'F_ADD_SEALS',1033),15)
    return f'/proc/{os.getpid()}/fd/{f}'

key=Ed25519PrivateKey.generate()
host=mem(key.private_bytes(Z.Encoding.PEM,Z.PrivateFormat.OpenSSH,Z.NoEncryption()),'fixture-host-only')
client=mem(('from="127.0.0.1",restrict '+pub+'\n').encode(),'fixture-user-only')
cfg = mem((f"""
HostKey {host}
AuthorizedKeysFile {client}
StrictModes no
UsePAM no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
AuthenticationMethods publickey
AllowUsers {sys.argv[2]}
PermitRootLogin no
AllowTcpForwarding no
AllowAgentForwarding no
PermitTunnel no
X11Forwarding no
PermitTTY no
PrintMotd no
PermitUserEnvironment no
LogLevel ERROR
ForceCommand /bin/sh -c 'echo M05_SESSION $$; /bin/sleep 45 & echo M05_CHILD $!; wait'
""").encode(),'fixture-ssh-config-only')
try:
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
        listener.bind(('127.0.0.1',0))
        listener.listen(1);listener.settimeout(4)
        print(json.dumps({'port':listener.getsockname()[1],
                          'host_public':key.public_key().public_bytes(Z.Encoding.OpenSSH,Z.PublicFormat.OpenSSH).decode()}),
              flush=True)
        conn,_=listener.accept()
        with conn:
            p=subprocess.Popen(['/usr/sbin/sshd','-i','-e','-f',cfg],stdin=conn,stdout=conn,stderr=sys.stderr)
        p.wait(timeout=12)
finally:
    for fd in fds:
        os.close(fd)
'''


def sysread(path):
    try:
        return pathlib.Path(path).read_text()
    except OSError:
        return ""


def proc(pid):
    raw=sysread(f"/proc/{pid}/stat")
    if not raw:
        return None
    d=raw.rsplit(")",1)[-1].split()
    if len(d)<21 or d[0] in ("X","Z"):
        return None
    return d[19],sysread(f"/proc/{pid}/cgroup")


def sys_user_env():
    runtime=pathlib.Path(f"/run/user/{os.geteuid()}")
    sock=runtime/"bus"
    if (runtime.stat().st_uid!=os.geteuid() or not stat.S_ISSOCK(sock.lstat().st_mode)):
        raise ValueError("unexpected user bus")
    return dict(os.environ,XDG_RUNTIME_DIR=str(runtime),DBUS_SESSION_BUS_ADDRESS=f"unix:path={sock}")


def reader(stream, marker=None, timeout=1.0, limit=2048):
    result=bytearray()
    end=time.monotonic()+timeout
    while len(result)<limit:
        if marker is not None and marker in result:
            return bytes(result)
        if time.monotonic()>=end or not select.select([stream],[],[],max(0,end-time.monotonic()))[0]:
            return bytes(result)
        b=os.read(stream.fileno(),1)
        if not b:
            return bytes(result)
        result+=b
    return bytes(result)


def temporary(data, label, stack):
    fd=os.memfd_create(label,os.MFD_ALLOW_SEALING)
    stack.callback(os.close,fd);os.fchmod(fd,0o600)
    while data:
        data=data[os.write(fd,data):]
    os.lseek(fd,0,os.SEEK_SET);fcntl.fcntl(fd,getattr(fcntl,"F_ADD_SEALS",1033),15)
    return f"/proc/{os.getpid()}/fd/{fd}"


def main():
    name=pwd.getpwuid(os.geteuid()).pw_name
    if name!="ubuntu" or not os.geteuid():
        raise SystemExit("REFUSED_UNEXPECTED_ACCOUNT")
    env=sys_user_env()
    unit="m05-ssh-cutoff-dev-"+os.urandom(8).hex()+".service"
    evidence={"scope":"ORACLE_ARM_OPENSSH_LOOPBACK_AUTHENTICATED_TREE", "opened_route":False,
              "real_credentials_used":False,"old_sshd_config_changed":False,
              "unit_control_group_applied":False,"authenticated_shell_and_child_seen":False,
              "client_outside_unit":False,"client_finished_at_deadline":False,"descendants_gone":False,
              "route_refused_after_close":False,"unit_gone":False,"timed_out_as_expected":False}
    runner=client=None
    issued=time.monotonic()
    key=Ed25519PrivateKey.generate()
    pub=key.public_key().public_bytes(serialization.Encoding.OpenSSH,serialization.PublicFormat.OpenSSH)
    try:
        with contextlib.ExitStack() as stack:
            identity=temporary(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.OpenSSH,
                                                 serialization.NoEncryption()),"synthetic-client-only",stack)
            runner=subprocess.Popen(["systemd-run","--user","--pipe","--wait","--quiet",
                 "--no-ask-password","--expand-environment=no",
                 "--unit",unit,"--property=Type=exec","--property=RuntimeMaxSec=6s","--property=TimeoutStopSec=1s",
                 "--property=KillMode=control-group","--property=Restart=no","--property=NoNewPrivileges=yes",
                 "--property=MemoryMax=128M","--property=TasksMax=24",
                 "--",sys.executable,"-IB","-c",BASE,pub.decode(),name],
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL,env=env)
            ready=json.loads(reader(runner.stdout,marker=b"\n",timeout=3))
            if (type(ready.get("port")) is not int or not 1024<ready["port"]<=65535
                    or not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/=]+",ready.get("host_public",""))):
                raise ValueError("fixture endpoint not produced")
            port=ready["port"]
            proof=subprocess.run(["systemctl","--user","show",unit,
                 "--property=ControlGroup","--property=KillMode","--property=RuntimeMaxUSec"],
                 env=env,capture_output=True,timeout=1,stdin=subprocess.DEVNULL)
            rows=dict(line.split("=",1) for line in proof.stdout.decode().splitlines() if "=" in line)
            control=rows.get("ControlGroup","")
            evidence["unit_control_group_applied"]=(proof.returncode==0 and control.endswith("/"+unit)
                                  and rows.get("KillMode")=="control-group" and rows.get("RuntimeMaxUSec")=="6s")
            if not evidence["unit_control_group_applied"]:
                raise ValueError("unit runtime and control group not verified")
            pinned=temporary(("jarvis-ssh-demo "+ready["host_public"]+"\n").encode(),"synthetic-verified-host",stack)
            client=subprocess.Popen(["ssh","-F","/dev/null","-T","-p",str(port),"-o","BatchMode=yes",
                "-o","StrictHostKeyChecking=yes","-o","GlobalKnownHostsFile=/dev/null",
                "-o","UserKnownHostsFile="+pinned,"-o","HostKeyAlias=jarvis-ssh-demo",
                "-o","HostKeyAlgorithms=ssh-ed25519","-o","IdentitiesOnly=yes","-o","ForwardAgent=no",
                "-o","ClearAllForwardings=yes","-o","ConnectTimeout=3","-i",identity,
                "-l",name,"127.0.0.1","/usr/bin/printf UNEXPECTED"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL)
            c=proc(client.pid)
            evidence["client_outside_unit"]=(c is not None and unit not in c[1])
            one=reader(client.stdout,marker=b"\n",timeout=2)
            two=reader(client.stdout,marker=b"\n",timeout=2)
            p,child=(re.fullmatch(m,d) for m,d in ((rb"M05_SESSION (\d+)\n",one),
                                                   (rb"M05_CHILD (\d+)\n",two)))
            evidence["auth_marker_seen"]=bool(p)
            evidence["descendant_marker_seen"]=bool(child)
            evidence["initial_ssh_data_received"]=bool(one or two)
            if not p or not child:
                if client.poll() is not None:
                    clue=client.stderr.read(4096).lower()
                    evidence["ssh_refusal_classes"]=[label for token,label in (
                      (b"permission denied","KEY_OR_ACCOUNT"),(b"connection closed","HANDSHAKE_CLOSED"),
                      (b"host key verification","HOST_KEY"),(b"load key","CLIENT_KEY_PATH"),
                      (b"connection reset","HANDSHAKE_RESET"),(b"fatal","OTHER")) if token in clue]
                raise ValueError("authenticated command tree not observed")
            pids=[int(p[1]),int(child[1])]
            before=[proc(i) for i in pids]
            evidence["authenticated_shell_and_child_seen"]=all(v is not None and control in v[1] for v in before)
            if not evidence["authenticated_shell_and_child_seen"]:
                evidence["matched_group_if_process_alive"]=[bool(v and control in v[1]) for v in before]
                evidence["process_liveness_from_proc"]=[v is not None for v in before]
                raise ValueError("evidence from wrong cgroup")
            client_tail,_=client.communicate(timeout=9)
            runner_tail,runner_error=runner.communicate(timeout=3)
            evidence["client_finished_at_deadline"]=(client.returncode!=0 and
                 time.monotonic()-issued>=5 and b"UNEXPECTED" not in client_tail)
            system_result=subprocess.run(["systemctl","--user","show",unit,"--property=Result"],env=env,
                                         capture_output=True,timeout=1,stdin=subprocess.DEVNULL)
            evidence["timed_out_as_expected"]=(runner.returncode!=0 and
                                  b"Result=timeout" in system_result.stdout.splitlines())
            evidence["descendants_gone"]=all(proc(pid) is None or proc(pid)!=p
                                              for pid,p in zip(pids,before))
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as check:
                check.settimeout(.75)
                evidence["route_refused_after_close"]=check.connect_ex(("127.0.0.1",port))==errno.ECONNREFUSED
    except (OSError,ValueError,TypeError,subprocess.SubprocessError) as err:
        evidence["failure_class"]=type(err).__name__
    finally:
        if client is not None and client.poll() is None:
            client.kill()
            client.wait(timeout=1)
        if runner is not None:
            # Only the exact random test unit. Never issue stop by user, group or glob.
            if runner.poll() is None:
                subprocess.run(["systemctl","--user","stop",unit],env=env,capture_output=True,timeout=3)
                runner.wait(timeout=3)
            if runner.stderr is not None and not runner.stderr.closed:
                residue=runner.stderr.read(8192).lower()
                evidence["fixture_server_clues"]=[label for token,label in (
                  (b"could not load host key","HOST_KEY"),(b"permission denied","PERMISSION"),
                  (b"authorized keys","AUTH_KEYS"),(b"invalid","CONFIGURATION"),
                  (b"fatal","FATAL"),(b"missing","MISSING_RESOURCE")) if token in residue]
            subprocess.run(["systemctl","--user","reset-failed",unit],env=env,capture_output=True,
                           stdin=subprocess.DEVNULL,timeout=1)
            state=subprocess.run(["systemctl","--user","show","-p","LoadState","-p","ActiveState",unit],
                                 env=env,capture_output=True,timeout=1)
            evidence["unit_gone"]=b"LoadState=not-found" in state.stdout or b"ActiveState=inactive" in state.stdout
    evidence["passed"]=all(evidence[k] for k in (
        "unit_control_group_applied","authenticated_shell_and_child_seen","client_outside_unit",
        "client_finished_at_deadline","descendants_gone","route_refused_after_close","unit_gone","timed_out_as_expected"))
    print(json.dumps(evidence,sort_keys=True))


if __name__=="__main__":
    main()
