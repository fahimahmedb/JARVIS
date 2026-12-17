"""Seven synthetic documents, no project access and no operation outside DEV.

Oracle frozen before observation: four distinct texts have the literal ADMIS,
three have REFUSÉ, none have REPORTÉ. A majority must not hide a conflict.
"""
from __future__ import annotations

SHAPES = (("MANDAT.md", 9167), ("ROADMAP.md", 9702), ("ETAT.md", 183581),
          ("docs/oracle/reuse/CAPABILITES.md", 13688), ("docs/lot-06/03_SFD.md", 1219),
          ("evidence/lot-06/DELIVERY.md", 559), ("evidence/lot-06/tests-focused.log", 565))
TERMS = ("L06=ADMIS", "L06=REFUSÉ", "L06=REPORTÉ", "L06")
OBJECTIVE = ("Repérer les mentions divergentes de L06 dans les sept pièces fictives. "
             "Conserver les deux lectures, même si l'une apparaît plus souvent. "
             "Aucune autorisation, décision métier ou clôture ne découle d'une mention.")
MINIMUM = 2


def _padding(size):
    full, extra = divmod(size, 80)
    return (b"." * 79 + b"\n") * full + (b"." * (extra - 1) + b"\n" if extra else b"")


def material():
    """Generate the bytes in memory, never open any of the named files."""
    data = {}
    for number, (path, size) in enumerate(SHAPES, start=1):
        marker = TERMS[1] if number in (3, 4, 5) else TERMS[0]
        line = f"Pièce fictive {number} : lecture contrôlée, mention {marker} pour cette maquette.\n".encode()
        # The negative marker in ETAT straddles the last page boundary. É would
        # straddle the nominal cut, so the real UTF-8 cut must move back one byte.
        start = (11 * 16384 - 1 - line.index("É".encode()) if path == "ETAT.md"
                 else size - len(line))
        data[path] = _padding(start) + line + _padding(size - start - len(line))
        if len(data[path]) != size:
            raise ValueError("Invalid synthetic size")
    return data


def _run_git(repo, *args):
    import os
    import subprocess
    env = dict(PATH=os.defpath, LANG="C", GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL="/dev/null", GIT_TERMINAL_PROMPT="0",
               GIT_AUTHOR_DATE="2000-01-01T00:00:00+00:00",
               GIT_COMMITTER_DATE="2000-01-01T00:00:00+00:00")
    return subprocess.check_output(
        ["git", "-c", "protocol.allow=never", "-c", "core.hooksPath=/dev/null",
         "-c", "user.name=Fixture", "-c", "user.email=fixture@local.invalid", *args],
        cwd=repo, env=env, text=True, timeout=10).strip()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _prepare(root, data):
    import json
    from hashlib import sha256
    repo = root / "synthetic"
    repo.mkdir()
    _run_git(repo, "init", "-q", "-b", "main")
    for path, content in data.items():
        dest = repo / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
    anchor = sha256(data["ETAT.md"]).hexdigest()
    task = dict(op="sha256", name="ETAT.md", source_sha=anchor, expected=anchor,
                label="Synthetic seven-source review", priority=1, capability="local")
    (repo / "jarvis.json").write_text(json.dumps(dict(project="JARVIS", tasks=[task])), encoding="utf-8")
    _run_git(repo, "add", "-A")
    _run_git(repo, "commit", "-qm", "Synthetic D04; not an actual project")
    commit = _run_git(repo, "rev-parse", "HEAD")
    rows = [dict(path=p, blob_oid=_run_git(repo, "rev-parse", "HEAD:" + p),
                 sha256=sha256(raw).hexdigest(), queries=list(TERMS)) for p, raw in data.items()]
    return repo, commit, rows


