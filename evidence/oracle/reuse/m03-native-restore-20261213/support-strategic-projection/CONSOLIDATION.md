# Consolidation M03 — 14 décembre 2026

REUSE du support e787a4d1f3cc1e400fff9d967d694c7148fe6e9c et du correctif titulaire M03 documenté dans le [reçu exact](https://github.com/fahimahmedb/JARVIS/blob/8dd96c209a51013d72154061a68f015f16c20644/evidence/oracle/reuse/m03-native-restore-20261213/strategic-run-boundary/RECEIPT.md), blob 06a59a8ef7a1e5beb4f81189565d9198807e3284. Le patch 905ddb298a62a5a09bce94f15c1c90b9ccb72ea8 a été appliqué localement avec --fuzz=0 sur le code exact 2f9db5df74023f36b4ea671e3d8104b0e7beb3a6. Candidat 1c0370c3bc6a772138d907074b8d39b1069a402d = candidat M03, aucune nouvelle logique produit.

Composition avec l'ancien test e03374ea727e1960efa5e6fadf97f88463439047 : PID493, Python3.13.5, SQLite3.46.1, exit1 (5 échecs et 1 erreur : la fixture ne possédait pas started_at). Correction minimale du DDL de fixture et quatre INSERT synthétiques, sans modifier les assertions : test 503684f3809fb1bffb8f09c90b22af9e6afd648f. PID514 exit0, 11/11. Logs composition-red.log 221e97a357f39a3bae531c8d497d41b4ea4ce777 et composition-green.log 7f44b82d33673389da2d449c2c226bc92b42c2aa, hash-object locaux = distants. La suite native M03 (7/7 au PID1065 selon reçu) portait déjà sur exactement ce blob produit ; elle et le DDL natif sont réunis ici sans réexécution ni modification, blobs 91ed99373e99dd67fdb940e20d45f7063fc9247c et c76b9e8ea1918f02019d02e7715610b46fcd7d5f. Aucun total cumulatif revendiqué.

Reproduction locale, depuis ce répertoire :
```sh
python -B test_m03_graph_projection.py
python -I -B test_native_run_boundary.py m03_graph_projection.py
```

Le support reste une projection DEV SQLite d'un lecteur déjà autorisé ; pas de board réel, preuve de fraîcheur/autorité, ordonnanceur, quiescence, clôture, qualification N4/N5 ni activation. Ne pas modifier le contrôleur R4 gelé. Aucun gate M05, coût, droit, main ou ETAT modifié.
