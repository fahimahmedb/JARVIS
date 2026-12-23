"""One-command qualification harness for Oracle ARM (disposable profile, never touches production)."""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent


def run_unit_suite() -> dict:
    env = dict(os.environ)
    hermes = ROOT / "hermes"
    deps = ROOT / "deps"
    py_paths = [str(BASE)]
    if hermes.is_dir():
        py_paths.append(str(hermes))
    if deps.is_dir():
        py_paths.append(str(deps))
    if env.get("PYTHONPATH"):
        py_paths.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(py_paths)
    t0 = time.monotonic()
    proc = subprocess.run(
        [sys.executable, "-BS", "-m", "unittest", "discover", "-s", str(BASE), "-p", "test_*.py", "-v"],
        env=env,
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    elapsed = round(time.monotonic() - t0, 3)
    tail = (proc.stdout + "\n" + proc.stderr).strip().splitlines()[-15:]
    return {"rc": proc.returncode, "seconds": elapsed, "tail": tail}


def run_live_qwen(repo_path: Path) -> dict:
    import chat
    import p0_missions as pm

    with tempfile.TemporaryDirectory(prefix="jarvis-qual-live-") as tmp:
        home = Path(tmp) / "conversation"
        orig_home = chat.HOME
        chat.HOME = home
        try:
            chat.admin("init")
            info = pm.register_project(home, "jarvis", repo_path)
            commit = info["head"]
            missions = [
                f"/mission jarvis@{commit} Quels sont les critères ouverts de M06 et la règle de budget ?",
                f"/mission jarvis@{commit} Quel est le statut de M05 dans le bilan du 23 décembre ?",
                f"/mission jarvis@{commit} Quel est l'état live de systemd sur Oracle si non présent dans Git ?",
            ]
            results = []
            with chat.open_persistence(chat.profile_scope(home=home / "hermes"), eager=True) as chat.STORE:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    chat.admin("pair")
                with chat.tx() as db:
                    tok = chat.login(db, buf.getvalue().strip())
                for q in missions:
                    cid, tid = secrets.token_hex(16), secrets.token_hex(16)
                    with chat.tx() as db:
                        chat.submit(db, chat.authorize(db, tok), {"cid": cid, "tid": tid, "question": q, "docs": []})
                    t0 = time.monotonic()
                    ok = chat.process(check_model=True)
                    dt = round(time.monotonic() - t0, 3)
                    with chat.tx() as db:
                        (turn,) = chat.display(db, chat.authorize(db, tok), cid)["turns"]
                    rcpt = turn.get("receipt", {})
                    results.append(
                        {
                            "processed": ok,
                            "status": turn["status"],
                            "seconds": dt,
                            "model": rcpt.get("model"),
                            "model_evidence": rcpt.get("model_evidence"),
                            "model_calls": rcpt.get("model_calls"),
                            "p0_status": rcpt.get("p0_status"),
                            "p0_receipt_sha256": rcpt.get("p0_receipt_sha256"),
                            "verifier_verdict": rcpt.get("verifier_verdict"),
                            "verifier_issues": rcpt.get("verifier_issues"),
                            "answer_sha256": rcpt.get("answer_sha256"),
                            "citations": len(rcpt.get("citations", [])),
                        }
                    )
            return {"commit": commit, "missions": results}
        finally:
            chat.HOME = orig_home


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live-qwen", action="store_true", help="Run 3 real missions against local qwen.sock")
    parser.add_argument("--repo", default=str(BASE.parents[1]), help="Path to read-only JARVIS Git repo")
    parser.add_argument("--out", default="", help="Optional JSON receipt output path")
    args = parser.parse_args()

    receipt = {
        "utc": int(time.time()),
        "python": sys.version.split()[0],
        "unit_suite": run_unit_suite(),
        "live_qwen": None,
    }
    if receipt["unit_suite"]["rc"] == 0 and args.live_qwen:
        sock = ROOT / "qwen.sock"
        if not sock.exists():
            receipt["live_qwen"] = {"status": "SKIPPED_NO_QWEN_SOCK", "path": str(sock)}
        else:
            receipt["live_qwen"] = run_live_qwen(Path(args.repo))

    raw = json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True)
    if args.out:
        out_path = Path(args.out)
        out_path.write_text(raw + "\n", encoding="utf-8")
    print(raw)
    return 0 if receipt["unit_suite"]["rc"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
