"""Read one frozen M04 request on a freshly created synthetic Git repository."""
from __future__ import annotations

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from jarvis.core import canonical, digest
from jarvis.m04_plan import main as run_plan

from .owner_scenario import OBJECTIVE, TERMS, _prepare, _run_git, material, require

# This pin is set from the fixed fixture, not calculated from a supplied plan.
PIN = "b13d38134aa8a27f6d696d837b360e6a0c0a6cbd4296bb0e43557af9bf88b357"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="show the fixture's structured receipt")
    options = parser.parse_args()
    with TemporaryDirectory(prefix="m04-plan-demo-") as directory:
        root = Path(directory).resolve()
        repo, commit, rows = _prepare(root, material())
        request = dict(schema="JARVIS-M04-OFFLINE-PLAN/1", repository="fahimahmedb/JARVIS",
                       mode="LOCAL_MAIN_ONLY", commit=commit, objective=OBJECTIVE,
                       sources=[dict(path=x["path"], blob=x["blob_oid"]) for x in rows],
                       queries=list(TERMS), minimum_contents=2, max_lines=5)
        raw = (canonical(request) + "\n").encode()
        require(digest(raw) == PIN, "fixture plan differs from its fixed pin")
        path = root / "request.json"
        path.write_bytes(raw)
        args = ["--repo-root", str(repo), "--plan", str(path), "--expected-plan-sha256", PIN]
        if not options.json:
            print("EXEMPLE SYNTHÉTIQUE : aucun document réel ni Oracle.")
            args.append("--texte")
        require(run_plan(args) == 0, "offline example refused")
        require(path.read_bytes() == raw and _run_git(repo, "rev-parse", "HEAD") == commit
                and not _run_git(repo, "status", "--porcelain"), "fixture mutated")
    require(not root.exists(), "temporary root not cleaned")


if __name__ == "__main__":
    main()
