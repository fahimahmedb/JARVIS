#!/usr/bin/env python3
"""OWNER-20261227-G / M06 — snapshot fixture inventory digest consistency.

Comparateur d'inventaire attendu vs observe sur arborescence temporaire
synthetique uniquement.  Pour chaque fichier l'identite est conservee :
chemin relatif posix, taille et empreinte SHA-256.  Suppression, ajout ou
changement de contenu sont rapportes explicitement.

Contrat reutilise (REUSE) : la fonction ``inventory`` de la source versionnee
``tools/m06_f24_snapshot_dev.py`` (rel posix -> sha256 hex, fichiers
reguliers seulement, repertoires exclus).  Ce module est un candidat DEV
isolé et executable : aucun snapshot reel, aucun reseau, aucun acces
utilisateur, aucune qualification produit, aucune depense.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

# Fixture synthetique de forme identique a la source versionnee (REQUIRED),
# contenue localement : aucune lecture de l'environnement de production.
SPEC = {
    "config.yaml": b"synthetic config: " + b"x" * 128 + b"\n",
    "cron/jobs.json": b'{"jobs":[]}\n',
    "kanban/boards/a/metadata.json": b'{"board":"A"}\n',
    "kanban/boards/b/metadata.json": b'{"board":"B"}\n',
}

_HEX = frozenset("0123456789abcdef")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _validate_path(rel):
    """Identite fichier : chemin relatif posix strictement valide."""
    if not isinstance(rel, str) or not rel:
        raise ValueError("INVALID_PATH_KEY " + repr(rel))
    if rel.startswith("/") or "\\" in rel:
        raise ValueError("INVALID_PATH_KEY " + repr(rel))
    if any(part in ("", ".", "..") for part in rel.split("/")):
        raise ValueError("INVALID_PATH_KEY " + repr(rel))
    return rel


def _validate_digest(value, rel):
    if not isinstance(value, str) or len(value) != 64 or not set(value) <= _HEX:
        raise ValueError("INVALID_DIGEST " + rel + " " + repr(value))
    return value


def _validate_size(value, rel):
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError("INVALID_SIZE " + rel + " " + repr(value))
    return value


def _entry(rel, sha256, size):
    return {"path": _validate_path(rel),
            "size": _validate_size(size, rel),
            "sha256": _validate_digest(sha256, rel)}


def inventory(root):
    """Contrat identique a tools/m06_f24_snapshot_dev.py::inventory.

    rel posix -> sha256 hex; seuls les fichiers (symlinks suivis comme dans
    la source), repertoires exclus.
    """
    root = Path(root)
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*") if p.is_file()
    }


def entries(root):
    """Inventaire ettendu : path + taille + empreinte pour chaque fichier."""
    root = Path(root)
    result = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            rel = p.relative_to(root).as_posix()
            data = p.read_bytes()
            result[rel] = {"path": rel, "size": len(data),
                           "sha256": hashlib.sha256(data).hexdigest()}
    return result


def expected_from_spec(spec):
    """Inventaire attendu depuis une specification synthétique {rel: bytes}."""
    result = {}
    for rel, data in spec.items():
        result[_validate_path(rel)] = {"path": _validate_path(rel),
                                       "size": len(data),
                                       "sha256": digest(data)}
    return result


def normalize(source):
    """Normalise un inventaire vers {path: {path,size,sha256}}.

    Formes acceptees (contrats reels rencontrés) :
    - mapping {rel: sha256}                      (forme de inventory())
    - mapping {rel: {"sha256": ..., "size": ...}}
    - {"files": mapping}                         (forme manifest.json["files"])
    - iterable d'entrees {"path","sha256","size"}
    Toute identite invalide (absolu, "..", digest non hex) est refusee.
    """
    if isinstance(source, dict) and set(source) == {"files"} and isinstance(source["files"], (dict, list)):
        source = source["files"]
    result = {}
    if isinstance(source, dict):
        for rel, value in source.items():
            rel = _validate_path(rel)
            if isinstance(value, str):
                entry = _entry(rel, value, None)
            elif isinstance(value, dict):
                if "sha256" not in value:
                    raise ValueError("MISSING_DIGEST " + rel)
                entry = _entry(rel, value["sha256"], value.get("size"))
            else:
                raise ValueError("INVALID_ENTRY " + rel + " " + type(value).__name__)
            result[rel] = entry
    elif isinstance(source, (list, tuple)):
        for value in source:
            if not isinstance(value, dict) or "path" not in value or "sha256" not in value:
                raise ValueError("INVALID_ENTRY " + repr(value)[:80])
            rel = _validate_path(value["path"])
            result[rel] = _entry(rel, value["sha256"], value.get("size"))
    else:
        raise ValueError("INVALID_INVENTORY " + type(source).__name__)
    return result


def compare(expected, observed):
    """Comparateur attendu/observe : chaque ecart est rapporte explicitement.

    - "removed"  : suppression (present attendu, absent observe)
    - "added"    : ajout (absent attendu, present observe)
    - "changed"  : changement de contenu (meme identite, taille/empreinte differentes)
    - "unchanged": identite, taille et empreinte identiques
    """
    exp = normalize(expected)
    obs = normalize(observed)
    removed = [exp[p] for p in sorted(set(exp) - set(obs))]
    added = [obs[p] for p in sorted(set(obs) - set(exp))]
    changed, unchanged = [], []
    for p in sorted(set(exp) & set(obs)):
        e, o = exp[p], obs[p]
        size_diff = (e["size"] is not None and o["size"] is not None
                     and e["size"] != o["size"])
        if e["sha256"] != o["sha256"] or size_diff:
            changed.append({"path": p, "expected": e, "observed": o})
        else:
            unchanged.append(p)
    return {
        "consistent": not (added or removed or changed),
        "unchanged": unchanged,
        "added": added,
        "removed": removed,
        "changed": changed,
        "counts": {"expected": len(exp), "observed": len(obs),
                   "unchanged": len(unchanged), "added": len(added),
                   "removed": len(removed), "changed": len(changed)},
    }


def load_versioned_inventory(source_path):
    """Extrait la fonction inventory de la source versionnee (lecture seule, AST)."""
    source_path = Path(source_path)
    tree = ast.parse(source_path.read_text(), str(source_path))
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "inventory":
            scope = {"hashlib": hashlib, "Path": Path}
            exec(compile(ast.Module(body=[node], type_ignores=[]),
                         str(source_path), "exec"), scope)
            return scope["inventory"]
    raise LookupError("inventory not found in " + str(source_path))


def _fresh_copy(base, name):
    snap = base / name
    shutil.copytree(base / "home", snap)
    return snap


def run_scenarios(versioned_source=None):
    """Batterie synthetique : nominal + suppressions/ajouts/changements."""
    checks = []
    with tempfile.TemporaryDirectory(prefix="m06-1227g-") as directory:
        base = Path(directory)
        home = base / "home"
        home.mkdir()
        for rel, data in SPEC.items():
            dest = home / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        expected = expected_from_spec(SPEC)

        snap = _fresh_copy(base, "snapshot")
        report = compare(expected, entries(snap))
        checks.append({"scenario": "nominal_consistent",
                       "ok": report["consistent"] and not report["added"]
                       and not report["removed"] and not report["changed"]
                       and len(report["unchanged"]) == len(SPEC),
                       "report": report})
        if versioned_source is not None:
            versioned = load_versioned_inventory(versioned_source)
            ok = inventory(snap) == versioned(snap)
            checks.append({"scenario": "versioned_digest_agreement",
                           "ok": ok, "report": {"agreed": ok}})

        snap = _fresh_copy(base, "deletion")
        (snap / "kanban/boards/b/metadata.json").unlink()
        report = compare(expected, entries(snap))
        checks.append({"scenario": "deletion_reported",
                       "ok": (not report["consistent"]
                              and [e["path"] for e in report["removed"]]
                              == ["kanban/boards/b/metadata.json"]
                              and not report["added"] and not report["changed"]),
                       "report": report})

        snap = _fresh_copy(base, "addition")
        (snap / "auth.json").write_bytes(b"synthetic unlisted marker\n")
        report = compare(expected, entries(snap))
        checks.append({"scenario": "addition_reported",
                       "ok": (not report["consistent"]
                              and [e["path"] for e in report["added"]] == ["auth.json"]
                              and report["added"][0]["size"]
                              == len(b"synthetic unlisted marker\n")
                              and report["added"][0]["sha256"] == digest(b"synthetic unlisted marker\n")
                              and not report["removed"] and not report["changed"]),
                       "report": report})

        snap = _fresh_copy(base, "change_same_length")
        (snap / "kanban/boards/a/metadata.json").write_bytes(b'{"board":"Z"}\n')
        report = compare(expected, entries(snap))
        hit = [c for c in report["changed"]
               if c["path"] == "kanban/boards/a/metadata.json"]
        checks.append({"scenario": "content_change_same_length_reported",
                       "ok": (not report["consistent"] and len(hit) == 1
                              and hit[0]["expected"]["size"] == hit[0]["observed"]["size"]
                              and hit[0]["expected"]["sha256"] != hit[0]["observed"]["sha256"]
                              and not report["added"] and not report["removed"]),
                       "report": report})

        snap = _fresh_copy(base, "change_length")
        (snap / "config.yaml").write_bytes(SPEC["config.yaml"] + b"extra\n")
        report = compare(expected, entries(snap))
        hit = [c for c in report["changed"] if c["path"] == "config.yaml"]
        checks.append({"scenario": "content_change_length_reported",
                       "ok": (not report["consistent"] and len(hit) == 1
                              and hit[0]["observed"]["size"] == hit[0]["expected"]["size"] + 6
                              and hit[0]["expected"]["sha256"] != hit[0]["observed"]["sha256"]
                              and not report["added"] and not report["removed"]),
                       "report": report})
    return checks


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path,
                        help="Source versionnee tools/m06_f24_snapshot_dev.py "
                             "pour controle de coherence des empreintes")
    args = parser.parse_args(argv)
    checks = run_scenarios(args.source)
    for check in checks:
        print(json.dumps({"scenario": check["scenario"],
                          "ok": check["ok"],
                          "counts": check["report"].get("counts",
                                                        check["report"])},
                         sort_keys=True), flush=True)
    passed = sum(1 for c in checks if c["ok"])
    print(json.dumps({"SUMMARY": {"passed": passed, "total": len(checks),
                                  "source_crosscheck": args.source is not None}}),
          flush=True)
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
