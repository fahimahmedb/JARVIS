#!/usr/bin/env python3
"""Compose the ordinary service and the integrated M04 offline reader on copied material.

This is a DEV qualification seam. It does NOT supply runtime authority, an on-host
producer, a confirmed native consumer, or a permanent source of JARVIS missions.
"""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

PIN = "f4c015a33d55eaba33e0dae5d721d2738740f29a"
PIN_DOCS = {
    "ROADMAP.md": "5acf037462fd33c29af5c11c6bb14769a6a65a80",
    "MANDAT.md": "7e70cc8ad2c11bf31135ba49f27c8f24862b2224",
}
PIN_MODULES = {
    "core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
    "memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
    "owner_document.py": "d799b845013d5b5e3c98d4a777f6da9523e5ee24",
    "github_document.py": "13b895e77c469aac565068a063cf4ee0d8c9cd27",
    "model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
}
ENTRY_SHA256 = "e8e9de8cc31bd82b9f168aa2b7d7581659276d219fe4ad1f2971c3b28ca64b08"
QUERIES = ("M03", "INT01")
SCOPE = "jarvis-ordinary-document-copy"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\x00" + data).hexdigest()


def correlate(receipts, findings):
    paths = {i["path"] for i in findings["sources"]}
    if paths != set(receipts) or paths != set(PIN_DOCS):
        raise ValueError("SCOPE_MISMATCH")
    output = []
    for item in findings["sources"]:
        path = item["path"]
        result = receipts[path]
        evidence = result.get("receipt") or {}
        claimant = evidence.get("input")
        if (result["status"] != "DONE_VERIFIED" or item["blob"] != PIN_DOCS[path]
            or result["generation"] < 1 or evidence.get("op") != "sha256"
            or claimant != path or item["sha256"] != evidence.get("source_sha256")
            or item["sha256"] != evidence.get("result") or item["sha256"] != evidence.get("expected")
            or item["bytes"] != evidence.get("source_bytes") or item["coverage"] != "COMPLETE_VERIFIED"):
            raise ValueError("RECEIPT_SCOPE_OR_HASH_MISMATCH")
        scanned = item["search"]
        output.append({
            "path": path, "blob": item["blob"], "source_sha256": item["sha256"], "bytes": item["bytes"],
            "task_id": result["task_id"], "generation": result["generation"],
            "search": scanned,
        })
    return {"scope": SCOPE, "commit": PIN, "status": "PINNED_COPY_DOCUMENT_READ",
            "model_used": False, "runtime_authority": "NOT_ESTABLISHED", "sources": output}


