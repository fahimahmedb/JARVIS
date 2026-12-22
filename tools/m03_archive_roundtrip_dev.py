"""Cross-process readback of synthetic service results, with no replay path.

Run from repository root: python3 -S -B -m tools.m03_archive_roundtrip_dev
Opens only scratch state created by this command. No external input.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from jarvis.core import Store, canonical, digest
from jarvis.m06_archive import ARCHIVE_FIELDS, compare_quarantined_copy
from jarvis.m06_review import ReviewError
from tools.m03_autonomy_dev import Scenario


def _check_fixture_copy(root, anchor, *, permitted, foreign=None):
    """Used only by the scratch subprocess with independently retained inputs."""
    permitted = tuple(permitted)
    path = root / "quarantined" / "copy.sqlite"
    assert root.name.startswith("jarvis-d04-transfer-") and quarantine_root(root)
    with Store(path, root / "empty") as copy:
        before = copy.status()
        observed = []

        def observe(expected_anchor, grant):
            def current(project, task_id):
                observed.append((project, task_id))
                if (project, task_id) != permitted:
                    return None
                return dict(expected_anchor, stop=False, authority_current=grant, quarantined=True,
                            lease_invalidated=True, post_snapshot_effects="RECONCILED")
            return current

        def compare(expected_anchor, grant=True, *, scope=None):
            p, t = permitted if scope is None else scope
            try:
                result = compare_quarantined_copy(copy, project=p, task_id=t,
                                                  current=observe(expected_anchor, grant))
            except ReviewError:
                return "REFUSED"
            if result != {"status": "DEV_ARCHIVE_MATCH_ONLY", "authority_granted": False,
                          "resume_allowed": False, "replay_allowed": False}:
                raise RuntimeError("ARCHIVE_MATCH_WITH_AUTHORITY")
            return result["status"]

        report = {"matching": compare(anchor), "no_permission": compare(anchor, False),
                  "wrong_attempt": compare(dict(anchor, attempt_id="f" * 64))}
        if foreign is not None:
            report["wrong_scope"] = compare(anchor, scope=tuple(foreign))
        if before != copy.status():
            raise RuntimeError("COPY_MUTATED")
        count = copy.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]
        if count != len(before["tasks"]) or not observed:
            raise RuntimeError("ARCHIVE_MISSING_CASES")
        return {"comparisons": report, "leases_in_copy": count, "held_keys": len(ARCHIVE_FIELDS),
                "scope": list(permitted), "writes_in_review": copy.db.total_changes,
                "dispatched": False, "replayed": False}


def quarantine_root(root):
    # The producer's checkout, workers and cache have been retired before this
    # read-only consumer opens its backup, with metadata separate on the pipe.
    return (not (root / "original").exists() and (root / "retired").is_dir()
            and (root / "empty").is_dir() and not list((root / "empty").iterdir())
            and not (root / "quarantined").is_symlink()
            and not (root / "quarantined" / "copy.sqlite").is_symlink())


def run():
    with tempfile.TemporaryDirectory(prefix="jarvis-d04-transfer-") as directory:
        root = Path(directory)
        original = root / "original"
        original.mkdir()
        (root / "quarantined").mkdir()
        (root / "empty").mkdir()
        s = Scenario(original)
        with s.store:
            batch = s.batch()
            steps = batch.advance()["steps"]
            chosen = steps[2]
            other = steps[0]
            assert chosen["project"] != other["project"]
            kwargs = {k: chosen[k] for k in ("project", "task_id")}
            anchor = batch.retain_archive_anchor(**kwargs, expected_archive_sha256=chosen["archive_sha256"])
            assert set(anchor) == set(ARCHIVE_FIELDS)
            assert all(t["status"] in {"BLOCK", "DONE_VERIFIED"} and t["lease_until"] is None
                       and t["owner"] is None for t in s.store.status()["tasks"])
            s.store.backup(root / "quarantined" / "copy.sqlite")
        original.rename(root / "retired")
        assert quarantine_root(root)
        copy = root / "quarantined" / "copy.sqlite"
        before = digest(copy.read_bytes())
        payload = dict(anchor=anchor, permitted=[chosen["project"], chosen["task_id"]],
                       foreign=[other["project"], other["task_id"]])
        code = ("import json,sys; from pathlib import Path; "
                "from tools.m03_archive_roundtrip_dev import _check_fixture_copy, canonical; "
                "print(canonical(_check_fixture_copy(Path(sys.argv[1]), **json.load(sys.stdin))))")
        result = subprocess.run([sys.executable, "-S", "-B", "-c", code, str(root)], input=canonical(payload),
                                capture_output=True, text=True, timeout=30, check=True)
        proof = json.loads(result.stdout)
        if proof["writes_in_review"] != 0 or digest(copy.read_bytes()) != before:
            raise RuntimeError("COPY_CHANGED")
        if proof["comparisons"] != {"matching": "DEV_ARCHIVE_MATCH_ONLY", "no_permission": "REFUSED",
                                    "wrong_attempt": "REFUSED", "wrong_scope": "REFUSED"}:
            raise RuntimeError("UNEXPECTED_COPY_REVIEW")
        return dict(proof, digest_after=before, reviewed_in_separate_process=True, fresh_authority=False)


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(canonical(run()))
