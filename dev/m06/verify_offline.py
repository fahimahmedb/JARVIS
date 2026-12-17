"""Run the pinned JARVIS DEV recovery example from a complete local clone.

    python3 -I -S -B dev/m06/verify_offline.py
    python3 -I -S -B dev/m06/verify_offline.py --check

No checkout, fetch, installation or activation. Only synthetic case data.
"""
from __future__ import annotations

import argparse
from hashlib import sha1, sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
MANIFESTS = {
    "projects-pins.json": "247c93841a23a271bbaf7f006911cdebdd78e9b1bbdf249ccf6780e19a785ad8",
    "quarantine-pins.json": "8bc0389d32147b5c555b7bea1a13d818fe77b6a62117e4e53766096b2255996a",
}


class Unavailable(Exception):
    pass


def pinned():
    blobs = {}
    for filename, pin in MANIFESTS.items():
        path = HERE / filename
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 8192:
            raise Unavailable("Manifeste absent ou non conforme.")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != pin:
            raise Unavailable("Empreinte de manifeste différente. Aucun essai.")
        manifest = json.loads(raw)
        for group in ("m03_files", "m04_files", "m06_files"):
            for name, oid in manifest.get(group, {}).items():
                if (Path(name).is_absolute() or ".." in Path(name).parts or
                        blobs.setdefault(name, oid) != oid):
                    raise Unavailable("Sélection incohérente.")
    if len(blobs) != 32:
        raise Unavailable("Composition incomplète.")
    return blobs


def identity(raw):
    return sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def stage(root, pins):
    # This is a trusted, complete Git checkout. Do not fetch missing objects.
    if not (REPO / ".git").exists():
        raise Unavailable("Un clone Git local complet de JARVIS est nécessaire.")
    for name, oid in sorted(pins.items()):
        obj = subprocess.run(
            ["git", "--no-replace-objects", "-c", "protocol.allow=never",
             "-c", "core.hooksPath=" + os.devnull, "cat-file", "blob", oid],
            cwd=REPO, check=False, stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        if obj.returncode or identity(obj.stdout) != oid:
            raise Unavailable("Objet local indisponible : " + name + " (" + oid + "). Aucun téléchargement.")
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file:
            file.write(obj.stdout)


def checked(root, pins):
    for name, oid in pins.items():
        path = root / name
        if path.is_symlink() or not path.is_file() or identity(path.read_bytes()) != oid:
            raise Unavailable("Composition locale modifiée.")


def exercise(root, check):
    sys.path.insert(0, str(root))
    from dev.m06.recover_example import run
    report = run()
    if report["synthetic"] is not True or report["copy_unchanged"] is not True:
        raise Unavailable("Exemple incomplet.")
    if check:
        from dev.m06 import check_archive, check_projects
        for tests, expected in ((check_archive, 18), (check_projects, 7)):
            suite = unittest.defaultTestLoader.loadTestsFromModule(tests)
            result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
            if result.testsRun != expected or not result.wasSuccessful() or result.skipped:
                raise Unavailable("Contrôle non concluant : " + tests.__name__)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="contrôler aussi les copies et les projets")
    options = parser.parse_args()
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
        raise Unavailable("Utiliser python3 -I -S -B dev/m06/verify_offline.py")
    pins = pinned()
    with tempfile.TemporaryDirectory(prefix="jarvis-demo-m06-") as work:
        root = Path(work).resolve()
        os.environ.clear()
        os.environ.update(PATH=os.defpath, LANG="C", LC_ALL="C", HOME=work, TMPDIR=work,
                          GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                          GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")
        tempfile.tempdir = str(root)
        stage(root, pins)
        checked(root, pins)
        report = exercise(root, options.check)
        checked(root, pins)
    if root.exists():
        raise Unavailable("Nettoyage temporaire incomplet.")
    print("JARVIS · DEV hors ligne · 7 documents fictifs")
    for term, (lo, hi) in zip(("ADMIS", "REFUSÉ", "REPORTÉ", "L06"),
                              report["retained_bounds"], strict=True):
        print(f"{term} : {lo if lo == hi else f'{lo} à {hi}'} sur 7")
    print("Les deux avis subsistent. Aucune décision à la majorité.")
    print("Copie vérifiée sans dépôt ni cache d’origine. Pièce manquante : refus.")
    print("Aucun droit de reprise ni de rejeu.")
    if options.check:
        print("18 contrôles de copie et 7 contrôles multi-projets réussis.")


if __name__ == "__main__":
    try:
        main()
    except Unavailable as exc:
        sys.exit(str(exc))
    except Exception:
        sys.exit("Contrôle DEV interrompu. Aucun succès déclaré.")
