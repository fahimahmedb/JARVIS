"""Bind a dedicated test server to its pinned local executable, model, and Unix peer.

No launches, stops, permissions changes, or use of a shared server. A single
observation from a caller-owned process, prior to client requests. Repeat
same_process after the canary before accepting observations.
"""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import socket
import stat
import struct

RUNTIME_SHA256 = "db0065415c8070162481907f9dee78add499556a1c8caa04054cffa040ed1b61"
MODEL_SHA256 = "217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14"
MODEL_BYTES = 3032091584

def fingerprint(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns

def verify_file(path, expected, length=None):
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("input path is not absolute and canonical")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as file:
        start = os.fstat(file.fileno())
        if not stat.S_ISREG(start.st_mode) or (length is not None and start.st_size != length):
            raise ValueError("unexpected file type or size")
        if hashlib.file_digest(file, "sha256").hexdigest() != expected:
            raise ValueError("pinned SHA-256 does not match")
        if fingerprint(start) != fingerprint(os.fstat(file.fileno())):
            raise ValueError("input changed while hashing")
    if fingerprint(start) != fingerprint(path.stat()):
        raise ValueError("input changed after hashing")
    return fingerprint(start)

def verify_mapping(lines, model, expected):
    for line in lines.splitlines():
        fields = line.split(maxsplit=5)
        if len(fields) != 6 or fields[-1] != str(model):
            continue
        major, minor = (int(number, 16) for number in fields[3].split(":"))
        if os.makedev(major, minor) == expected[0] and int(fields[4]) == expected[1]:
            return
    raise ValueError("expected model inode is not mapped by the server")

def verify_socket(path, pid, owner):
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("socket path is not absolute and canonical")
    p, before = path.parent.stat(), path.lstat()
    if not stat.S_ISDIR(p.st_mode) or p.st_uid != owner or stat.S_IMODE(p.st_mode) != 0o700:
        raise ValueError("socket must be in a private directory")
    if not stat.S_ISSOCK(before.st_mode) or before.st_uid != owner:
        raise ValueError("socket isn't a fixture-owned socket")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
        peer.settimeout(1)
        peer.connect(str(path))
        observed = struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    after = path.lstat()
    if observed[:2] != (pid, owner) or fingerprint(before) != fingerprint(after):
        raise ValueError("Unix peer does not match the observed process")
    return fingerprint(after)

@dataclass(frozen=True)
class LiveIdentity:
    pid: int
    runtime: Path
    model: Path
    sock: Path
    runtime_identity: tuple
    model_identity: tuple
    socket_identity: tuple

    @classmethod
    def from_running(cls, proc, runtime, model, sock):
        if os.geteuid() == 0 or proc.poll() is not None:
            raise ValueError("requires a running fixture under a non-admin account")
        runtime, model, sock = map(Path, (runtime, model, sock))
        runtime_id = verify_file(runtime, RUNTIME_SHA256)
        model_id = verify_file(model, MODEL_SHA256, MODEL_BYTES)
        socket_id = verify_socket(sock, proc.pid, os.geteuid())
        identity = cls(proc.pid, runtime, model, sock, runtime_id, model_id, socket_id)
        identity.same_process(proc)
        return identity

    def same_process(self, proc):
        if proc.pid != self.pid or proc.poll() is not None:
            raise ValueError("fixture process ended or changed")
        exe = Path(f"/proc/{self.pid}/exe")
        if exe.resolve(strict=True) != self.runtime or fingerprint(exe.stat()) != self.runtime_identity:
            raise ValueError("server process executable does not match the pinned binary")
        if fingerprint(self.model.stat()) != self.model_identity:
            raise ValueError("model changed after verification")
        verify_mapping(Path(f"/proc/{self.pid}/maps").read_text(), self.model, self.model_identity)
        if verify_socket(self.sock, self.pid, os.geteuid()) != self.socket_identity:
            raise ValueError("fixture socket was replaced")
        return {"source": "direct Linux process/socket verification", "runtime_sha256": RUNTIME_SHA256,
                "model_sha256": MODEL_SHA256, "private_socket_peer_matches_process": True,
                "verified_model_is_mapped_by_process": True}
