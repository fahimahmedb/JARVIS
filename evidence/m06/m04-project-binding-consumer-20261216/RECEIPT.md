# M06 — consommation du garde de liaison projet M03/M04

Date: 2026-12-16  
Verdict: PASS_SCOPE_M04_PROJECT_BINDING_GUARD_FUNCTION_CONSUMED / NO_CHANGE_REQUIRED_TO_M06_STATIC_CROSSWALK / PARK_ACTUAL_M04_BRIDGE_EXECUTION / BLOCK_FULL_CHECKOUT_REGRESSION

## Sujet et identités

M06 consomme le nouveau reçu M04 sans rejouer son témoin ni ses tests.

- M04 branche candidate: m04/controller-m03-project-binding-20261216, HEAD 5ae667f920f9b87b2d24045b61520e4eb854ec7d.
- Source candidate: jarvis/m04_controller.py, blob 77450c3f3bdbb204b610fe25c7c974a6814b2a56, commit 818c6cec17eed67036c3ae216749eecbb2691e5f.
- Régression ajoutée: tests/test_m04_controller.py, blob 4aca563e93969bab07b9b9713072bf7b6648f237, commit d7b5a8723c6a1e11beebbbbe4d08d4bddf153dbb.
- Reçu M04: blob 1c99ad518d92404ac68631d6b9a8078bc75ca69f; témoin blob 978c875cb5ae565ea3194738392f830a7617e08c; terminal blob 3d322e016b3a4c15d3e95f3c508373bed5eb0279.
- Main au début de la revue: 72e288963e0be7878a25f4369fcac3222df359e0; son jarvis/m04_controller.py reste au blob 044a820bccb84ff87db9744c21e6953feddf1538. La candidate n'est pas intégrée.
- Revue M06 antérieure du registre Hermes: commit f2c1b44a0b9cdfdbf8059e079a21230c0c14b68f, REGISTRY_API_REVIEW.md blob 3a2ca97e6ec4ca6fd5ec244aefdd5153e367511d.
- Source pins de cette consommation: SOURCE_PINS.json, blob 0c9c476f4e71776032f831559e33e084c8a1a5b3.

## Ce que le garde candidate démontre

Le contrôleur exige maintenant un m03_scope de type list/tuple, avec un identifiant projet string à l'index 1, et refuse si m03_scope[1] != grant.project. Le refus DOCUMENT_CONTROLLER_PROJECT_SCOPE intervient avant la construction du transport GitHub. Le contrôleur conserve aussi une latch fail-closed pour false/unknown/exception, exige le grant exact, et invalide le contexte sur CANONICAL_HEAD_DRIFT.

Le témoin M04 fonctionnel source-transcribed/stubs rapporte 5 refus de scope, 2 scopes nominaux, 4 refus de gardes STOP/UNKNOWN/exception et 2 constructions du transport stub. CPython 3.13.5, exit 0, stderr vide. Le témoin n'importe pas le package complet.

## Ce qui n'est pas démontré

- tests/test_m04_controller.py n'a pas été exécuté. La vérification effectuée par M04 est une compilation syntaxique/bytecode des deux fichiers exacts, pas une exécution des cas de régression.
- Le garde reçoit m03_scope du caller de confiance; il ne prouve ni provenance, ni fraîcheur, ni autorité du statut M03.
- STOP/quiescence réelle, isolation du credential, admission de projet, route M03→M04→M05 et effets distants non démontrés.
- Le crosswalk M06 M04→Hermes reste une compatibilité d'API statique; aucun binder M04, registre Hermes, find_many dispatch ou deregistration n'a été exécuté dans ce lot.
- Le modèle/runtime M02 n'est pas admis; les tests M03 T8 de transport ne valent pas exécution GPT-OSS.

## Décision M06

Le finding de liaison projet a maintenant un garde DEV function-level candidat. Cela réduit le risque de composition p1/p2 au niveau de cette fonction, mais ne ferme pas le bridge F29. Garder PASS_SCOPE_M04_PROJECT_BINDING_GUARD_FUNCTION_CONSUMED, BLOCK_FULL_CHECKOUT_REGRESSION et PARK_ACTUAL_M04_BRIDGE_EXECUTION. Aucun patch M06/M04, rebase, merge ou activation.

Prochaine étape utile, seulement dans un contexte DEV synthétique admis: exécuter le checkout exact et les tests maintenus, puis exercer le binder M04 réel à travers le registre Hermes épinglé, vérifier find_many schema/dispatch et deregistration. La provenance/fraîcheur du scope M03 et STOP restent une vérification distincte.

## Coordination et autorité

Le dernier commentaire M06 visible au début de cette consommation était #7755386252 (R08 G01); ce lot M04 est distinct. L'activité physique de l'ancien fil reste UNKNOWN. Aucun modèle, runtime, Oracle, Quant, projet réel, secret, permission, STOP, PR, main source ou coût modifié. Pas de revue QA indépendante revendiquée.