def _pilot(repo, commit, rows):
    import io
    import json
    from contextlib import redirect_stdout
    from jarvis.owner_document import main
    args = ["--repo-root", str(repo), "--commit", commit, "--minimum-contents", str(MINIMUM)]
    for row in rows:
        args.extend(("--source", row["path"] + "=" + row["blob_oid"]))
    for literal in TERMS:
        args.extend(("--find", literal))
    out = io.StringIO()
    with redirect_stdout(out):
        require(main(args) == 0, "offline pilot refused")
    packet = json.loads(out.getvalue())
    require(packet["mode"] == "LOCAL_MAIN_ONLY" and packet["mission_qualified"] is False
            and packet["total_bytes"] == 218481, "wrong manual scope")
    etat = packet["sources"][2]
    match, = etat["search"][1]["matches"]
    require(match["pages"] == [10, 11], "accent lost across page boundary")
    return packet["literal_brief"]


def _cycle(root, repo, commit, rows):
    from jarvis.core import Store, digest
    from jarvis.document_bundle_fixture import Authorization, POLICY, encoded, oid
    from jarvis.document_service import FixtureMission, read_fixture_receipt
    from jarvis.memory import GitMemory
    from jarvis.supervisor import Supervisor

    cache = root / "cache"
    cache.mkdir()
    memory = GitMemory(root, repo.name, "JARVIS")
    with Store(root / "fixture.sqlite", cache, create=True) as db:
        runner = Supervisor(db, [memory])
        admission = runner.admit_next()
        require(admission["status"] == "ADMITTED", "no synthetic admission")
        task = admission["task_id"]
        request = encoded(dict(task="D04-v1", objective=OBJECTIVE, manifest=rows))
        envelope = encoded(dict(project="JARVIS", task_id=task, request_origin="fixture-only",
                                objective_version=1, commit=commit, citation_policy=POLICY,
                                sources=rows, manifest_blob=oid(encoded(rows)), request_digest=digest(request)))
        auth = Authorization(request, envelope)

        def resolve(project, task_id):
            require((project, task_id) == ("JARVIS", task), "wrong synthetic subject")
            return auth

        order = FixtureMission(project="JARVIS", task_id=task, selected_path="ETAT.md",
                               objective_version=1, request_digest=digest(request),
                               envelope_sha256=digest(envelope), resolve=resolve,
                               minimum_contents=MINIMUM, compare_all=True)
        result = runner.cycle(fixture_mission=order)
        proof = result["document_observation"]
        require(result["execution"]["status"] == "DONE_VERIFIED"
                and proof["status"] == "DEV_REVIEWED_PREVIEW_RENDERED",
                "synthetic service withheld: " + proof.get("stage", "release"))
        require(proof["observations"] == 25 and proof["path_count"] == proof["cited_paths"] == 7
                and proof["selected_path"] == "ETAT.md" and proof["compare_all"] is True
                and proof["authority_granted"] is False
                and proof["live_mission_finish"] == "NOT_EXECUTED", "wrong review scope")
        brief = result["brief"]
        require(digest(encoded(brief)) == proof["brief_sha256"]
                and digest(result["consultation"].encode()) == proof["html_sha256"]
                and digest(result["brief_html"].encode()) == proof["brief_html_sha256"]
                and brief["attempt_id"] == proof["attempt_id"]
                and brief["review_sha256"] == proof["review_sha256"], "delivery mismatch")
        require(brief["request_digest"] == digest(request) and brief["task_id"] == task,
                "reviewed different request")
        require(len(brief["path_reviews"]) == 7 and all(
            r["status"] == "BOUND_TEXT_ONLY" and r["citation_sha256"] for r in brief["path_reviews"]),
            "incomplete path reviews")
        view = result["consultation"]
        require("Pièce fictive 3" in view and "Ligne 2254," in view and
                all(f"Pièce fictive {n}" not in view for n in (1, 2, 4, 5, 6, 7)),
                "wrong rendered document")
        sections = result["brief_html"].split("<article>")[1:]
        for section, term, n in zip(sections, TERMS, (4, 3, 0, 7), strict=True):
            require(term in section and f"<strong>{n} sur 7</strong>" in section,
                    "incorrect HTML comparison")
        events = [row[0] for row in db.db.execute(
            "SELECT kind FROM events WHERE task_id=? ORDER BY seq", (task,))]
        require(events == ["SUBMITTED", "LEASED", "D04_FIXTURE_ATTEMPT",
                           "D04_FIXTURE_BUNDLE_BOUND", "D04_FIXTURE_REVIEWED",
                           "D04_FIXTURE_RENDERED", "DONE_VERIFIED"]
                and db.status()["tasks"][0]["attempts"] == 1, "unexpected lifecycle")
    with Store(root / "fixture.sqlite", cache) as reopened:
        receipt = read_fixture_receipt(reopened, task, expected_anchor=proof["archive_sha256"])
        require(receipt["status"] == "DEV_ARCHIVE_MATCH_ONLY"
                and receipt["attempt_id"] == brief["attempt_id"]
                and receipt["review_sha256"] == brief["review_sha256"]
                and receipt["authority_granted"] is receipt["resume_allowed"]
                is receipt["replay_allowed"] is False, "wrong archived attempt")
    return brief, proof


