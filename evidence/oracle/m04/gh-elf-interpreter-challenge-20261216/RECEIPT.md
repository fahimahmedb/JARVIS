# M04 — contre-épreuve du chargeur ELF avant remise de GH_TOKEN

Date : 16 décembre 2026. Verdict : `FAIL_SCOPE_PR93_ELF_PT_INTERP_TRUST_GAP` / `PASS_SCOPE_SYNTHETIC_RED_REPRODUCTION` / `PASS_SCOPE_PROPOSED_GUARD_FRAGMENT` / `BLOCK_PR93_CODE_CHANGE_PENDING_BRANCH_RECONCILIATION`.

## Identités exactes

- Main au début du lot et base de la branche evidence-only : `cc8e7cb1b2cc51aa5a34253c17ab91251b92a173`.
- PR93 : OPEN/DRAFT, HEAD `6f42db654c533fe81f876b175b77271d8364305e`, mise à jour observée `2026-12-15T22:48:15Z`.
- Source candidate `jarvis/github_document.py` : blob `d264b858568b4c0dbaf33493d14448618c43ab6b`.
- Test maintenu `tests/test_m04_executable_integrity.py` : blob `7ff2570c07cb5ba64891ffac9360be40d9b47f8d`.
- Branche de preuve isolée : `m04/gh-elf-interpreter-challenge-20261216`, basée sur main `cc8e7cb1b2cc51aa5a34253c17ab91251b92a173`.

## Contrat observé

Le code exact PR93 vérifie le fichier exécutable et ses composants de chemin via `_trusted_executable`, refuse les shebang `#!`, puis conserve le chemin canonique dans `self._gh`. `GhReadOnlyGet.__call__` passe ce chemin en argv à `subprocess.Popen` et transmet `self._env`, qui contient `GH_TOKEN`. La vérification ne lit pas le segment ELF `PT_INTERP`. Challenge d'un autre vecteur : `_env` est une allowlist construite explicitement, pas une copie de `os.environ`; `LD_PRELOAD`/`LD_AUDIT` ne sont donc pas hérités et ce vecteur n'est pas revendiqué.

## Contre-exemple RED réellement exécuté

Environnement local isolé : CPython 3.13.5, Linux x86-64, UID 0, `/tmp` mode 1777 (sticky). Le probe reproduit le parcours de confiance et le refus shebang du helper PR93 épinglé, sans importer le package complet.

1. Copie de `/usr/bin/true` dans un répertoire temporaire privé root, mode 0700.
2. Remplacement du chemin `PT_INTERP` ELF par un chargeur ELF statique sous `/tmp`, possédé par UID/GID 65534, mode 0755.
3. Le garde PR93 accepte le binaire principal root-owned, mode 0700.
4. Exécution locale du binaire synthétique : exit 0 ; le chargeur ELF étranger reçoit et écrit le seul témoin `SYNTHETIC-ONLY-M04-ELF-INTERPRETER` fourni dans `GH_TOKEN`.

Résultat : le refus des scripts shebang ne protège pas contre un interpréteur ELF dynamique non fiable. Le noyau charge le `PT_INTERP` avant le corps du programme et cet interpréteur reçoit le même environnement de processus.

Contrôles positifs/négatifs : ELF dynamique système accepté ; script shebang refusé ; exécutable principal possédé par UID étranger refusé. Aucun vrai credential, GH CLI, appel réseau, lecture GitHub, projet client ou Hermes runtime utilisé.

## Challenge et correction minimale proposée

Un prototype local distinct `proposed` applique récursivement le même résolveur de chemin au `PT_INTERP` du binaire, avec limites de profondeur/cycle et parsing ELF64 little-endian adapté au témoin x86-64. Résultat GREEN du fragment : l'ELF dynamique système reste accepté ; shebang et binaire foreign-owned restent refusés ; le binaire root-owned dont le `PT_INTERP` pointe vers le chargeur UID 65534 est refusé.

Limite : ce prototype utilise `Path.read_bytes()` pour la fixture ELF et ne couvre que ELF64 little-endian dans ce test. Il n'est pas prêt à être intégré tel quel. Une implémentation produit doit borner les lectures d'en-tête/segments, conserver les refus fail-closed sur format ELF non supporté/malformé, appliquer les mêmes contrôles de propriétaire/mode/symlink au chargeur et ajouter des tests de régression dans le package complet. Le prototype GREEN n'est ni le patch PR93 ni une qualification de transport.

## Preuves d'exécution

- Script local exécuté : SHA-256 `988600ce186e494b9ed6f92b65c59a006433a90fcf1cab77d5727c634c8d9ec4`.
- Blob Git du script archivé : `b30129afed9f6b63fdd28111e2bca27cc435d69` (identique au fichier local exécuté, vérifié par Git blob SHA-1).
- Chargeur synthétique : `elf-interpreter-loader.S.in`, SHA-256 `ecc639cb171ad8e63a539a7841d2e07583c8ca5f55ba08ae67c94cd0e421f429`.
- Terminal : SHA-256 `78132dc8da3a250fe43dbd7a6566b0b85802a3491e1743a9abd779cfaedc068d`.
- Commande : `python3 elf-interpreter-challenge.py`; exit 0, RED reproduit et prototype GREEN.
- Le scratch de capture/chargeur a été supprimé ; aucun chemin `/tmp/jld-*` ou `/tmp/jcap-*` ne subsistait après le run.

## Rectification de provenance

Les trois premiers commits evidence de cette branche contenaient une corruption de transfert ou une syntaxe invalide dans le script ; le quatrième n'était pas byte-identical au probe exécuté. Ce commit remplace le script et le terminal par les octets locaux exécutés et vérifiés ci-dessus ; seuls les blobs et le terminal du HEAD corrigé font foi.

## Limites et décision

- Le finding concerne le candidat PR93 exact au HEAD indiqué ; le code de PR93 n'a pas été modifié.
- Le travail est limité à un helper de comportement recopié depuis le blob source et à une exécution Linux locale isolée. Le package complet et les régressions transport ne sont pas exécutés.
- Aucun vrai GH_TOKEN, identité GitHub, binaire gh, réseau, projet privé, modèle, Hermes runtime, Oracle, Quant, permission, STOP, service, activation ou admission n'a été utilisé/modifié.
- PR93 reste OPEN/DRAFT, non fusionnée. L'activité de l'ancien fil n'est pas observable ; cette branche evidence-only ne modifie ni PR93 ni son code.
- La correction du transport doit être appliquée par le propriétaire du lot PR93 après réconciliation de son activité, puis vérifiée sur le full checkout par un reviewer distinct. T03 reste NON_EXECUTED ; T04 reste BLOCK_REAL_M04_ADMISSION.

