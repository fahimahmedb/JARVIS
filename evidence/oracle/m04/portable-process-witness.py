#!/usr/bin/env python3
"""M04 component-only process exchange; synthetic Git fixture; no worker admission.
Use exact source leaves extracted from the pinned repository, not a new runtime.
No network, model, credentials, queue, persistent service or real project data.
"""
import argparse
import base64
import copy
import hashlib
import importlib.util
import json
import os
import platform
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

LEAF_SHA1 = "0bc2d0fba655d5d967c490293985e2e6abccabea"
SOURCE_PINS = {
    "jarvis/core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
    "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "jarvis/memory.py": "d2082b3e6d81836a878d6eea5275d28a628ce542",
}

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def load_leaf(path):
    data = path.read_bytes()
    assert hashlib.sha1(data).hexdigest() == LEAF_SHA1
    spec = importlib.util.spec_from_file_location("m04_leaf", path)
    leaf = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = leaf
    spec.loader.exec_module(leaf)
    return leaf

def extract_leaf(root, dest):
    src = {}
    for path, oid in SOURCE_PINS.items():
        data = (root / path).read_bytes()
        assert git_blob(data) == oid, path
        src[path] = data.decode("utf-8")
    c, m, d = (src[x] for x in SOURCE_PINS)
    text = "from __future__ import annotations\nimport hashlib,json,re\nfrom typing import Any\nfrom dataclasses import dataclass\n\n"
    text += c[c.index("OPS = "):c.index("def read_fixture(")]
    text += m[m.index("def unique_pairs("):m.index("def candidates_checked(")]
    text += d[d.index("HEX40="):d.index("@dataclass(frozen=True)\nclass SourceTask:")]
    data = text.encode()
    assert hashlib.sha1(data).hexdigest() == LEAF_SHA1
    with dest.open("xb") as f:
        f.write(data)
    return dest

def no_network(event, args):
    if event in ("socket.connect", "socket.bind", "socket.sendto", "urllib.Request"):
        raise RuntimeError("WITNESS_NETWORK_DENIED")

def child(leaf):
    def no_process(event, args):
        if event == "subprocess.Popen":
            raise RuntimeError("WITNESS_CHILD_PROCESS_DENIED")
    sys.addaudithook(no_process)
    try:
        data = sys.stdin.buffer.read(100001)
        if len(data) > 100000:
            raise leaf.Refusal("WITNESS_INPUT_LIMIT")
        row = leaf.strict_json(data)
        if type(row) is not dict or set(row) != {"project", "commit", "path", "blob", "data", "query"}:
            raise leaf.Refusal("WITNESS_INPUT_FIELDS")
        grant = leaf.DocumentGrant(row["project"], row["commit"], ((row["path"], row["blob"]),))
        raw = base64.b64decode(row["data"], validate=True)
        doc = leaf.pinned_document_from_bytes(grant, row["path"], row["blob"], raw)
        pages = [leaf.document_page(doc, i) for i in range(max(1, len(doc.segments)))]
        print(leaf.canonical({"pages": pages, "search": leaf.document_matches(doc, row["query"], 3)}))
        return 0
    except (ValueError, TypeError, leaf.Refusal):
        print("WITNESS_REFUSED", file=sys.stderr)
        return 2