def run(repo_copy, package, capture):
    sys.path.insert(0, str(repo_copy))
    for name, pin in PIN_MODULES.items():
        assert blob((repo_copy / "jarvis" / name).read_bytes()) == pin, name
    assert sha(package.read_bytes()) == ENTRY_SHA256
    from jarvis.core import Refusal
    from jarvis.memory import DocumentGrant, valid_document_query
    from jarvis.owner_document import capture_reader, inspect_documents
    assert all(valid_document_query(q) for q in QUERIES)
    grant = DocumentGrant(SCOPE, PIN, tuple(PIN_DOCS.items()))
    blocked = []
    def audit(event, info):
        if (event.startswith("socket.") or event == "os.system"
                or (event == "subprocess.Popen" and str(info[0]) not in {sys.executable, "/usr/bin/dpkg-deb"})):
            blocked.append(event)
            raise RuntimeError("DEV_NO_NETWORK_OR_SHELL")
    sys.addaudithook(audit)
    def inspect(root=capture, queries=QUERIES):
        return inspect_documents(capture_reader(root, grant), grant,
                                 mode="HISTORICAL_CAPTURE_ONLY", queries=queries, limit=2)
    records = []
    with tempfile.TemporaryDirectory(prefix="ordinary-real-copy-") as tmp:
        base = Path(tmp).resolve()
        source_root = base / "package"
        # This extracts files to the disposable directory. No hooks or units run.
        subprocess.run(["/usr/bin/dpkg-deb", "--extract", str(package), str(source_root)], check=True)
        py = source_root / "usr/lib/jarvis-ordinary/ordinary.py"
        state = base / "state"
        state.mkdir(mode=0o700)
        def command(*args, expected=0):
            p = subprocess.run([sys.executable, "-IBS", str(py), "--state", str(state), *args],
                               capture_output=True, timeout=16, check=False)
            if p.returncode != expected:
                raise RuntimeError("ORDINARY_CLI_RESULT_MISMATCH")
            return json.loads(p.stdout)
        boot = command("init")
        assert boot["status"] == "INITIALIZED" and command("wake")["status"] == "DONE_VERIFIED"
        ids = {}
        # The connector copy was prepared for this assay by an explicit trusted reader,
        # not produced or fetched on Oracle by this worker.
        for name, pin in PIN_DOCS.items():
            raw = base64.b64decode("".join(json.loads((capture / ("github-real-blob-"+pin+".json")).read_text())["content"].split()), validate=True)
            assert blob(raw) == pin
            target = state / "inputs" / name
            target.write_bytes(raw)
            target.chmod(0o600)
            ids[name] = command("submit", "sha256", name, sha(raw), sha(raw))["task_id"]
        # The local producer is already closed; separate actual worker processes
        # can reserve and finalize exactly one request per wake.
        assert command("status")["counts"]["PENDING"] == 2
        observed = {command("wake")["task_id"] for _ in PIN_DOCS}
        assert observed == set(ids.values()) and command("wake")["status"] == "IDLE"
        receipts = {name: command("receipt", ident) for name, ident in ids.items()}
        findings = inspect()
        assert findings["model_used"] is False and findings["mission_qualified"] is False
        product = correlate(receipts, findings)
        records.append("two_real_project_files_yield_bound_local_find_receipts")
        assert all(any(search["matching_lines"] > 0 for search in p["search"]) for p in product["sources"])
        bad = dict(receipts)
        bad["ROADMAP.md"] = receipts["MANDAT.md"]
        try:
            correlate(bad, findings)
            raise AssertionError("MIXED_SCOPE_ACCEPTED")
        except ValueError as e:
            assert str(e) == "RECEIPT_SCOPE_OR_HASH_MISMATCH"
            records.append("other_path_receipt_refused")
        broken = base / "broken"
        broken.mkdir()
        for f in capture.iterdir():
            data = f.read_bytes()
            if "github-real-blob-" + PIN_DOCS["MANDAT.md"] in f.name:
                envelope = json.loads(data)
                raw = base64.b64decode("".join(envelope["content"].split()), validate=True)
                envelope["content"] = base64.b64encode(raw[::-1]).decode("ascii")
                data = json.dumps(envelope).encode()
            (broken / f.name).write_bytes(data)
        try:
            inspect(broken)
            raise AssertionError("MUTATED_BLOB_ACCEPTED")
        except Refusal:
            records.append("changed_capture_bytes_refused")
        assert not blocked
        # Keep the useful report privately if run locally. In the proof printed
        # here keep reference and counts only, not lines of internal discussion.
        return {"scope": SCOPE, "commit": PIN, "mode": "CLOSED_REAL_PROJECT_COPY",
                "observations": records,
                "results": [{**{k: v for k, v in doc.items() if k != "search"},
                             "queries":[{"query": r["query"], "matching_lines": r["matching_lines"],
                                         "evidence_sha256": sha(json.dumps(r,sort_keys=True,ensure_ascii=False).encode())}
                                        for r in doc["search"]]}
                            for doc in product["sources"]],
                "runtime_producer": "NOT_ADMITTED", "external_effects": 0, "oracle_writes": 0}


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: verify-useful-document-copy.py TRUSTED_CHECKOUT EXACT_DEB PINNED_CAPTURE_DIR")
    print(json.dumps(run(*(Path(p).resolve() for p in sys.argv[1:])), indent=2, ensure_ascii=False))
