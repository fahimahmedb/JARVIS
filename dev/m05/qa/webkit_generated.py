"""Generate the four DEV views and exercise newly generated HTML in desktop macOS WebKit."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
VIEWS = ("tournee", "mission", "comparaison", "copie")
SCHEMA = "M05-GENERATED-WEBKIT/1"


def pack():
    output = {"schema": SCHEMA, "fixtures": {}}
    for view in VIEWS:
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(HERE.parent / "preview_offline.py"),
             "--vue", view],
            cwd=REPO, check=False, stdin=subprocess.DEVNULL, capture_output=True, timeout=100,
        )
        raw = result.stdout
        if result.returncode or result.stderr or not 1 <= len(raw) <= 65536:
            raise RuntimeError(f"No complete fresh DEV fixture: {view}. No render attempted.")
        output["fixtures"][view] = {
            "html": raw.decode("utf-8"),
            "git_blob": hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest(),
        }
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emit", action="store_true", help="Output synthetic transport JSON without rendering.")
    args = parser.parse_args()
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode and __debug__):
        raise RuntimeError("Run with python3 -I -S -B.")
    if not args.emit and sys.platform != "darwin":
        raise RuntimeError("Use --emit on this machine, then generated-json on macOS.")
    transport = pack()
    encoded = json.dumps(transport, ensure_ascii=False).encode("utf-8")
    if args.emit:
        sys.stdout.buffer.write(encoded)
        return
    result = subprocess.run(
        ["/usr/bin/osascript", "-l", "JavaScript", str(HERE / "webkit_macos.js"), "generated-json"],
        cwd=REPO, input=encoded, capture_output=True, check=False, timeout=180,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace").strip() or "WebKit did not return a result.")
    rows = json.loads(result.stdout)
    expected = {(name, width) for name in (*VIEWS, "overflow_control") for width in (320, 393, 430)}
    if not isinstance(rows, list) or set((row["name"], row["width"]) for row in rows) != expected or len(rows) != len(expected) or not all(row["pass"] is True for row in rows):
        raise RuntimeError("Missing or failed browser result.")
    data = {"schema": SCHEMA, "fixture_git_blobs": {k: v["git_blob"] for k, v in transport["fixtures"].items()}, "checks": rows}
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as err:
        sys.exit(str(err))
