# M03 S02/T2 — revue du consommateur natif des dépendances

Date : 2026-12-16  
Statut : `PASS_SCOPE_M03_T2_NATIVE_CONSUMER_SOURCE_REVIEW` / `FINDING_T2_DEPENDENCY_SCHEMA_NOT_CONSUMED` / `PARK_T2_CONTROLLER_ADOPTION`.

## Identité et périmètre

- Base exacte : `main@145d75fae0bf186dba8513878f3a77cf1e903da2`.
- Mandat : `MANDAT.md` blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- Instructions actives : `AGENTS.md` blob `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- SFD M03 : `docs/oracle/m03/03_SFD.md` blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- Stratégie M03 : `docs/oracle/m03/04_STRATEGIE_TESTS.md` blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.
- ETAT lu sur la même branche main : blob `e7b4d2e5138abc53c6dc7f12782d305ffbc0c684`.
- Reçu T2 cycle guard réutilisé sans rejeu : branche `m03/s02-t2-projector-cycle-guard-20261215`, commit `f85b654805f18406a6848c9f9ba8024bbf7d272a`, reçu `evidence/oracle/reuse/m03-native-restore-20261213/strategic-run-boundary/s02-t2-projector-cycle-guard-20261215/RECEIPT.md`.
- Reçu T2 dependency preflight réutilisé sans rejeu : branche `m03/s02-t2-dependency-preflight-20261215`, HEAD `66d63ec62c46013586f49d73198d06148b9041a7`, reçu `evidence/oracle/reuse/m03-native-restore-20261213/strategic-run-boundary/s02-t2-preflight-20261215/RECEIPT.md`.

## Sources exactes relues

| Fichier | Git blob | Lignes examinées |
|---|---|---|
| `jarvis/memory.py` | `74fe8113f3512d58450d3342d33ed8cdaebd8d56` | 14, 277–303 |
| `jarvis/supervisor.py` | `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea` | 56–111 |
| `jarvis/core.py` | `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601` | 18–24, 274–288 |
| `tests/test_supervisor.py` | `8ff2f7673efe28be32c85a1069fddba304b82c66` | 124–131 |

Le candidat `m03_graph_projection.py` existe dans le dépôt uniquement sous `evidence/oracle/reuse/m03-native-restore-20261213/strategic-run-boundary/late-dependency-dev/`, avec ses témoins ; aucun module `jarvis/m03_graph_projection.py` n'existe dans le package.

## Constats

1. `GitMemory.snapshot()` exige exactement `project` et `tasks` dans le manifeste, puis exactement sept champs par tâche : `op`, `name`, `expected`, `source_sha`, `label`, `priority`, `capability`. Aucun champ `depends_on`, `prerequisites` ou équivalent n'est accepté.
2. `Supervisor.admit_next()` classe les candidats par `(project.last_served, -priority)`. Le catalogue envoyé au backend ne contient que `task_id` et `label`. Aucun projecteur de graphe ou contrôle de prérequis n'est appelé.
3. `Store.claim()` sélectionne les tâches `PENDING` selon `project.last_served`, puis `task.priority`, puis `task.id`. La requête ne contient aucune condition de dépendance.
4. Le test maintenu `test_model_cannot_bypass_priority` vérifie que le modèle ne peut pas choisir une tâche de priorité inférieure hors du premier niveau. Il ne teste pas le blocage d'une tâche dont le prérequis n'est pas satisfait. Ce test existant n'a pas été rejoué.
5. Contrôle du candidat PR99 : branche `m03/t8-escalation-protocol-dev-20261215`, HEAD `a1b8c0c180a0661059223985c967eef91091ef9b`. La branche est divergée de main : 5 commits ahead / 113 behind, merge-base `d8197626e673ef6f91d9372c87bdf6d221765bf8`. `memory.py` garde le même blob que main ; le `supervisor.py` candidat `6edd1cd59e49543017f0b1bbe549cd4fc2d7c4de` n'ajoute pas de consommateur de dépendances. Aucun rebase, merge ou modification de PR.

## Exécution et challenge

Dix assertions statiques ont été exécutées sur les corps de fichiers retournés par GitHub au HEAD exact ci-dessus : `10/10 PASS`. Le détail est dans `terminal.log`.

Contre-exemple source-level : ajouter `depends_on` à une tâche déclenche `INVALID_TASK_CONTRACT` via la comparaison stricte des clés ; omettre cette relation laisse le superviseur et le Store incapables de distinguer A2 prête d'A2 encore dépendante de P. Une priorité explicite peut ordonner P et B, mais ne prouve pas que A2 reste bloquée jusqu'à la preuve de P.

## Verdict et limites

- Le garde de cycle T2 est réussi uniquement dans son scope de fixture synthétique ; il n'est pas raccordé au consommateur natif.
- L'ordre par priorité est implémenté, mais la dépendance n'est ni représentée ni appliquée dans le chemin `GitMemory → Supervisor → Store`.
- `PRIORITY_P_B_UNKNOWN` reste inchangé : le scénario visible ne fixe pas les données comparatives suffisantes pour choisir P contre B.
- Verdict : `PASS_SCOPE_M03_T2_NATIVE_CONSUMER_SOURCE_REVIEW` / `FINDING_T2_DEPENDENCY_SCHEMA_NOT_CONSUMED` / `PARK_T2_CONTROLLER_ADOPTION`.
- Ne pas patcher maintenant : le contrat BA/QA T2 n'est pas gelé ; PR99 est OPEN/DRAFT et fortement divergée ; le patch toucherait les mêmes surfaces de contrôle. `BLOCK_RUNTIME_ACCESS` demeure.
- Aucun test de package, modèle, runtime, Oracle ou Quant exécuté ; aucun code produit, PR, permission, quota, STOP, coût, service ou activation modifié.
- L'activité de l'ancien chat M03 reste `UNKNOWN`. Ce lot est une revue source indépendante ; aucune quiescence ou reprise exclusive n'est revendiquée. `ETAT.md` main n'a pas été modifié dans ce lot.

## Prochaine action

Après gel BA/QA des données de priorité et des règles de prérequis, raccorder le graphe au chemin natif existant de manière minimale, puis tester le refus d'A2 avant preuve de P, l'admission de P ou B selon priorité gelée, le cas P en échec avec progression B, le cycle et le changement de HEAD. Revue distincte requise avant toute adoption.
