"""Private operator CLI. Never starts an inference, accepts a proposal or grants access."""

import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import time

import workshop
import skills_runtime as runtime


def check(db, home):
    policy = db.execute("SELECT * FROM policy WHERE id=1").fetchone()
    enabled = bool(
        policy["enabled"]
        and policy["until"] > time.time()
        and not (home / "STOP").exists()
    )
    active = {}
    epoch = policy["epoch"]
    for entry in db.execute("SELECT * FROM releases").fetchall():
        key = entry["trial"]
        workshop.require(
            entry["epoch"] == epoch and re.fullmatch("[0-9a-f]{32}", key),
            "Registre incohérent",
        )
        row = workshop.get(db, epoch, key)
        workshop.require(
            row["status"] == "live" and row["target"] == entry["target"],
            "État incohérent",
        )
        plan, report = workshop.verify(row, db)
        workshop.require(
            workshop.preview(plan)[1] == report["stage_hash"], "Aperçu incohérent"
        )
        cmd = ["/usr/bin/git", "--git-dir=" + str(home / "skills.git")]

        def git(*args):
            return subprocess.run(
                cmd + list(args),
                capture_output=True,
                timeout=4,
                check=True,
                text=True,
                env={
                    "PATH": "/usr/bin:/bin",
                    "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": "/dev/null",
                },
            ).stdout

        commit = git("rev-parse", "--verify", "refs/heads/trial/" + key).strip()
        workshop.require(
            commit == report["commit"]
            and git("cat-file", "blob", commit + ":skill.json") == runtime.encode(plan),
            "Archive incohérente",
        )
        active[entry["target"]] = key
    workshop.require(
        len(active)
        == db.execute("SELECT count(*) FROM trials WHERE status='live'").fetchone()[0],
        "Version orpheline",
    )
    return dict(
        enabled=enabled, integrity=True, versions=active, build=runtime.release_id()
    )


def operate(home, undo=None):
    if undo and not re.fullmatch("[0-9a-f]{32}", undo):
        raise ValueError("Identifiant invalide")
    mode = "rw" if undo else "ro"
    uri = (home / "control.db").resolve().as_uri() + "?mode=" + mode
    with contextlib.closing(sqlite3.connect(uri, uri=True, timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        if undo:
            db.execute("BEGIN IMMEDIATE")
            epoch = db.execute("SELECT epoch FROM policy WHERE id=1").fetchone()[0]
            workshop.decide(db, epoch, dict(action="undo", id=undo))
            return {"withdrawn": undo}
        db.execute("BEGIN")
        return check(db, home)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--undo", metavar="TRIAL")
    args = parser.parse_args()
    home = Path(os.environ.get("JARVIS_HOME", runtime.BASE.parent / "conversation"))
    print(json.dumps(operate(home, args.undo)))
