"""Generate an offline, read-only view from Git objects at a reviewed commit."""

import hashlib
import json
from pathlib import Path
import subprocess

REVISION = "0ce20a7d6bd8dbca76aa5f990f3fb2441409b0e7"
EVIDENCE = "evidence/oracle/conversation-2026-12-23/README.md"
ROOT = Path(__file__).resolve().parent


def read_blob(name):
    return (
        subprocess.check_output(["git", "show", f"{REVISION}:{name}"], cwd=ROOT)
        .decode("utf-8")
        .splitlines()
    )


def freeze():
    roadmap = read_blob("ROADMAP.md")
    evidence = read_blob(EVIDENCE)
    rows = {}
    for number in range(1, 7):
        role = f"M{number:02}"
        prefix = f"| {role} |"
        criteria = [line for line in roadmap if line.startswith(prefix)]
        results = [line for line in evidence if line.startswith(prefix)]
        if len(criteria) != 2 or len(results) != 1:
            raise ValueError(f"Unexpected source layout for {role}")
        if role == "M06":
            criteria.extend(line for line in roadmap if line.startswith("| L12 |"))
            results.extend(
                line
                for line in evidence
                if line.startswith(("- Restauration", "- Mesure"))
            )
        rows[role] = [
            {"name": f"{path}@{REVISION}", "text": "\n".join(lines)}
            for path, lines in (("ROADMAP.md", criteria), (EVIDENCE, results))
        ]
    raw = json.dumps(rows, ensure_ascii=False, indent=2).encode()
    (ROOT / "roadmap.json").write_bytes(raw)
    (ROOT / "revision.py").write_text(
        f'REVISION = "{REVISION}"\nSHA256 = "{hashlib.sha256(raw).hexdigest()}"\n'
    )


if __name__ == "__main__":
    freeze()
