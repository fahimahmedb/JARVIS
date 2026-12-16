import argparse
import json
import sqlite3
import sys
from pathlib import Path
from .core import Store, Refusal, SAFE_NAME

ROOT = Path(__file__).resolve().parent.parent
VAR = ROOT / "var"
FIXTURES = ROOT / "fixtures"


def dbpath(name):
    if not SAFE_NAME.fullmatch(name) or not name.endswith(".sqlite"):
        raise Refusal("DATABASE_NAME_NOT_ALLOWLISTED")
    if VAR.is_symlink():
        raise Refusal("VAR_SYMLINK_REFUSED")
    return VAR / name


def parser():
    p = argparse.ArgumentParser(description="JARVIS v0.1 : isolated synthetic pilot")
    p.add_argument("--db", default="state.sqlite", help="basename within var/")
    sp = p.add_subparsers(dest="command", required=True)
    for name in ("init", "seed", "status"):
        sp.add_parser(name)
    for name in ("stop", "resume"):
        sub = sp.add_parser(name)
        sub.add_argument("--project")
    for name in ("run-once", "run"):
        sub = sp.add_parser(name)
        sub.add_argument("--owner", default="local-worker")
        sub.add_argument("--mac-available", action="store_true", help="synthetic capability switch, not telemetry")
        if name == "run":
            sub.add_argument("--max-tasks", type=int, default=20)
    sub = sp.add_parser("unpark")
    sub.add_argument("capability", choices=("local", "mac"))
    sub = sp.add_parser("backup")
    sub.add_argument("destination")
    sub = sp.add_parser("restore")
    sub.add_argument("source")
    sub.add_argument("destination")
    return p


def execute(args):
    path = dbpath(args.db)
    if args.command == "init":
        VAR.mkdir(mode=0o700, exist_ok=True)
        with Store(path, FIXTURES, create=True):
            return {"status": "INITIALIZED", "database": path.name}
    if args.command == "restore":
        with Store(dbpath(args.source), FIXTURES) as source:
            destination = source.backup(dbpath(args.destination))
        return {"status": "RESTORED_TO_NEW_DATABASE", "database": destination.name}
    with Store(path, FIXTURES) as store:
        if args.command == "seed":
            manifest = json.loads((FIXTURES / "manifest.json").read_text())
            return {"status": "SEEDED", "results": [store.submit(**item) for item in manifest]}
        if args.command == "status":
            return store.status()
        if args.command in ("stop", "resume"):
            store.stop(args.project, args.command == "stop")
            return {"status": args.command.upper(), "project": args.project}
        if args.command == "unpark":
            return {"status": "CAPABILITY_RESTORED", "tasks": store.unpark(args.capability)}
        if args.command == "backup":
            destination = store.backup(dbpath(args.destination))
            return {"status": "BACKUP_VERIFIED", "database": destination.name}
        available = ("local", "mac") if args.mac_available else ("local",)
        if args.command == "run-once":
            return store.run_once(args.owner, available)
        if args.command == "run":
            if not 1 <= args.max_tasks <= 100:
                raise Refusal("TASK_LIMIT_OUT_OF_RANGE")
            results = []
            for _ in range(args.max_tasks):
                result = store.run_once(args.owner, available)
                results.append(result)
                if result["status"] in ("STOP", "IDLE_NO_ADMISSIBLE_WORK"):
                    break
            return {"status": "BOUNDED_RUN_FINISHED", "results": results}
        raise Refusal("UNKNOWN_COMMAND")


def main():
    try:
        result = execute(parser().parse_args())
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (Refusal, sqlite3.Error, OSError, ValueError, TypeError) as exc:
        print(json.dumps({"status": "BLOCK", "reason": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
