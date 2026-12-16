# M03 S02/T2 — challenge du HEAD avant claim et préparation du gel BA/QA

Date : 2026-12-16  
Statut : `PASS_SCOPE_M03_T2_SOURCE_RECONCILIATION` / `NO_NEW_ROOT_CAUSE_REUSE_T5_EXISTING_WORK_FINDING` / `PREPARATION_ONLY_NOT_FROZEN` / `PARK_T2_CONTROLLER_ADOPTION`.

## Identité et périmètre

- Base exacte : `main@ff0c245efc52ba186ef590180c3d8ddd8d38bea1`.
- MANDAT : blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- AGENTS : blob `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- SFD M03 : blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- Stratégie T1–T8 : blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.
- Sources main relues : `jarvis/memory.py` blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`; `jarvis/supervisor.py` blob `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`; `jarvis/core.py` blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- PR99 candidate : branche `m03/t8-escalation-protocol-dev-20261215`, HEAD `a1b8c0c180a0661059223985c967eef91091ef9b`, `jarvis/supervisor.py` blob `6edd1cd59e49543017f0b1bbe549cd4fc2d7c4de`, OPEN/DRAFT, 5 ahead / 116 behind main courant (merge-base `d8197626e673ef6f91d9372c87bdf6d221765bf8`).
- PR106 candidate : branche `m03/t7-stop-resume-quarantine-dev-20261216`, HEAD `3add8f8a86ec2ad7b18ee02ab03a54b97b07213f`, `jarvis/core.py` blob `4d34003bc6218bf993a6ebe2a93743733f6a1cf5`, OPEN/DRAFT, 8 ahead / 3 behind main courant (merge-base `145d75fae0bf186dba8513878f3a77cf1e903da2`).

## Preuves T2 réutilisées sans rejeu

- Préflight oracle de référence : reçu blob `55c76e827bfffbf6c1dda180190cfcb9a88ca49c`, 12/12 assertions, sans code produit. Il prouve A1 préservée, A2 bloquée tant que P n'est pas prouvée, P ou B admissibles, B encore admissible si P échoue, puis A2 et B admissibles après preuve de P. Il ne contient pas les données permettant de choisir P contre B.
- Garde de cycle du projecteur : reçu blob `abcdce19d22ca454d86c0c9841718305867229b3`, 5/5 scénarios synthétiques ; le correctif utilise `graphlib.TopologicalSorter` et renvoie UNKNOWN sur cycle. Aucun raccord natif.
- Revue du consommateur natif : reçu blob `b2368e386ba62f440f3720e329a72f9ec145a4a2`, terminal blob `1b52190cc9308da5d4a216a5207739e61f05e6ae`, 10/10 assertions statiques ; schéma des dépendances absent du manifeste et non consommé par Supervisor/Store. Ces lots ne sont pas rejoués.

## Challenge source-level exécuté

Huit assertions ont été exécutées dans la session sur les corps exacts renvoyés par GitHub ; résultats détaillés dans `source-assertions.log`.

1. Le manifeste ne déclare que `op,name,expected,source_sha,label,priority,capability`.
2. `GitMemory.snapshot()` refuse toute clé de tâche supplémentaire.
3. `Supervisor.admit_next()` retourne `EXISTING_WORK` dès qu'une tâche est PENDING/LEASED, avant l'appel à `memory.snapshot()`.
4. `Supervisor.cycle()` appelle ensuite `Store.run_once()` après le résultat de `admit_next()`.
5. `Store.claim()` sélectionne les tâches PENDING sans prédicat de dépendance.
6. L'expiration d'un bail remet une tâche à PENDING si `attempts < MAX_ATTEMPTS`, avant la sélection.
7. Le candidat PR99 conserve le même court-circuit `EXISTING_WORK` avant snapshot et appelle aussi `run_once()`.
8. Le corps de `Store.claim()` dans PR106 est byte-identique à celui de main.

Résultat : **8/8 PASS**. Ce sont des assertions source-level dans la session d'outillage qui réutilisent le finding T5 déjà démontré ; elles ne créent pas un finding indépendant. Aucun shell, code retour de processus, test package ou runtime n'est revendiqué.

## Réconciliation avec T5 — pas de finding indépendant

Le contrôle de non-duplication a retrouvé le reçu T5 déjà consigné dans ETAT et sur #21 :

