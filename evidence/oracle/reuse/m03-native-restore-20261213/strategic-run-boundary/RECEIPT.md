# M03 — REUSE Astra S01/S02, frontière temporelle du ledger natif (DEV)

Date 2026-12-14. Mandat continu OWNER #7684803424 ; AGENTS.md à 926934914541194af5636fe7eb43809c82910969 puis main 911b860c3e8c091caa3f275d990ebeb92b9b7fb6. PARK administration ; aucune autorité hôte ni activation nouvelle.

## Entrées exactes
- Support e787a4d1f3cc1e400fff9d967d694c7148fe6e9c : m03_graph_projection.py 2f9db5df74023f36b4ea671e3d8104b0e7beb3a6 et impact_excerpt.py ae3466fdae146e20b8045cba71dc85a8a9cdbf94.
- Astra II strategy.py f7317e0d44448d75efd19e7cf4bfe7b6d6202592 à 75b3a1651086fe208aac710ac18ebce354fee9ee ; impact exact, require et label reproduits.
- Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64, hermes_cli/kanban_db.py a2d337774b868f194f93f445f844ecc9c4b8d814. native_tables.sql contient trois CREATE TABLE natifs (tasks, task_links, task_runs), seuls les commentaires sont retirés, sans migrations ni dispatcher ; 2198 octets FNV32 e8d38652, blob c76b9e8ea1918f02019d02e7715610b46fcd7d5f.

## Effet discriminant réellement exécuté
SQLite 3.46.1 / Python 3.13.5, conteneur local isolé. Ancien support PID1042 exit1 : 4/7, trois incohérences de run (fin texte, fin antérieure au départ, départ texte) considérées DEV_GRAPH_ONLY au lieu de RECONCILE, sans propagation. SQLite autorise effectivement ces valeurs dans le DDL natif. Ce contre-exemple est une fixture, pas un incident observé sur le board réel.
Correction minimale run-ledger-boundary.patch : second EXISTS limité aux runs de la tâche visible, détection du type de départ/fin ou ordre temporel incohérent, invalid_run_tasks distinct de open_claims ; union dans l'invalidation Astra. Aucun statut terminal inventé, aucune assimilation de l'incohérence à un worker actif.
Nouveau PID1065 exit0 : 7/7, propagation a→b des trois incohérences, cas clos valides reclaimed/todo préservés (égalité départ/fin admise), run ouvert maintenu, erreur hors scope non divulguée. Chaque fixture SQLite sur disque : écrivain fermé avant lecture, URI mode=ro + query_only et transaction, hash DB avant/après identique, aucun sidecar, execution_authorized=false, quiescence UNKNOWN. Toute horloge incohérente appelle réconciliation, sans conclusion d'incident ni de run vivant. Scratch et 14 fixtures temporaires supprimés (aucun répertoire restant). Patch reproduit avec --fuzz=0, cmp identique, candidat 1c0370c3bc6a772138d907074b8d39b1069a402d.

## Reproduction
Sur un scratch distinct, déposer les deux sources support exactes, native_tables.sql, test_native_run_boundary.py et run-ledger-boundary.patch, contrôler les pins. Exécuter python -I -B test_native_run_boundary.py m03_graph_projection.py (RED attendu exit1), puis appliquer le patch sur copie de m03_graph_projection.py avec fuzz=0, contrôler le blob candidat ci-dessus, exécuter le même test sur la copie (GREEN exit0). Pas de board JARVIS réel ni de chemin réseau.

## Décision de raccord
Consommer le support avec ce delta à la prochaine entrée scope + fraîcheur attestées par le contrôleur, dans sa transaction RO. Ne pas transformer le lecteur fermé M03 actuel (freshness UNKNOWN) en source actuelle. Ni port, ni scheduler, ni mutation, ni autorité, ni preuve de complétion, de quiescence, de valeur ou de budget. Pas de nouvelle obligation M05 ; pas de qualification INT/N4/N5. L'effet R4 natif reste NON_EXECUTED : instruction OWNER de ne pas lancer sur l'hôte et admission propre à établir. Reprise exacte du wrapper R4 2b503af87d05bd7cf2760d4569cbd5c7747a4022 ; preuve primaire locale distincte PID778, journal db9c6afece299b448e43760a83f2420d29cf6ab7, 14/14 exit0, RED2/2 historiques reproduits, doubles subprocess uniquement. Ne pas additionner ces suites ni rejouer.

Artefacts (blobs rehashés local/distant) : patch 905ddb298a62a5a09bce94f15c1c90b9ccb72ea8, test 91ed99373e99dd67fdb940e20d45f7063fc9247c, RED 59932afff19b62a55d0feff7adb40d41af290c7e, GREEN 89f0e00daac809d138a939bd2e5b083ae21a3ead. Revue indépendante non réalisée. Aucun changement de main/ETAT, droits, accès hôte, service, coût additionnel ni effet partagé.
