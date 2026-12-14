# M01 — continuité I/O des 25 relevés d'archives, complément DEV du 14 décembre 2026

**PASS_SCOPE_M01_EXTENDED_ARCHIVE_IO_COUNTERS_ONLY / NO_CHANGE_REQUIRED (ressources et code).** Ce contrôle complète le [reçu existant](RECEIPT.md) sans remplacer le corpus de 19 relevés ni attribuer un run nouveau. Il porte sur les entrées archivées, pas sur l'état Oracle courant. Sujet initial main 99fba745d3d20f260db98288e01beaf8c1fbc478 ; base documentaire ae9c35a98c71c65a347b274e62f379c05b151d78.

## Entrées et test réellement exécuté

Sept fichiers exacts nommés dans RECEIPT.md relus via GitHub à 23fe49364d0b1216bf5b5d5bd40b99554344aba5, 7/7 SHA retournés égaux aux pins. Reprise des preuves d'identité et de composition (25 clés uniques, 9 groupes, blob calculé antérieurement db2ed3c591fee38b6ec5bed1ce2cb0cc2cbde77b). Le premier essai de recalcul autonome SHA/IO a rendu UNKNOWN (Action failed), sans résultat exploitable ; le second calcul JS a effectivement terminé, sans prétendre avoir réhaché les sept fichiers dans ce second essai.

Méthode : lire les lignes JSON originales ; former des groupes InvocationID (bijection nom/ID déjà établie dans le reçu précédent) ; trier par end_monotonic_ns ou monotonic_ns en BigInt ; extraire io.stat (un seul device 8:0 par relevé, six compteurs rbytes,wbytes,rios,wios,dbytes,dios) et workingset_refault_file ; vérifier temps strictement croissant et chaque compteur I/O adjacent non décroissant ; calculer fin moins début en BigInt ; répéter sur le sous-corpus 19. Pas de nouveau lancement Python m01_resource_report.py, pas de mesure native, pas d'inférence de continuité non observée entre deux points.

Résultat : 25/25 relevés avec les six compteurs présents, 9 groupes. 96 comparaisons adjacentes sur le corpus étendu (16 intervalles × 6), toutes non décroissantes ; 84 comparaisons sur le sous-corpus historique (14 × 6), également non décroissantes, soit 180 contrôles exécutés non indépendants. Par topologie : 13 intervalles exactement communs (78 comparaisons), un ancien intervalle compact désormais subdivisé (6 anciennes comparaisons de bornes), trois adjacences nouvelles (18 comparaisons : deux compact, une cold). Ne pas les présenter comme 180 cas indépendants. Quatre nouveaux groupes d'un relevé : delta UNKNOWN, non zéro.

| InvocationID | Relevés | Fenêtre ns | rbytes Δ | wbytes Δ | rios Δ | wios Δ | refault fichier Δ |
|---|---:|---:|---:|---:|---:|---:|---:|
| 7dd396c9b3804b31815055d6d6dd1bfc | 2 | 45032866553 | 134197248 | 33636352 | 3019 | 49 | 1943 |
| 55ece8ee2328428a8ca91cc25eafff04 | 2 | 79423533845 | 142462976 | 90112 | 3549 | 7 | 0 |
| 1537f3fd1f02499683280f0f9fc14e90 | 10 | 119957432784 | 164098048 | 33660928 | 3717 | 58 | 2194 |
| 415cd5cb0a6042f6bddf07231c3c0298 | 3 | 64557869021 | 259084288 | 14454784 | 3932 | 23 | 29177 |
| 2c2406791cf54e088954ff7a3b0ba87a | 4 | 15334423463 | 2666496 | 23425024 | 88 | 28 | 32 |

dbytes/dios Δ = 0 dans chacune des cinq fenêtres, non verdict de cycle complet. Sur les quatre autres groupes, aucune fenêtre.

## Contraste décisionnel

Les quatre premières lignes restent identiques au sous-corpus historique ; compact ajoute seulement un point intérieur. Cold dédié (ID 2c2406791cf54e088954ff7a3b0ba87a) : ancien début 4684000334355754 ns, nouveau 4683989068338426 ns, même fin 4684004402761889 ns. Anciennes lectures 163840 B / écritures 5758976 B / opérations 5/5 / refault 0 ; nouvelles lectures 2666496 B / écritures 23425024 B / opérations 88/28 / refault 32. L'ajout d'un début plus ancien rend visible l'activité précédemment hors fenêtre. Pas de changement du workload, du modèle, du pic ni du cap. Le reçu précédent attribue les quatre relevés à hermes_dev (phase entière 103.560197095s), pas une observation de la phase entière. Un refault observé ne prouve pas une dégradation critique ni une causalité de stockage ; absence de throttle observée ne prouve pas absence de contention.

**Décision :** conserver les deux périmètres et ne pas extrapoler à un coût complet ou à une comparaison à budget égal. Pour T-CU02/06/08, reprendre les compteurs d'une mission admise avant destruction du cgroup, avec marqueurs exacts et fenêtres complètes. T-CU03 NON_EXECUTED ; no-copy bind direct historique PARK, C2/R4/hôte partagé BLOCK inchangés. Aucun changement de code, seuil, réserve, droit, hôte, coût, activation ou ETAT.