- T5 reçu : branche `m03/t5-objective-withdrawal-dev-20261216`, blob `4fc182d4ea70ebadf7d09db4b75ce5a20d4c13fe`.
- T5 terminal : blob `85d3fd3f87bda88f0445f14eca399b523724243e`.
- T5 témoin réduit : blob `9f11849a918b4913072ed16c619991ff4f6cf9e3`, SHA-256 `bde80fb4ed986205b26cf5b03d959e894d1c40d2f7fde697588a0c40f6b2517c`.
- Résultat T5 : 6/6 tests synthétiques PASS ; le témoin montre déjà A2 PENDING exécutée après que le snapshot courant l'a retirée, parce que `admit_next` retourne `EXISTING_WORK` avant GitMemory, puis `cycle` appelle `run_once`.
- Les blobs source T5 (`core.py` `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`, `supervisor.py` `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`, `memory.py` `74fe8113f3512d58450d3342d33ed8cdaebd8d56`) sont identiques aux blobs main utilisés dans le présent lot.

Les huit assertions de ce lot revalident cette structure sur main et les branches candidates PR99/PR106. Elles ne constituent ni un nouveau témoin T2, ni une nouvelle cause racine. Le cas T2 « P découvert alors qu'A2 est déjà PENDING » est une variante de couverture à ajouter au contrat de test du finding T5 existant ; il ne doit pas être compté comme un finding indépendant ni comme une preuve produit supplémentaire.

Disposition corrigée : `NO_NEW_ROOT_CAUSE_REUSE_T5_EXISTING_WORK_FINDING`. Le défaut de fraîcheur/neutralisation reste ouvert au niveau produit ; sa résolution doit couvrir ensemble le retrait d'objectif T5 et l'ajout tardif de prérequis T2, avant claim/effet.

## Dépendances concurrentes et résidu T7/T8

- PR99 modifie notamment `Supervisor.admit_next()`, `Store.submit()`, `model.py`, les tests et les documents SFD/stratégie. Le candidat ne consomme pas le graphe ; sa branche est très en retard sur main. Ne pas rebaser/merger ou patcher le même consommateur avant réconciliation.
- PR106 corrige seulement la transition STOP dans `Store.stop()`. Son `Store.claim()` est inchangé par rapport à main : l'expiration de bail peut toujours remettre un effet ambigu à PENDING. La revue Transverse #7756225920 et l'addendum M03 #7756238940 conservent ce résidu. T2 doit préserver STOP et ne pas masquer/résoudre implicitement T7.
- Aucun rebase, merge ou intégration des PR99/PR106 n'a été effectué.

## Proposition de gel BA/QA — NON FROZEN

Les décisions suivantes restent à fixer par BA/QA distincts avant tout patch ; aucun seuil, valeur ni ordre n'est inventé ici.

1. **Schéma des dépendances :** nom/type du champ, valeur par défaut pour les tâches sans prérequis, cardinalité, identifiants référencés, unicité, interdiction d'auto-référence et règle des références absentes ou inter-projets. Le champ `depends_on` n'est pas présumé adopté.
2. **Satisfaction d'un prérequis :** définir l'usage de l'état existant `DONE_VERIFIED` et de la ligne `receipts` correspondante (task_id/generation). Un simple statut non accompagné de la preuve canonique ne doit pas être réputé suffisant ; la règle exacte de liaison HEAD/source reste à geler.
3. **HEAD dynamique :** définir quand une modification du manifeste invalide/recalcule les décisions, y compris après admission de A2 mais avant claim/effet ; ne pas remettre automatiquement un bail LEASED ambigu en file.
4. **Ordre P/B :** fournir les valeurs/priorités réelles de P et B, leurs durées/échéances si pertinentes, la capacité disponible et la règle d'arbitrage avec `project.last_served`. La stratégie dit « selon priorité », mais la fixture ne fixe aucune donnée comparative ; `PRIORITY_P_B_UNKNOWN` demeure.
5. **Cas de refus et reprise :** référence absente, doublon, auto-dépendance, cycle, prérequis non prouvé, P en échec, HEAD changé, STOP/RESUME et bail expiré. Aucun nouvel état de base de données n'est proposé ici.
6. **Préservation :** A1 et son reçu vérifié restent inchangés ; P échoué laisse B admissible et A2 bloquée ; P prouvé rend A2 admissible ; aucun effet ambigu n'est rejoué.
7. **Tests minimaux avant adoption :** nouvelle dépendance alors que A2 est déjà PENDING ; HEAD changé entre admission et claim ; refus d'A2 avant preuve de P ; choix P/B selon données gelées ; P en échec avec progression B ; cycle et référence absente ; préservation A1 ; régression lease-expiry/STOP.

