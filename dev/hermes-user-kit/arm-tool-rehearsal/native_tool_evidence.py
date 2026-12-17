"""Assemble the native DEV canary on a caller-owned, already admitted fixture.

This module neither prepares nor launches a server. Caller must supply the pinned
Hermes class/registry in a clean disposable profile, bind stdout/stderr of the
already running server to the named private log, then stop it and verify cleanup.
"""
import os
from pathlib import Path
import stat

from client_witness import require
from hermes_tool_turn import run_tool_fixture
from server_identity import LiveIdentity
from server_generation_witness import MAX_LOG_BYTES, reduce_generation
from tool_witness import ToolTurnWitness
from verified_unix_transport import IdentifiedFixtureTransport

def read_server_log(pid, path):
    path = Path(path)
    require(path.is_absolute() and path.resolve(strict=True) == path, "log path not absolute/canonical")
    directory = path.parent.stat()
    require(stat.S_IMODE(directory.st_mode) == 0o700 and directory.st_uid == os.geteuid(),
            "log must be in a private fixture directory")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as handle:
        local = os.fstat(handle.fileno())
        require(stat.S_ISREG(local.st_mode) and local.st_uid == os.geteuid(), "log not a fixture-owned regular file")
        for fd in (1, 2):
            remote = Path(f"/proc/{pid}/fd/{fd}").stat()
            require((local.st_dev, local.st_ino) == (remote.st_dev, remote.st_ino),
                    "log is not held by verified process as stdout and stderr")
        data = handle.read(MAX_LOG_BYTES+1)
        require(len(data) <= MAX_LOG_BYTES and path.stat().st_ino == local.st_ino, "log too large or changed")
    return data

def observe_admitted_tool_cycle(process, identity, agent_class, registry, log_path, fixture_count=3):
    require(type(identity) is LiveIdentity, "unexpected provenance type")
    identity.same_process(process)
    preflight_log = read_server_log(identity.pid, log_path)
    require(b"| processing task, is_child" not in preflight_log, "expected a fresh dedicated fixture")
    transport = IdentifiedFixtureTransport(identity, process, os.geteuid(), count=2, timeout=195)
    witness = ToolTurnWitness(transport, count=fixture_count)
    observed = run_tool_fixture(agent_class, registry, witness)
    require(observed["wire_sha256"] == transport.verified_pairs(), "Hermes receipt not bound to these Unix requests")
    log = read_server_log(identity.pid, log_path)
    require(log.startswith(preflight_log), "unexpected log reset")
    server = reduce_generation(log, 2)
    require(len({g["slot"] for g in server["generations"]}) == 1, "fixture did not use a single server slot")
    observed_identity = identity.same_process(process)
    return {"scope": "tool canary evidence, cleanup pending", "identity": observed_identity,
            "server": server, "native": observed, "production_qualified": False}
