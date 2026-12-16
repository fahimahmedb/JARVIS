# M04 — scope Hermes unique possédé par le contrôleur

**Verdict :** `PASS_SCOPE_M04_CONTROLLER_GENERATES_UNIQUE_REGISTRY_SCOPE_FRAGMENT` / `BLOCK_NATIVE_BINDER_EXECUTION_PENDING_ADMISSION` / `PARK_TRUSTED_M03_SCOPE_INTERFACE_AND_FULL_PACKAGE`.

## Identités et sources

- Base de la branche candidate : `main` @ `b84c863f432f7da73a81a3095f6ae2bc57520384`.
- Branche DEV isolée : `m04/controller-owned-registry-scope-20261216`.
- Code : commit `7e4e36926bf946a19af86faf6fbc8e0c105f3f17`, `jarvis/m04_controller.py` blob `be9c32b853a01f267f4903a2d2ca3217d53083fa`.
- Test maintenu : commit final `f62eba75580423ab26518a3730c5759c1123ed50`, `tests/test_m04_controller_scope.py` blob `5dd42cf924c594c129e59500ac64426c13f14d71`.
- Sources main utilisées : contrôleur M04 blob `044a820bccb84ff87db9744c21e6953feddf1538`, binder Hermes `jarvis/hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- Correctif CAS M06 réutilisable mais non intégré : branche `m06/f29-owned-entry-cas-fix-20261216` @ `2101663bb80de57fbfdabaffd86a992ddd7ced3f`, source blob `c23e7d688a330862a7617a2e52765e6b1a83c19a`. Le candidat M04 n'a pas exécuté ce binder ni ce CAS.
- À la réconciliation : main `aff63f4a8da98509467f8a79ea4bd4d051895e96`; contrôleur et test main restent respectivement aux blobs `044a820...` et `43f6e993...`. Comparaison main→branche : 3 commits ahead / 7 behind, merge-base `b84c863f432f7da73a81a3095f6ae2bc57520384`. Aucun rebase, PR, merge ou intégration.

## Correction candidate

Ajout de `guarded_native_document_controller` dans le contrôleur M04 :

1. Entre d'abord dans `guarded_document_controller` et récupère son callback de lecture et son latch STOP/révocation.
2. Crée ensuite un `TemporaryDirectory` privé, au chemin absolu canonique.
3. Passe ce chemin local, non fourni et non rendu au caller, à `bind_document_tool` avec le callback et le latch exacts.
4. Maintient le répertoire pendant toute la durée du binder ; le binder nettoie avant la suppression du répertoire, puis le contrôleur ferme le lecteur.
5. Aucun second registre n'est créé. Le module Hermes natif existant est fourni au contrôleur ; seul le scope est généré par lui.

## Test exécuté

- Environnement : CPython 3.13.5, Linux 6.18.64 x86_64.
- Exécution : `python3 -I -S -B witness.py`, exit 0.
- Résultat : 4/4 PASS — scope absent de la signature et paramètre caller refusé ; deux contextes imbriqués ont des scopes absolus/canoniques distincts, mode 0700 ; ordre de cleanup vérifié ; refus du contrôleur avant binder ; erreur du binder suivie de la suppression du scope.
- Witness SHA-256 : `df94616e97e9016ad3e0f9395abfa5087a31d9e81ce6d7cdb9e345f0abb68106`.
- Terminal SHA-256 : `1b2cfd37cd737db5654d76c15fab99babcd51f8bd234482b36466297d6adb526`.
- Le witness exécute le fragment helper avec un contrôleur externe et un binder simulés. Le fichier `tests/test_m04_controller_scope.py` est ajouté, mais n'a pas été exécuté dans un checkout complet du package. Aucun registre Hermes natif n'a été importé ni muté.

## Limites conservées

- Pas de test du binder Hermes réel, du registre, du CAS M06, de threads réels, du package complet, ni du runtime agentique.
- Le BLOCK M03 reste : l'API producteur de lease/scope fiable n'est pas exportée ; l'origine de requête et `objective_version` ne sont pas liés. Le reçu M06 `m06/m03-lease-backed-scope-consumer-20261216` conserve `KEEP_BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED`.
- `BLOCK_M04_SOURCE_READER_COMPATIBILITY`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, C2 `STOP/NON_EXECUTED`, N4/N5 `BLOCK` inchangés.
- Aucun credential, réseau, projet réel, service, Oracle, Quant, permission, STOP, coût, installation, déploiement ou activation touché.

## Prochaine action

M03 doit publier l'API de lease typée et fiable ; M04 pourra alors la consommer sans laisser le scope au caller. Après admission DEV synthétique distincte, exécuter le binder sur le commit Hermes épinglé avec le CAS M06 et vérifier la concurrence/cleanup sur le registre exact. Ne pas rebaser ou fusionner avant cette recette.