def _evaluate(brief, commit, data):
    require(brief["commit"] == commit and brief["project"] == "JARVIS"
            and brief["paths"] == brief["distinct_contents"] == 7
            and brief["minimum_distinct_contents"] == MINIMUM
            and brief["semantic_claim"] == brief["independence"] == "UNKNOWN"
            and brief["authority_granted"] is False, "wrong evidence scope")
    from jarvis.m04_comparison import compare_fr
    rendered = compare_fr(brief)
    require(rendered.startswith("À rapprocher") and commit in rendered,
            "minority observation was lost")
    for finding, term, count in zip(brief["findings"], TERMS, (4, 3, 0, 7), strict=True):
        expected = [p for p, raw in data.items() if term.encode() in raw]
        require(finding["query"] == term and finding["matching_paths"] == expected
                and finding["lower_bound"] == finding["upper_bound"] == len(expected) == count
                and finding["verdict"] == ("MET" if count >= MINIMUM else "BELOW")
                and not finding["not_requested_paths"], "incorrect literal result")
        for ref, path in zip(finding["references"], expected, strict=True):
            raw = data[path]
            line = raw[:raw.index(term.encode())].count(b"\n") + 1
            require(ref["path"] == path and ref["lines_shown"] == [line]
                    and ref["lines_omitted"] == 0, "wrong LF reference")
            require(f"{path}:{line}" in rendered, "rendered line missing")
    return rendered


def main():
    import argparse
    from pathlib import Path
    from tempfile import TemporaryDirectory
    parser = argparse.ArgumentParser(description="Offline D04 service scenario. No external files or project.")
    parser.add_argument("--cycle", action="store_true", help="require the assembled M03/M04/M05/M06 DEV cycle")
    mode = parser.parse_args()
    if mode.cycle:
        from importlib.util import find_spec
        if find_spec("jarvis.document_service") is None:
            parser.error("--cycle requires the assembled M03 DEV fixture, not the standalone M04 pilot")
    data = material()
    with TemporaryDirectory(prefix="m04-scenario-") as directory:
        root = Path(directory).resolve()
        repo, commit, rows = _prepare(root, data)
        if mode.cycle:
            brief, proof = _cycle(root, repo, commit, rows)
        else:
            brief = _pilot(repo, commit, rows)
        report = _evaluate(brief, commit, data)
        require(_run_git(repo, "rev-parse", "HEAD") == commit and
                not _run_git(repo, "status", "--porcelain"), "synthetic source changed")
    require(not root.exists(), "temporary root not cleaned")
    print("SYNTHÉTIQUE |", "CYCLE DEV" if mode.cycle else "PILOTE LOCAL", "| 218481 octets")
    print(report)
    if mode.cycle:
        print(f"Un seul bail, {proof['observations']} observations et {proof['cited_paths']} chemins cités.")
        print("Contrôle local du fichier racine uniquement. Aucune clôture de mission réelle.")
        print("Archive DEV relue sans reprise ni rejeu :", proof["archive_sha256"])


if __name__ == "__main__":
    main()
