"""Owner-scoped data-only releases. Model output never becomes a path or a command."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

import learning
import skills_runtime as runtime

SCHEMA = """
CREATE TABLE IF NOT EXISTS trials (
    id TEXT PRIMARY KEY, epoch INTEGER NOT NULL, target TEXT NOT NULL, auto INTEGER NOT NULL,
    base TEXT NOT NULL, build TEXT NOT NULL, status TEXT NOT NULL, created INTEGER NOT NULL,
    plan TEXT, report TEXT, reason TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_build ON trials((1))
    WHERE status IN ('queued','building','testing','staging');
CREATE TABLE IF NOT EXISTS releases (
    epoch INTEGER, target TEXT, trial TEXT, PRIMARY KEY(epoch,target)
);
CREATE TABLE IF NOT EXISTS changes (
    n INTEGER PRIMARY KEY, trial TEXT, event TEXT, stamp INTEGER
);
CREATE TABLE IF NOT EXISTS trial_learning (
    trial TEXT PRIMARY KEY, source_turn TEXT NOT NULL
);
"""
WORKING = ("queued", "building", "testing", "staging")


class Blocked(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise Blocked(message)


def stamp():
    return int(time.time())


def change(db, trial, status, reason=None):
    db.execute(
        "UPDATE trials SET status=?,reason=? WHERE id=?", (status, reason, trial)
    )
    db.execute(
        "INSERT INTO changes(trial,event,stamp) VALUES(?,?,?)", (trial, status, stamp())
    )


def interrupt(db, reason):
    for row in db.execute(
        "SELECT id FROM trials WHERE status IN ('building','testing','staging')"
    ).fetchall():
        change(db, row["id"], "interrupted", reason)


def revoke(db):
    for row in db.execute(
        "SELECT id FROM trials WHERE status IN ('queued','building','testing','staging','ready','live')"
    ).fetchall():
        change(db, row["id"], "revoked", "Accès révoqué")
    db.execute("DELETE FROM releases")


def current(db, epoch, target):
    row = db.execute(
        "SELECT trial FROM releases WHERE epoch=? AND target=?", (epoch, target)
    ).fetchone()
    return row[0] if row else ""


def get(db, epoch, key):
    row = db.execute(
        "SELECT * FROM trials WHERE id=? AND epoch=?", (key, epoch)
    ).fetchone()
    require(row is not None, "Essai inconnu")
    return row


def learning_source(db, trial):
    row = db.execute(
        "SELECT source_turn FROM trial_learning WHERE trial=?", (trial,)
    ).fetchone()
    return row[0] if row else None


def request(db, epoch, data):
    key, target, auto = data.get("id"), data.get("target"), data.get("auto")
    source_turn = data.get("learn_from")
    require(
        type(key) is str
        and re.fullmatch("[a-f0-9]{32}", key)
        and type(target) is str
        and target in runtime.TARGETS
        and type(auto) is bool
        and (
            source_turn is None
            or type(source_turn) is str
            and re.fullmatch("[a-f0-9]{32}", source_turn)
        ),
        "Demande invalide",
    )
    old = db.execute("SELECT * FROM trials WHERE id=?", (key,)).fetchone()
    if old:
        linked = learning_source(db, key)
        require(
            (old["epoch"], old["target"], old["auto"]) == (epoch, target, int(auto))
            and linked == source_turn,
            "Identifiant déjà attribué",
        )
        return
    require(not current(db, epoch, target), "Cette compétence est déjà active")
    require(
        not db.execute(
            "SELECT 1 FROM trials WHERE status IN ('queued','building','testing','staging')"
        ).fetchone(),
        "Une évaluation est déjà en cours",
    )
    require(
        db.execute(
            "SELECT count(*) FROM trials WHERE created>?", (stamp() - 3600,)
        ).fetchone()[0]
        < 6,
        "Budget de six essais par heure atteint",
    )
    require(
        not db.execute(
            "SELECT 1 FROM trials WHERE epoch=? AND target=? AND status='ready'",
            (epoch, target),
        ).fetchone(),
        "Une version attend ta décision",
    )
    db.execute(
        "INSERT INTO trials(id,epoch,target,auto,base,build,status,created) VALUES(?,?,?,?,?,?,?,?)",
        (key, epoch, target, auto, "", runtime.release_id(), "queued", stamp()),
    )
    change(db, key, "queued")
    if source_turn is not None:
        db.execute(
            "INSERT INTO trial_learning(trial,source_turn) VALUES(?,?)",
            (key, source_turn),
        )


def state(db, epoch):
    rows = db.execute(
        """SELECT * FROM trials WHERE epoch=? AND (status IN ('live','ready') OR
        id IN (SELECT id FROM trials WHERE epoch=? ORDER BY rowid DESC LIMIT 10))
        ORDER BY rowid DESC LIMIT 16""",
        (epoch, epoch),
    )
    result = []
    for row in rows:
        item = {
            k: row[k] for k in ("id", "target", "auto", "created", "status", "reason")
        }
        if row["report"]:
            item["report"] = json.loads(row["report"])
        item["events"] = [
            r[0]
            for r in db.execute(
                "SELECT event FROM changes WHERE trial=? ORDER BY n", (row["id"],)
            )
        ]
        result.append(item)
    return result


def instructions(target):
    fields = list(runtime.TARGETS[target])
    msg = (
        "Tu développes une règle de réponse pour les bilans JARVIS. Sur un cas passé, une validation "
        "encore requise a été déclarée acquise. Organise les rubriques pour éviter cette confusion. "
        "Chaque champ est rendu depuis sa source. Renvoie uniquement un objet JSON. Cible : "
        + target
        + ". Clés : target, blocks, verb. Insère exactement une fois chacun des éléments "
        + json.dumps(fields)
        + " dans blocks, dans l'ordre que tu choisis. Pour verb, choisis parmi "
        + json.dumps(runtime.VERBS, ensure_ascii=False)
        + "."
    )
    return [{"role": "user", "content": msg}]


def schema(target):
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["target", "blocks", "verb"],
        "properties": {
            "target": {"type": "string", "enum": [target]},
            "blocks": {
                "type": "array",
                "items": {"type": "string", "enum": list(runtime.TARGETS[target])},
                "minItems": len(runtime.TARGETS[target]),
                "maxItems": len(runtime.TARGETS[target]),
            },
            "verb": {"type": "string", "enum": list(runtime.VERBS)},
        },
    }


def decode(raw, target):
    require(len(raw) < 2048, "Proposition trop longue")

    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "Clés répétées")
        return obj

    plan = json.loads(raw, object_pairs_hook=unique)
    runtime.validate(plan)
    require(plan["target"] == target, "Cible modifiée")
    return plan


def archive(home, trial, plan):
    # This Git repository has no remote, executable files or model-controlled paths.
    repo = home / "skills.git"
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(home),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_AUTHOR_NAME": "JARVIS",
        "GIT_AUTHOR_EMAIL": "jarvis@localhost",
        "GIT_COMMITTER_NAME": "JARVIS",
        "GIT_COMMITTER_EMAIL": "jarvis@localhost",
    }

    def git(*args, raw=""):
        return subprocess.run(
            ["/usr/bin/git", "-c", "core.hooksPath=/dev/null", *args],
            input=raw,
            timeout=6,
            capture_output=True,
            check=True,
            text=True,
            cwd=home,
            env=env,
        ).stdout.strip()

    if not repo.exists():
        git("init", "--bare", "--template=", "skills.git")
    option = "--git-dir=" + str(repo)
    blob = git(option, "hash-object", "-w", "--stdin", raw=runtime.encode(plan))
    tree = git(option, "mktree", raw=f"100644 blob {blob}\tskill.json\n")
    commit = git(option, "commit-tree", tree, "-m", "Candidate " + trial)
    git(option, "update-ref", "refs/heads/trial/" + trial, commit, "")
    require(
        git(option, "show", commit + ":skill.json") == runtime.encode(plan),
        "Archive non conforme",
    )
    return commit


def qualify(plan, baseline):
    # The evaluator runs fixed trusted code. The only candidate input is a small JSON object.
    with tempfile.TemporaryDirectory() as work:
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-S", str(runtime.BASE / "evaluate_skill.py")],
            input=runtime.encode({"plan": plan, "baseline": baseline}),
            text=True,
            capture_output=True,
            timeout=10,
            cwd=work,
            env={"PATH": "/usr/bin:/bin"},
        )
    require(result.returncode == 0, "Évaluation refusée")
    report = json.loads(result.stdout)
    require(
        report["valid"] == 6
        and report["refused"] == 24
        and report["candidate"] == runtime.fingerprint(plan)
        and report["version"] == runtime.release_id(),
        "Évaluation non conforme",
    )
    return report


def preview(plan):
    checks = {}
    for number in range(1, 7):
        role = f"M{number:02}"
        checks[role] = runtime.run(plan, role, runtime.frozen_docs(role))
    return checks["M05"], runtime.fingerprint(checks)


def improved(report):
    comparison = report["comparison"]
    return (
        comparison["expected_fields"] == comparison["candidate_fields"]
        and comparison["candidate_fields"] >= comparison["reference_fields"]
        and comparison["reference_calls"] > comparison["candidate_calls"] == 0
        and report["reference_evidence"] == "local_peer_and_mapped_file"
    )


def verify(row, db=None):
    require(row["build"] == runtime.release_id(), "La version du service a changé")
    plan = json.loads(row["plan"])
    report = json.loads(row["report"])
    runtime.validate(plan)
    require(
        plan["target"] == row["target"]
        and report["candidate"] == runtime.fingerprint(plan)
        and report["version"] == row["build"]
        and report["evidence"] == "local_peer_and_mapped_file"
        and report["valid"] == 6
        and report["refused"] == 24
        and improved(report),
        "Résultat non conforme",
    )
    if db is None:
        # A learned packet is never self-attesting: its source turn and native
        # P0 archive are indispensable to every promotion or consumption.
        require("learning" not in report, "Preuve d'apprentissage absente")
    else:
        source_turn = learning_source(db, row["id"])
        require(
            (source_turn is None) == ("learning" not in report),
            "Lien d'apprentissage incohérent",
        )
        if source_turn is not None:
            try:
                actual = learning.verified_packet(db, row["epoch"], source_turn)
            except learning.Unknown as exc:
                raise Blocked("Résultat d'apprentissage non vérifié") from exc
            require(
                runtime.encode(report["learning"]) == runtime.encode(actual),
                "Apprentissage ou citation modifié",
            )
    return plan, report


def rollback(db, row, reason):
    require(current(db, row["epoch"], row["target"]) == row["id"], "Version inactive")
    db.execute(
        "DELETE FROM releases WHERE epoch=? AND target=? AND trial=?",
        (row["epoch"], row["target"], row["id"]),
    )
    change(db, row["id"], "rolled_back", reason)


def promote(db, row):
    require(
        row["status"] == "ready"
        and current(db, row["epoch"], row["target"]) == row["base"],
        "Version de départ obsolète",
    )
    plan, report = verify(row, db)
    require(stamp() - row["created"] < 86400, "Évaluation expirée")
    require(report["stage_hash"] == preview(plan)[1], "Préproduction modifiée")
    db.execute(
        "INSERT INTO releases VALUES(?,?,?)", (row["epoch"], row["target"], row["id"])
    )
    change(db, row["id"], "live")
    # Read the selected version back from the active registry before committing.
    try:
        selected = get(db, row["epoch"], current(db, row["epoch"], row["target"]))
        actual, _ = verify(selected, db)
        require(
            preview(actual)[1] == report["stage_hash"],
            "Échec du contrôle après activation",
        )
    except (ValueError, KeyError, TypeError, OSError):
        rollback(db, row, "Contrôle après activation en échec")


def decide(db, epoch, data):
    key = data.get("id")
    require(type(key) is str, "Identifiant requis")
    row = get(db, epoch, key)
    action = data.get("action")
    if action == "publish":
        require(row["status"] in ("ready", "live"), "Version non publiable")
        if row["status"] == "ready":
            promote(db, row)
    elif action == "undo":
        if row["status"] == "live":
            rollback(db, row, "Retour demandé par le propriétaire")
        else:
            require(row["status"] == "rolled_back", "Version inactive")
    elif action == "cancel":
        require(row["status"] in (*WORKING, "ready", "cancelled"), "Essai terminé")
        if row["status"] != "cancelled":
            change(db, key, "cancelled", "Essai annulé")
    else:
        raise Blocked("Commande inconnue")


def resolve(db, epoch, question, docs):
    selected = runtime.select(question)
    if not selected:
        return None
    role, target = selected
    key = current(db, epoch, target)
    if not key:
        return None
    row = get(db, epoch, key)
    try:
        require(row["status"] == "live", "Version inactive")
        plan, report = verify(row, db)
        text = runtime.run(plan, role, docs)
        return text, {
            "skill": key,
            "candidate": report["candidate"],
            "version": row["build"],
            "model": None,
            "model_evidence": "verified_git_fields",
            "model_calls": 0,
        }
    except (ValueError, KeyError, TypeError, OSError):
        rollback(db, row, "Retour de sécurité, intégrité de la règle ou des sources")
        return None


def step(api):
    """One bounded model proposal and one separate reference run per request."""
    with api.tx() as db:
        p = api.policy(db)
        row = db.execute(
            "SELECT * FROM trials WHERE epoch=? AND status='queued' ORDER BY rowid LIMIT 1",
            (p["epoch"],),
        ).fetchone()
        if (
            not row
            or db.execute(
                "SELECT 1 FROM turns WHERE status IN ('running','queued')"
            ).fetchone()
            or not api.ready()
        ):
            return False
        key, target = row["id"], row["target"]
        change(db, key, "building")

    def guard(db, expected):
        epoch = api.policy(db)["epoch"]
        item = get(db, epoch, key)
        require(
            item["status"] == expected and row["build"] == runtime.release_id(),
            "Essai interrompu ou révision modifiée",
        )
        return item

    try:
        started = time.monotonic()
        answer, usage, identity = api.generate(
            instructions(target), response_schema=schema(target)
        )
        require(
            identity.get("model_evidence") == "local_peer_and_mapped_file"
            and identity.get("model") == api.MODEL,
            "Moteur non vérifié",
        )
        plan = decode(answer, target)
        with api.tx() as db:
            guard(db, "building")
            commit = archive(api.HOME, key, plan)
            db.execute(
                "UPDATE trials SET plan=? WHERE id=?", (runtime.encode(plan), key)
            )
            change(db, key, "testing")
        question = "/jalon M05" + ("" if target == "bilan" else " " + target)
        messages = api.build(
            {"question": question, "docs": runtime.encode(runtime.frozen_docs("M05"))}
        )
        reference_start = time.monotonic()
        baseline, ref_usage, reference = api.generate(messages)
        ref_seconds = round(time.monotonic() - reference_start, 3)
        require(
            reference.get("model_evidence") == "local_peer_and_mapped_file"
            and reference.get("model") == api.MODEL,
            "Référence non vérifiée",
        )
        with api.tx() as db:
            guard(db, "testing")
        report = qualify(plan, baseline)
        report.update(
            reference_evidence=reference["model_evidence"],
            reference_seconds=ref_seconds,
            reference_tokens=ref_usage.get("total_tokens"),
        )
        require(improved(report), "Gain insuffisant")
        with api.tx() as db:
            guard(db, "testing")
            change(db, key, "staging")
        sample, stage_hash = preview(plan)
        report.update(
            example=sample,
            stage_hash=stage_hash,
            commit=commit,
            evidence=identity["model_evidence"],
            seconds=round(time.monotonic() - started, 3),
            tokens=usage.get("total_tokens"),
        )
        with api.tx() as db:
            guard(db, "staging")
            source_turn = learning_source(db, key)
            if source_turn is not None:
                # Only exact P0-verified claims enter the report. The model's
                # reference prose and recommendation never become learned facts.
                report["learning"] = learning.verified_packet(
                    db, row["epoch"], source_turn
                )
            db.execute(
                "UPDATE trials SET report=? WHERE id=?", (runtime.encode(report), key)
            )
            change(db, key, "ready")
            if row["auto"]:
                promote(db, guard(db, "ready"))
    except Exception as exc:
        with api.tx() as db:
            if get(db, row["epoch"], key)["status"] in WORKING:
                if isinstance(exc, learning.Unknown):
                    change(db, key, "unknown", str(exc))
                    return True
                reason = (
                    str(exc)
                    if isinstance(exc, (Blocked, runtime.Invalid))
                    else "Essai arrêté · " + type(exc).__name__
                )
                change(db, key, "rejected", reason)
    return True
