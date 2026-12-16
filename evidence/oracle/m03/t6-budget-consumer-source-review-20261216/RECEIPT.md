# M03 T6 — revue du consommateur budgétaire natif

**Verdict :** `PASS_SCOPE_M03_T6_SOURCE_CONSUMER_REVIEW` / `PARK_PRODUCT_T6_NOT_IMPLEMENTED` / `NO_CHANGE_REQUIRED`.

## Identité et périmètre

- Base `main` inspectée : `95fd80f21344ae825bf3ede04762ec0ef7a67ac0`.
- SFD M03 : `docs/oracle/m03/03_SFD.md`, blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- Stratégie M03 : `docs/oracle/m03/04_STRATEGIE_TESTS.md`, blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.
- Reçu T6 fixture existant : branche `m03/t6-budget-reserve-fixture-dev-20261216`, commit `2b00699629178ecb7b65a4d43d2fc8fbb682d3cd`, blob reçu `cbbed9560184373f8f57477bc0a6a482a6e9b497`. Aucun test T6 rejoué.
- Revue strictement statique et read-only. Aucun code, test, service, runtime, ressource, permission, quota réel, STOP ou activation modifié.

## Exigence examinée

M03 S05 demande un budget global réservé avant chaque action, cumulant planification, enfants, revues, outils, retries, temps mur et réserve de vérification/reprise ; la consommation doit survivre aux cycles et interruptions. La simple limite d'un appel isolé ne satisfait pas ce contrat.

## Preuves primaires

- `jarvis/core.py`, blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601` : table `quota` initialisée avec `synthetic=2`; `Store.simulate_quota` porte le commentaire explicite `Test-only accounting`, écrit seulement des événements `SIMULATED_*` et expose `synthetic_quota_remaining`. Ce n'est pas une réservation de mission ni une réserve de vérification.
- `jarvis/supervisor.py`, blob `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea` : aucun chemin de budget, quota, réserve, dépense ou consommation.
- `jarvis/daemon.py` `e96c5e6f9fbbaab1dc9305a830b77d3122fa0169`, `jarvis/worker.py` `faae855751db9840e679b4903907d3e3837439d1`, `jarvis/pilot.py` `9f36c0d420620c9ff4ff3a883047d98063b44ff0`, `jarvis/tools.py` `a70f72172a78d96e9d5f4e64d5d3599b2d87f2f7`, `jarvis/oracle_wake.py` `35da234b86bf998ad9cf39df48ac7fcfb01b1dd7`, `jarvis/dashboard.py` `f98d86959471532eaa6b1e2e0c7d3be8b6b719ce`, `jarvis/memory.py` `74fe8113f3512d58450d3342d33ed8cdaebd8d56`, `jarvis/model.py` `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4`, `jarvis/model_transport.py` `5f983cca66650e0220566db8828c92eacc3e0a54` : aucun consommateur de budget stratégique identifié par recherche statique des termes `quota/budget/reserve/cost/token/remaining/spend/charge`.
- **Contre-exemple examiné :** `jarvis/github_document.py`, blob `13b895e77c469aac565068a063cf4ee0d8c9cd27`, possède bien un plafond local `max_calls` et une échéance monotone `wall_seconds` dans `GhReadOnlyGet`. Le compteur est créé dans le constructeur de l'adaptateur, décrémenté par requête GET et limité à cette instance. `jarvis/m04_controller.py`, blob `044a820bccb84ff87db9744c21e6953feddf1538`, transmet ces plafonds au lecteur M04. C'est une enveloppe bornée de lecture documentaire, pas un budget cumulatif de mission : elle ne couvre pas les enfants, la planification, les revues, les retries inter-cycles, ni une réserve de vérification persistée.
- `tests/test_m04_mission_budget.py`, blob `d121edabb9377af46eea9ad3a157428781b7ae31`, est une régression synthétique de forme de mission pour le contrôleur M04. Elle fixe `max_calls=128` et `wall_seconds=120` pour la lecture ; elle ne consomme ni ne qualifie le budget stratégique M03.
- Comparaison GitHub entre `f9de877f160c04154e23b4ce30d905cd8795c68b` et la base revue `95fd80f21344ae825bf3ede04762ec0ef7a67ac0` : 5 commits, 9 chemins modifiés, aucun module produit `jarvis/*.py` modifié ; les pins de code ci-dessus restent ceux du HEAD revu.

## Challenge et décision

Le lecteur M04 prouve qu'une limite de requêtes et de temps par instance existe déjà ; l'ignorer serait trop large. Mais la présenter comme consommateur S05 serait une fausse équivalence : ni cumul de mission, ni réservation préalable globale, ni réserve de vérification durable ne sont démontrés.

**Décision :** conserver `PARK_PRODUCT_T6_NOT_IMPLEMENTED`. Réutiliser le plafond M04 seulement dans son périmètre de lecture. Ne pas construire de second ledger, file ou scheduler. Réouvrir T6 uniquement si un consommateur stratégique natif et son admission deviennent observables ; aucun contrôle supplémentaire n'est justifié tant que cette condition ne change pas.

## Exécution et limites

- Tests exécutés dans cette revue : aucun ; lecture statique uniquement.
- Tests existants réutilisés comme contexte : le reçu T6 rapporte 10/10 sur son fixture, mais il n'a pas été rejoué ici.
- Runtime, Astra, Oracle, Quant, projet réel, autorité effective, budget réel et admission : non observés et non qualifiés.
- Aucun changement de critères, de coût, de droits, de STOP, de PR20 ou de PR99.