def controller(leaf, leaf_path, scratch):
    env = {"PATH": os.defpath, "LANG": "C.UTF-8", "HOME": str(scratch),
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0",
           "GIT_NO_LAZY_FETCH": "1", "GIT_CONFIG_COUNT": "0"}
    print("M04_PHASE fixture_start", flush=True)
    repo = scratch / "synthetic"; repo.mkdir()
    def git(*args):
        return subprocess.check_output(["git", "-c", "protocol.allow=never", "-c", "core.hooksPath=/dev/null",
            "-c", "user.name=Fixture", "-c", "user.email=fixture@local.invalid", *args],
            cwd=repo, env=env, timeout=5).decode().strip()
    raw = b"x" * 16383 + "€".encode() + b"y" * 35000 + b"\nBLOCK_LATE:synthetic-only\n"
    path = "docs/etat.md"
    (repo / "docs").mkdir(); (repo / path).write_bytes(raw)
    git("init", "-q", "-b", "main"); git("add", "-A"); git("commit", "-qm", "fixture")
    commit, blob = git("rev-parse", "HEAD"), git("rev-parse", "HEAD:" + path)
    assert blob == git_blob(raw)
    print("M04_PHASE fixture_ready", commit, blob, flush=True)
    grant = leaf.DocumentGrant("synthetic-worker", commit, ((path, blob),))
    request = {"project": grant.project, "commit": commit, "path": path, "blob": blob,
               "data": base64.b64encode(raw).decode(), "query": "BLOCK_LATE"}
    def run(row):
        start = time.monotonic()
        p = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                            "--leaf", str(leaf_path), "--child"],
                           input=leaf.canonical(row).encode(), capture_output=True, timeout=15, env=env)
        assert len(p.stdout) <= 100000 and len(p.stderr) <= 4096
        return p, time.monotonic() - start
    def verify(wire):
        row = leaf.strict_json(wire)
        assert type(row) is dict and set(row) == {"pages", "search"}
        doc = leaf.verify_document_pages(grant, path, row["pages"])
        if row["search"] != leaf.document_matches(doc, request["query"], 3):
            raise leaf.Refusal("WITNESS_SEARCH_MISMATCH")
        return doc, row
    def refused(wire):
        try:
            verify(wire)
        except leaf.Refusal as exc:
            return str(exc)
        raise AssertionError("INVALID_WIRE_ACCEPTED")
    print("M04_PHASE first_process", flush=True)
    first, elapsed1 = run(request)
    assert first.returncode == 0 and not first.stderr
    doc, result = verify(first.stdout)
    assert b"".join(s.text.encode() for s in doc.segments) == raw
    assert result["search"]["matching_lines"] == 1
    assert result["search"]["matches"][0]["excerpt"] == "BLOCK_LATE:synthetic-only"
    print("M04_WIRE_NOMINAL", len(raw), len(result["pages"]), len(first.stdout), round(elapsed1, 4), flush=True)
    # Discarded/truncated reply is not a successful receipt; replay is a fresh read-only process.
    print("M04_WIRE_TRUNCATED_REFUSED", refused(first.stdout[:-5]), flush=True)
    partial = copy.deepcopy(result); partial["pages"].pop()
    print("M04_WIRE_MISSING_PAGE_REFUSED", refused(leaf.canonical(partial)), flush=True)
    forged = copy.deepcopy(result); tail = forged["pages"][-1]
    tail["text"] = tail["text"].replace("BLOCK_LATE", "CLEAR_LATE")
    tail["segment_sha256"] = leaf.digest(tail["text"].encode())
    forged_raw = b"".join(p["text"].encode() for p in forged["pages"])
    for p in forged["pages"]: p["source_sha256"] = leaf.digest(forged_raw)
    print("M04_WIRE_FORGED_REHASH_REFUSED", refused(leaf.canonical(forged)), flush=True)
    false_search = copy.deepcopy(result); false_search["search"]["matching_lines"] = 0
    print("M04_WIRE_FALSE_SEARCH_REFUSED", refused(leaf.canonical(false_search)), flush=True)
    second, elapsed2 = run(request)
    assert second.returncode == 0 and second.stdout == first.stdout and not second.stderr
    verify(second.stdout)
    print("M04_WIRE_REPLAY_IDENTICAL", round(elapsed2, 4), flush=True)
    bad, _ = run(dict(request, blob="0" * 40))
    assert bad.returncode == 2 and not bad.stdout and b"WITNESS_REFUSED" in bad.stderr
    print("M04_WORKER_WRONG_BLOB_EXIT", bad.returncode, flush=True)
    assert git("status", "--porcelain") == "" and git("rev-parse", "HEAD") == commit
    print("M04_ENV", platform.machine(), platform.system(), sys.version.split()[0], os.getuid(), flush=True)
    print("M04_MAX_CHILD_RSS_NATIVE_UNITS", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss, flush=True)
    print("M04_MAX_CONTROLLER_RSS_NATIVE_UNITS", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
    print("PASS_SCOPE_M04_LOCAL_PROCESS_PAGE_EXCHANGE_ONLY", flush=True)
    return 0

def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--source-root", type=Path)
    group.add_argument("--leaf", type=Path)
    p.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    a = p.parse_args()
    sys.addaudithook(no_network)
    if not a.child:
        print("M04_PHASE start", flush=True)
    if a.child:
        assert a.leaf is not None
        return child(load_leaf(a.leaf.resolve()))
    with tempfile.TemporaryDirectory(prefix="m04-portable-") as temp:
        scratch = Path(temp).resolve()
        leaf_path = extract_leaf(a.source_root, scratch / "leaf.py") if a.source_root else a.leaf.resolve()
        return controller(load_leaf(leaf_path), leaf_path, scratch)

if __name__ == "__main__":
    raise SystemExit(main())
