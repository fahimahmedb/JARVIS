# M04 — acceptation du contrat callback M03 LeaseScope

Date : 16 décembre 2026.

**Verdict :** `PASS_SCOPE_M04_ACCEPTS_M03_LEASE_SCOPE_CALLBACK` / `BLOCK_SUPERVISOR_LEASE_WIRING_AND_TRUSTED_ORIGIN` / `PARK_NATIVE_BINDER_AND_RUNTIME`.

## Identités exactes

- Base `main` : `9ff3371939852038c6c3986a1ada93cae6b41fca`.
- Branche M04 evidence-only : `m04/lease-scope-callback-contract-acceptance-20261216`.
- Source M03 consommée : `m03/lease-backed-scope-producer-dev-20261216` @ `73450f14da91adb7702b5e2f5f8009498d220235`; reçu blob `2683e497b4a8a8ca57bb4ca616e269dab13ce7bd`; `jarvis/core.py` blob `8d94f837c7c40f39e9478fda6715012883c5c6fe`; `tests/test_core.py` blob `fccd5edd90bbccb9e13f99ae159a18be4faf4953`.
- Consommateur M04 main : `jarvis/m04_controller.py` blob `044a820bccb84ff87db9744c21e6953feddf1538`; `tests/test_m04_controller.py` blob `43f6e9932978bd11615ab3aac63110edcd11d27c`.
- Consommateur M04 candidat scope Hermes : `m04/controller-owned-registry-scope-20261216` @ `21f71a58bce9416c61afd181b92023476bfe75c`; contrôleur blob `be9c32b853a01f267f4903a2d2ca3217d53083fa`; test blob `5dd42cf924c594c129e59500ac64426c13f14d71`.

## Décision d'interface M04

M04 accepte le contrat callback DEV suivant, sans changement de code consommateur nécessaire :

1. M03 crée le scope par `Store.scope_for_lease(lease, grant.project)` depuis le chemin de confiance, avec `grant.project` provenant du grant fiable.
2. Le producteur transmet au contrôleur M04 le bound method `scope.is_running`, jamais une valeur booléenne figée.
3. M04 reçoit ce callback via `is_running`. Le contrôleur exige un callable et le résultat exact `True`; `False`, valeur non booléenne ou exception ferme le contexte et rend la révocation sticky.
4. Le callback doit venir du chemin Supervisor/M03 non exposé au modèle, au mobile ou à l'utilisateur. Un callback arbitraire caller-owned n'est pas accepté comme preuve de provenance.

La classe M03 `LeaseScope` est frozen et son `is_running()` renvoie un booléen après relecture de l'état DB/lease. La signature correspond au contrat M04. Le wrapper candidat `guarded_native_document_controller` transmet le même callback au contrôleur protégé.

## Test réellement exécuté

- CPython 3.13.5 / Linux 6.18.64 x86_64.
- Commande : `python3 -I -S -B /tmp/jarvis-m04-m03-lease-callback-witness.py`, exit 0.
- Résultat : 5 assertions PASS — callback M03 accepté ; révocation lease sticky après reprise ; dérive projet DB refusée ; exception et valeur truthy non booléenne fail-closed.
- Le witness utilise les corps source-derived de `LeaseScope.is_running` et du garde M04 ; `Store._active` est un fixture réduit, sans SQLite ni package complet.
- Witness SHA-256 : `ff4d6e32a66a8bbf4af124c0d6bde0a02dba835b567fd761cb9b885705dd7f49`.
- Terminal SHA-256 : `6389491d470f6662c3b0b7212cfcb9a2e033675735a7f5253db83ab83a3b3801`.
- Le témoin M03 8/8 est réutilisé sans rejeu ; les tests maintenus M03/M04 n'ont pas été exécutés dans un checkout complet.

## Limites et challenge

- Le candidat M03 n'est pas intégré ; `Supervisor.admit_next` et `Supervisor.cycle` ne publient/transmettent pas encore le bail exact. Aucun E2E producteur→M04 n'est démontré.
- `LeaseScope` est un handle in-process, pas une capability cryptographique ni une preuve d'identité du caller. Si `expected_project` ou le callback provient du modèle/mobile/utilisateur, l'acceptation M04 ne prouve rien.
- Origine de requête et `objective_version` restent non liés ; atomicité avec effet distant, credential isolation et STOP OS non démontrés.
- Le scope unique Hermes et le test du binder/CAS natif restent indépendants et non qualifiés.
- Aucun runtime, modèle, réseau, token, projet réel, service, Oracle, Quant, permission, STOP, coût, installation, déploiement, activation, merge ou promotion touché. C2 `STOP/NON_EXECUTED`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, N4/N5 `BLOCK` inchangés.

## Prochaine action

M03 câble le bail exact via un chemin Supervisor de confiance et passe `scope.is_running` à M04 ; origine de requête et version d'objectif sont résolues séparément. Après ce câblage et admission DEV synthétique, R07 teste la composition exacte sur checkout complet avec régression package et revue distincte. Ne pas intégrer le binder natif ni ouvrir LIVE avant ses preuves propres.
