"""Show what the JARVIS DEV copy can verify after simulated interruption.

From the root of a complete trusted local repo:
    python3 -I -S -B dev/m06/verify_history_offline.py
    python3 -I -S -B dev/m06/verify_history_offline.py --check

No checkout, fetch, service, tokens or access to a user's files outside this
repository. Only fixed synthetic cases and locally pinned component objects.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
MANIFEST = {
    "static": ("dependency-roundtrip-pins.json",
               "2c4299d7993382c25d35badffd657a0eab6c4110b157f3b2c85783e6feff65d5", 30),
    "conditional": ("conditional-history-pins.json",
                    "56693104aa8de18dfdc086486c06a4240e37a273fedacce45539e2a15759bb86", 32),
}
EXPECTED = {
    "complete": ("DEV_RETAINED_PREREQUISITE_HISTORY_MATCH", "Deux prérequis, dans le bon ordre."),
    "below": ("DEV_WITHHELD_WITHOUT_ADMISSION", "Seuil non atteint : cible non admise."),
    "unknown": ("DEV_WITHHELD_WITHOUT_ADMISSION", "Résultat inconnu : cible non admise."),
    "different_custody_pin": ("REFUSED", "Empreinte de garde différente : comparaison refusée."),
    "ignored_policy": ("REFUSED", "Bonne preuve, mauvais ordre : comparaison refusée."),
}
CONDITIONAL = {
    "taken": ("DEV_CONDITIONAL_BRANCH_TAKEN_MATCH",
              "Auxiliaire nécessaire et exécutée avant la cible."),
    "below": ("DEV_CONDITIONAL_BRANCH_NOT_NEEDED_MATCH",
              "Auxiliaire non nécessaire ; cible présente."),
    "unknown": ("DEV_CONDITIONAL_NOT_RESOLVED_NO_ADMISSION",
                "Décision inconnue ; ni auxiliaire ni cible admise."),
    "auxiliary_below": ("DEV_CONDITIONAL_AUXILIARY_INSUFFICIENT_NO_ADMISSION",
                        "Auxiliaire sous le seuil ; cible non admise."),
    "budget": ("M06_CONDITIONAL_AUXILIARY_UNCONFIRMED",
               "Auxiliaire non vérifiable après le plafond ; aucun résultat négatif déduit."),
    "bypassed": ("M06_CONDITIONAL_BRANCH_CHRONOLOGY",
                 "Trois reçus valides mais ordre incohérent : comparaison refusée."),
}


def require(ok, literal):
    if not ok:
        raise ValueError(literal)


def select(kind):
    path, pin, size = MANIFEST[kind]
    file = HERE / path
    require(not file.is_symlink() and file.is_file() and file.stat().st_size <= 8192,
            "Inventaire local absent ou non conforme.")
    raw = file.read_bytes()
    require(sha256(raw).hexdigest() == pin, "Inventaire différent de la version vérifiée.")
    files = json.loads(raw)
    require(len(files) == size and all(type(p) is str and Path(p).parts
            and not Path(p).is_absolute() and ".." not in Path(p).parts
            and type(v) is str and len(v) == 40 and all(c in "0123456789abcdef" for c in v)
            for p, v in files.items()), "Inventaire de composition incohérent.")
    return files


def _check(tests, size):
    suite = unittest.defaultTestLoader.loadTestsFromModule(tests)
    score = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
    require(score.testsRun == size and score.wasSuccessful() and not score.skipped,
            "Contrôles détaillés non concluants.")


def _conditional_demo():
    from dev.m06.check_conditional_history import capture
    from dev.m06.conditional_history import compare_conditional_history
    from jarvis.core import Store, digest
    from jarvis.m06_review import ReviewError
    with tempfile.TemporaryDirectory(prefix="m06-current-history-demo-") as work:
        root = Path(work)
        for case, (expected, phrase) in CONDITIONAL.items():
            kept = capture(root, case)
            with Store(kept["path"], root / "no-origin-cache") as copy:
                before = digest(copy.path.read_bytes())

                def scoped(project, task_id):
                    require((project, task_id) == ("alpha", kept["subject"]), "Portée inattendue.")
                    return kept["outside"]

                try:
                    result = compare_conditional_history(
                        copy, project="alpha", task_id=kept["subject"], frozen_policy=kept["raw"],
                        expected_policy_sha256=digest(kept["raw"]), current=scoped,
                        retained=kept["gathered"])
                except ReviewError as exc:
                    require(case in ("budget", "bypassed") and str(exc) == expected,
                            "Refus différent de celui attendu.")
                else:
                    require(case not in ("budget", "bypassed") and result["status"] == expected
                            and result["authority_granted"] is result["admission_allowed"]
                            is result["resume_allowed"] is result["replay_allowed"] is False,
                            "Constat conditionnel différent.")
                require(digest(copy.path.read_bytes()) == before, "Copie modifiée.")
            print(phrase)


def exercise(root, kind, measurements):
    # The *worker* imports exactly the staged composition, not the current
    # working branch. It can start local fixture processes only by this code.
    sys.path.insert(0, str(root))
    if kind == "static":
        from dev.m06.dependency_roundtrip import run
        raw = run()
        require(raw["copy_unchanged"] is True and raw["model_calls"] == 0
                and raw["producer_and_verifier"] == "SEPARATE_PROCESSES",
                "Rapprochement interprocessus non établi.")
        results = {r["case"]: r for r in raw["results"]}
        require(results.keys() == EXPECTED.keys(), "Cas attendus absents.")
        print("Prérequis fixes, après fermeture du processus initial :")
        for case, (status, phrase) in EXPECTED.items():
            require(results[case]["status"] == status, "Résultat de contrôle inattendu.")
            print(phrase)
        if measurements:
            from dev.m06 import check_dependency_history
            _check(check_dependency_history, 12)
            print("12 contrôles détaillés réussis.")
    else:
        print("Auxiliaire conditionnelle, après disparition des sources d’essai :")
        _conditional_demo()
        if measurements:
            from dev.m06 import check_conditional_history
            _check(check_conditional_history, 8)
            print("8 contrôles détaillés réussis.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="inclure les tests détaillés")
    flags = parser.parse_args()
    require(sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode,
            "Exécuter avec python3 -I -S -B.")
    # Import the known staging helper, not any selected service code, in the
    # parent. The two incompatible Git/SQLite compositions never share imports.
    sys.path.insert(0, str(ROOT))
    from dev.m06.verify_offline import stage, checked
    sys.path.remove(str(ROOT))
    bootstrap = ("import sys;root,stage,kind,full=sys.argv[1:];sys.path.insert(0,root);"
                 "from dev.m06.verify_history_offline import exercise;sys.path.remove(root);"
                 "exercise(stage,kind,full=='check')")
    snippets = []
    for kind in MANIFEST:
        pins = select(kind)
        with tempfile.TemporaryDirectory(prefix="m06-history-launch-") as work:
            folder = Path(work).resolve()
            env = dict(PATH=os.defpath, LANG="C", LC_ALL="C", HOME=work, TMPDIR=work,
                       GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,GIT_TERMINAL_PROMPT="0",
                       GIT_NO_LAZY_FETCH="1",GIT_ALLOW_PROTOCOL="")
            os.environ.clear()
            os.environ.update(env)
            stage(folder, pins)
            checked(folder, pins)
            worker = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", bootstrap, str(ROOT), str(folder),
                 kind, "check" if flags.check else "simple"], cwd=folder, env=env,
                check=False, stdin=subprocess.DEVNULL, capture_output=True, timeout=160)
            require(worker.returncode == 0 and not worker.stderr and 0 < len(worker.stdout) < 4096,
                    "Une composition DEV n’a pas rendu le constat attendu.")
            checked(folder, pins)
            snippets.append(worker.stdout.decode())
        require(not folder.exists(), "Le dossier temporaire n’a pas été retiré.")
    print("JARVIS · Vérification hors ligne des copies d’essai")
    print("\n".join(s.rstrip() for s in snippets))
    print("Aucun droit de reprise, d’admission ou de rejeu.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # A controlled staging refusal names only the pinned repository file.
        # Do not echo failing worker output or environment details.
        message = str(exc) if type(exc).__name__ in ("Unavailable", "ValueError") else "Vérification DEV interrompue."
        sys.exit(message)