## Verdict et limites

- `PASS_SCOPE_M03_T2_SOURCE_RECONCILIATION` / `NO_NEW_ROOT_CAUSE_REUSE_T5_EXISTING_WORK_FINDING`.
- `PREPARATION_ONLY / NOT_FROZEN / PARK_T2_CONTROLLER_ADOPTION`.
- `PRIORITY_P_B_UNKNOWN` et `BLOCK_RUNTIME_ACCESS` inchangés.
- Aucun test de package, modèle, runtime, Oracle ou Quant exécuté ; aucun code produit, main, PR, permission, quota, STOP, coût, service ou activation modifié.
- Activité de l'ancien chat M03 : UNKNOWN ; aucune cessation, exclusivité ou quiescence revendiquée.

## Prochaine action

Réutiliser le finding T5 existant comme cause racine ; faire couvrir par le gel BA/QA la variante T2 d'ajout tardif de P, le schéma de dépendance, le point de revalidation HEAD/claim et les données P/B ; réconcilier PR99 et PR106 ainsi que le résidu T7 lease-expiry ; ensuite seulement concevoir le patch minimal sur le chemin natif et ses tests, puis revue distincte avant adoption.


## Addendum de fraîcheur et de concurrence — main courant 488a80de

Observation ultérieure, sans rejeu ni modification des branches candidates :

- Main courant : `488a80de47675f3c0417a439c7649a3936df4e3b`, ETAT blob `60a5cd4da04e7f121ec2d0b432bde04a0c236009`. Le commit 488a80de est un ajout documentaire M01 ; les sources SFD/stratégie M03 restent aux blobs épinglés ci-dessus.
- La réconciliation de chemins PR99 est maintenant déjà consignée par main au commit `347b6ce6a09b31a526c1f728e9c06d02d37098cd` : depuis le merge-base `d8197626e673ef6f91d9372c87bdf6d221765bf8`, 18 chemins main contre 10 chemins PR99, intersection vide. Cela établit uniquement l'absence de conflit par chemin dans ce snapshot, pas l'absence de conflit sémantique.
- PR99 : HEAD `a1b8c0c180a0661059223985c967eef91091ef9b`, OPEN/DRAFT, 5 ahead / 121 behind main courant ; l'API PR renvoie mergeable=true, mais aucune revue formelle ni status check/workflow n'est démontré. Le commentaire Transverse `#7756252609` relève un finding T5 supplémentaire sur le même chemin : le dernier `memory.assert_current(snap)` précède la construction du spec et `Store.submit`, tandis que le CAS natif compare `event_count`, pas le HEAD Git/manifeste ; une dérive après assertion peut donc encore être admise. Ce finding est un commentaire de challenge, pas une revue formelle ni un test T8 exécuté.
- Conséquence T2 : le cas « P ajouté alors qu'A2 est PENDING » réutilise le court-circuit T5 déjà prouvé ; le raccord devra aussi lier la version du manifeste au submit et à la frontière claim/effet. Ne pas traiter la seule relecture du manifeste comme suffisante.
- PR106 : HEAD `3add8f8a86ec2ad7b18ee02ab03a54b97b07213f`, OPEN/DRAFT, 8 ahead / 8 behind ; le corps de `Store.claim` reste byte-identique à main et l'expiration de bail peut toujours remettre un effet ambigu à PENDING. Le résidu T7 n'est pas résolu.
- La branche de ce reçu T2 est maintenant 5 ahead / 5 behind main, uniquement ses deux fichiers evidence-only ; la branche T11 est 3 ahead / 3 behind, uniquement ses trois fichiers evidence-only. Aucun rebase/merge n'est justifié ou effectué.

Mise à jour de la prochaine action : la réconciliation **par chemins** PR99 est acquise et ne doit pas être répétée. Restent la réconciliation sémantique du drift T5 dans PR99, le traitement du résidu T7 lease-expiry dans PR106, puis le gel BA/QA du schéma des prérequis et des données P/B ; seulement ensuite, patch minimal T2 et tests natifs sur branche rafraîchie.