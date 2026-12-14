# M01 — six instantanés hors corpus principal, complément du 14 décembre 2026

PASS_SCOPE_M01_ARCHIVE_SUPPLEMENT_RECONCILIATION_DEV_ONLY / NO_CHANGE_REQUIRED (code). Complément distinct du [reçu 19 relevés](../RECEIPT.md), PR58 HEAD efbd3bcf587c7df5ff12ad61f080b13ad1a20280 préservé pour revue. Aucun remplacement du corpus historique, aucun test natif nouveau. Le contrôle CLI historique de trois instantanés pris séparément (#7706655795) est réutilisé, non rejoué. Sujet de lecture main aa5cdac6b208b8279ae9df7428735f42ff2ea903.

## Sources primaires et composition

Sept objets complets lus et Git SHA-1 recalculé en JS avant calcul (vecteurs vide/abc vérifiés). Archive de référence evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl blob ce22ad50dd12de6dc63dbd58715d82857f94c5cd, 54807 B. Six fichiers séparés dans evidence/oracle/reuse/m02-dedicated-model-20261213/ :

| Snapshot | Blob | InvocationID | Nature du delta |
|---|---|---|---|
| community-diag64k-m01-snapshot.json | 0e0975b46fc4621166a139e6efd9a49f835c0245 | 85083c0aa7b340f0bdaf37840ee8062e | nouveau groupe dans cette composition |
| devpair-compact-m01-snapshot.json | f3b85b1254b3da73748e2523b5493305df43622c | 415cd5cb0a6042f6bddf07231c3c0298 | observation intermédiaire d'un groupe existant |
| native-exclusive-arm-m01-snapshot.json | d2a815749b570412f74d5127ffbf0806319ae6fd | 2c2406791cf54e088954ff7a3b0ba87a | observation antérieure d'un groupe existant |
| native-prefix-m01-snapshot.json | 71269a8c96ffdfbfd635c40876ef80f2769d1368 | cfe1327297e04f2a9b2aeb7691e7469a | nouveau groupe dans cette composition |
| native-prefix-one-m01-snapshot.json | 069f96a4e354b82e6b757d9c39a263454f137b57 | 812c7c3054854772a8640c04382d8ebb | nouveau groupe dans cette composition |
| pilot-decision8k-m01-snapshot.json | ef3d63340c5893171baa8718daca94b10d4f3ea3 | be0d23be360d4cc2a7aafc140680d356 | nouveau groupe dans cette composition |

Calcul JS réellement exécuté : conserver les lignes JSON originales (retirer seulement terminaison d'espace de fin de fichier), concaténer puis trier par end_monotonic_ns ou monotonic_ns, joindre par LF et ajouter LF terminal. Corpus calculé en mémoire **72352 octets, Git blob db2ed3c591fee38b6ec5bed1ce2cb0cc2cbde77b** (pas un nouvel objet publié, pas une modification des sources). 25/25 clés (unit, InvocationID, instant monotone) distinctes, 9 groupes, identité device/inode et cap stables dans chaque groupe; temps strictement croissants, peak non décroissant et >= current, continuité non décroissante des 3 événements mémoire, 2 compteurs CPU, refault/pgmajfault et 3 PSI full sur valeurs disponibles. Il ne s'agit pas d'une réexécution de m01_resource_report.py ni d'une preuve de continuité I/O par device. Les quatre groupes d'un seul instantané n'ont aucune fenêtre mesurée.

## Résultat réellement calculé

| Groupe | Relevés (avant/après) | Peak B | Cap B | max/oom/kill |
|---|---:|---:|---:|---|
| mmap | 2/2 | 4666970112 | 4831838208 | 0/0/0 |
| direct | 2/2 | 4743151616 | 4831838208 | 0/0/0 |
| nonstream | 10/10 | 4831838208 | 4831838208 | 373/0/0 |
| compact | 2/3 | 4831838208 | 4831838208 | 1141/0/0 |
| cold dédié | 3/4 | 4671229952 | 9663676416 | 0/0/0 |
| community | 0/1 | 4787449856 | 4831838208 | 0/0/0 |
| prefix-zero | 0/1 | 4831838208 | 4831838208 | 303/0/0 |
| prefix-one | 0/1 | 4831838208 | 4831838208 | 838/0/0 |
| pilot8k | 0/1 | 3750883328 | 4831838208 | 0/0/0 |

4 groupes avec plafond/événement max observé, 0 OOM/kill observé. 25/25 swap current =0, swap max =0. Cela ne prouve ni absence de swap entre relevés ni absence d'OOM après eux.

Compact : la nouvelle observation est située à l'intérieur de la fenêtre historique; mêmes bornes, delta CPU 28.089484s, throttling 28.592491s, intervalle 64.557869021s. Son ID confirme le groupe cgroup, mais n'ajoute pas l'InvocationID au journal outer; attribution de mission toujours UNKNOWN. Ni nom de fichier ni concordance temporelle ne remplace le marqueur d'identité.

Cold : nouveau premier relevé, fenêtre de 4.068406135 à **15.334423463s**, CPU 7.699695 à **23.908597s**, throttling observé toujours 0. Le dernier relevé et le pic restent identiques. Les quatre relevés sont dans hermes_dev; cette fenêtre n'est pas le coût de la phase entière (103.560197095s), ni un benchmark comparatif.

## Trois raccords exacts additionnels réellement exécutés

JS : comparer nom et ID de chaque snapshot au marqueur Running as unit de son outer, puis vérifier que les deux bornes du relevé sont dans la phase fermée. Résultat :
- native-exclusive-arm → native-exclusive-arm-cold-outer.log 876704a4fc8f733312dc3bd224f52d2f6146b3d4 : même ID, hermes_dev, route0.
- native-prefix → native-prefix-zero-outer.log 82c0352e6bc38d0415ef86f4a8bce4f45b3c74a9 : même ID, parent transient_execution seulement, enfants model_child/hermes_dev non terminés, route55.
- pilot-decision8k → pilot-decision8k-outer.log 2c1eafc9a8666db3911e691051d61194a772f076 : même ID, pilot_direct dans model_child, route41.

Les trois autres instantanés ne trouvent pas de marqueur ID dans leur outer (compact, community, prefix-one), malgré correspondance de nom. **Corpus étendu : 20/25 relevés et 6/9 groupes joints exactement, 5 relevés/3 groupes non attribués.** Les 17/19 et 4/5 du reçu original restent corrects pour son corpus. Pas de nouvelle mesure, de conclusion d'efficacité ni de changement de code, seuil, réserve, droit, hôte, coût, activation ou ETAT. T-CU03 NON_EXECUTED; utiliser les fenêtres élargies comme observations partielles, pas comme preuve de mission complète.
