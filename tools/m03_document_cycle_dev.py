"""One reproducible, offline DEV service call; no live input, token or server.

Run from repository root with: python3 -B -m tools.m03_document_cycle_dev
Add --compare to change the queries; --html or --brief-html prints a single page.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from jarvis.core import Store, canonical, digest
from jarvis.document_bundle_fixture import Authorization, POLICY, encoded, oid
from jarvis.memory import GitMemory
from jarvis.supervisor import Supervisor

A, B, C = "docs/a.txt", "evidence/b.txt", "brief.txt"
SOURCES = {
    A: b"alpha shared proof\n" + b"x" * (17000 - 19),
    B: b"alpha shared proof\n" + b"x" * (17000 - 19),
    C: b"gamma unique proof\n" + b"y" * (80 - 19),
}
QUERIES = {A: ["alpha", "ABSENT_A"], B: ["alpha", "ABSENT_B"], C: ["gamma", "ABSENT_C"]}


def git(repo, *args):
    env = dict(PATH=os.defpath, LANG="C", LC_ALL="C", HOME=str(repo.parent),
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
               GIT_AUTHOR_DATE="2000-01-01T00:00:00+00:00", GIT_COMMITTER_DATE="2000-01-01T00:00:00+00:00")
    subprocess.run(["git", "-c", "protocol.allow=never", "-c", "core.hooksPath=/dev/null",
                    "-c", "user.name=Fixture", "-c", "user.email=fixture@local.invalid", *args],
                   cwd=repo, env=env, check=True, timeout=5, capture_output=True)


class Scenario:
    """Fixture authority in the controller, separate from the M04 result packet."""

    def __init__(self, base, *, op="sha256"):
        self.repo = base / "repos" / "alpha"
        self.repo.mkdir(parents=True)
        self.cache = base / "cache"
        self.cache.mkdir()
        self.db = base / "state.sqlite"
        git(self.repo, "init", "-q", "-b", "main")
        for path, data in SOURCES.items():
            f = self.repo / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
        expected = digest(SOURCES[C]) if op == "sha256" else len(SOURCES[C].splitlines())
        spec = dict(op=op, name=C, expected=expected, source_sha=digest(SOURCES[C]),
                    label="local source", priority=1, capability="local")
        (self.repo / "jarvis.json").write_text(json.dumps({"project": "alpha", "tasks": [spec]}))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "synthetic alpha")
        self.memory = GitMemory(self.repo.parent, "alpha", "alpha")
        self.store = Store(self.db, self.cache, create=True)
        self.sup = Supervisor(self.store, [self.memory])
        self.admission = self.sup.admit_next()
        if self.admission["status"] != "ADMITTED":
            self.store.close()
            raise RuntimeError("DEV_ADMISSION_FAILED")
        self.task = self.admission["task_id"]
        self.head = self.memory.head()
        self.auth = self.authorize()

    def authorize(self, version=1, queries=None):
        rows = [dict(path=p, blob_oid=oid(raw), sha256=digest(raw),
                     queries=(QUERIES if queries is None else queries)[p]) for p, raw in SOURCES.items()]
        request = encoded(dict(task="D04-v1", objective="Observe the three distinct path-bound proofs",
                               manifest=rows))
        envelope = encoded(dict(project="alpha", task_id=self.task, request_origin="fixture-only",
                                objective_version=version, commit=self.head, citation_policy=POLICY,
                                sources=rows, manifest_blob=oid(encoded(rows)), request_digest=digest(request)))
        return Authorization(request, envelope)

    def resolve(self, project, task):
        if (project, task) == ("alpha", self.task):
            return self.auth
        return None

    def order(self, path=A):
        from jarvis.document_service import FixtureMission
        return FixtureMission(project="alpha", task_id=self.task, selected_path=path,
                              objective_version=json.loads(self.auth.envelope)["objective_version"],
                              request_digest=digest(self.auth.request), envelope_sha256=digest(self.auth.envelope),
                              resolve=self.resolve, minimum_contents=2, compare_all=True)

    def call(self, path=A):
        return self.sup.cycle(fixture_mission=self.order(path))

    def events(self):
        return [r[0] for r in self.store.db.execute(
            "SELECT kind FROM events WHERE task_id=? ORDER BY seq", (self.task,))]


def run(*, compare=False, capture=False):
    from jarvis.document_service import read_fixture_receipt
    with tempfile.TemporaryDirectory(prefix="jarvis-d04-dev-") as directory:
        s = Scenario(Path(directory))
        with s.store:
            if compare:
                s.auth = s.authorize(queries={A: ["proof", "alpha", "gamma", "delta"],
                                              B: ["proof", "alpha"], C: ["proof", "gamma", "delta"]})
            result = s.call()
            if result["execution"]["status"] != "DONE_VERIFIED":
                raise RuntimeError("DEV_FIXTURE_NOT_VERIFIED")
            proof = result["document_observation"]
            markup = result["consultation"]
            if digest(markup.encode()) != proof["html_sha256"]:
                raise RuntimeError("DEV_RENDER_DIGEST_MISMATCH")
            events = s.events()
        with Store(s.db, s.cache) as reopened:
            readback = read_fixture_receipt(reopened, s.task, expected_anchor=proof["archive_sha256"])
            if readback["attempt_id"] != proof["attempt_id"] or events.count("LEASED") != 1:
                raise RuntimeError("DEV_READBACK_MISMATCH")
        report = {"source_commit": s.head, "events": events, "local_check": result["execution"],
                  "service": proof, "readback": readback, "brief": result["brief"]}
        if capture:
            return report, markup, result["brief_html"]
        return report, markup


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--html", action="store_true", help="print the offline fixture preview, not a live page")
    output.add_argument("--brief-html", action="store_true", help="print the offline comparison, not a live page")
    parser.add_argument("--compare", action="store_true", help="use synthetic cross-document questions")
    args = parser.parse_args()
    report, html, brief_html = run(compare=args.compare, capture=True)
    if args.html or args.brief_html:
        print(brief_html if args.brief_html else html, end="")
    else:
        print(canonical(report))
