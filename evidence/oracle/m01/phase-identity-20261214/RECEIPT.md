# M01 — raccord identité et phases des archives, 14 décembre 2026

**PASS_SCOPE_M01_ARCHIVE_IDENTITY_JOIN_AND_PHASE_BOUNDS_DEV_ONLY / PASS_SCOPE_M01_DIRECT_ARCHIVE_FAIL_CLOSED_ONLY / NO_CHANGE_REQUIRED (code).** Deux contrôles distincts hors hôte, pas de nouveau run Oracle, pas d'admission. Sujet exact main `aa5cdac6b208b8279ae9df7428735f42ff2ea903`, base de livraison `daaa6d82f67658f687d88812929ad6b3fd094fbb`. Lot indépendant de PR55 (arguments décodés).

## 1. Raccord des observations cgroup

Arbre récursif non tronqué et 21 fichiers *outer.log du répertoire evidence/oracle/reuse/m02-dedicated-model-20261213/ inspectés au sujet exact, marqueurs Running as unit / InvocationID et route_exit lus. Les cinq noms correspondant aux cinq groupes cgroup sont uniques dans ce corpus borné. Les six sources suivantes ont été intégralement relues et leur Git SHA-1 recalculé en JavaScript sur les octets UTF-8 (vecteurs SHA1 vide et abc vérifiés). La recherche sur les 21 journaux a d'abord atteint la limite de nombre d'appels du connecteur, puis a été réalisée en trois groupes de sept; pas de résultat complet revendiqué pour l'appel interrompu.

| Source | Blob exact | Octets |
|---|---|---:|
| evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl | ce22ad50dd12de6dc63dbd58715d82857f94c5cd | 54807 |
| devpair-mmap-outer.log | 35ea0d4cb87ac58d09bc0d4dbee44fd8e619459a | 8172 |
| devpair-direct-outer.log | c23c420f910d154a0b94febfe25b7a1bcf51d91d | 6504 |
| devpair-nonstream-outer.log | 25b518ec039f8f33f373fe6a35678b44f8334388 | 9420 |
| devpair-compact-outer.log | 87963b694f958df967872625fbd3eb7d4b52f742 | 9551 |
| native-exclusive-arm-cold-outer.log | 876704a4fc8f733312dc3bd224f52d2f6146b3d4 | 13263 |

Méthode réellement exécutée : lire JSONL, grouper par (unit, invocation_id ou properties.InvocationID); extraire le marqueur exact Running as unit et l'ID non nul dans chaque journal; refuser toute jointure par seul nom. Lire les paires START/END ou START/FAIL des phases, vérifier bornes monotones des relevés et, quand disponibles, début du relevé et fin murale dans transient_execution. Pour les nanosecondes murales, relire les entiers directement du texte en BigInt (premier calcul exploratoire JSON Number non retenu). Les dix contrôles négatifs (ID différent et ID absent, pour chacun des cinq noms) n'ont associé aucun relevé. Les temps de fenêtre sont dernier moins premier relevé, pas durée entière; les phases listées sont les phases fermées les plus profondes contenant la fin du relevé.

| Journal | InvocationID externe | Relevés joints / nom seul | Fenêtre (s) | Phase la plus profonde |
|---|---|---:|---:|---|
| mmap | 7dd396c9b3804b31815055d6d6dd1bfc | 2/2 | 45.032866553 | extract 1, transient_execution 1 |
| direct | 55ece8ee2328428a8ca91cc25eafff04 | 2/2 | 79.423533845 | transient_execution 2 |
| nonstream | 1537f3fd1f02499683280f0f9fc14e90 | 10/10 | 119.957432784 | startup 2, hermes_dev 8 |
| compact | ABSENT | 0/2 | UNKNOWN (jointure) | UNKNOWN |
| cold dédié | 2c2406791cf54e088954ff7a3b0ba87a | 3/3 | 4.068406135 | hermes_dev 3 |

Résultat exact : 17/19 relevés, 4/5 invocations jointes. Deux relevés compact restent non attribués malgré nom et temps plausibles; pas de preuve de substitution de l'ID. Les 17 relevés exacts sont inclus dans le parent transient_execution selon les bornes disponibles; un relevé ancien mmap n'a pas de début ni fin murale documentés, donc seul son instant monotone de fin est classé. Les autres fins murales sont dans le parent; écart maximal de l'offset mur-mono vis-à-vis du début parent <= 2800 ns dans ces observations, simple cohérence des horloges archivées. Ce n'est pas un contrôle de provenance live.

Contre-exemples utiles : mmap se termine après model_child, sa fenêtre ne mesure donc pas exclusivement cette phase. Nonstream fenêtre 119.957 s dans model_child 407.350 s, avec échantillonnage discontinu. Cold fenêtre de 4.068 s dans model_child 115.475 s / hermes_dev 103.560 s, 7.699695 CPU-s, 0 throttling observé; 3.52% de la durée model_child en fenêtre, pas un taux de couverture des échantillons ni mesure CPU entière. Direct : les deux fins sont dans le parent mais les terminaux de model_child et hermes_dev manquent. Aucune extrapolation de CPU-s, mémoire, énergie, tokens ou qualité à la mission entière, aucune comparaison A/B.

## 2. Contraste direct : route_exit 0 et enfant interrompu

Le journal direct entier (6504 octets, blob ci-dessus) contient model_child START, hermes_dev START, erreurs APIConnectionError et retries, processus terminé TERM, transient_execution END, cleanup rapporté puis M02_MODEL_ROUTE_EXIT 0. Aucun terminal END/FAIL de ces deux enfants, aucune ligne DEV_WIRE_RESPONSE. Le code de sortie de l'enveloppe ne prouve donc pas le résultat de la mission. Ne pas inventer un terminal ou étendre l'exception de l'archive parent-abort FAIL à cette forme END.

Test effectivement exécuté localement : Python 3.13.5 PID425, source complète `tools/m01_mission_timing.py` blob `81d557b574e40400064b74b05b1d91d49113bde4`, archive directe ci-dessus. Deux pins Git recalculés avant exécution. Deux subprocess CLI indépendants avec et sans option partielle, tous deux exit2, stdout vide et stderr exact BLOCK_ARCHIVE: unbalanced phase. [Journal exact](terminal.log) blob `064e854120d2f9ffb007b3e0cc05c524b7a48520`, SHA256 `c9a878033d21237c7b28dd4dfe01c031b33a71a8c930f8fde147bb3304faa205`. Reproduction depuis checkout épinglé (nom de fichier inchangé) :

```sh
python3 -I -B tools/m01_mission_timing.py evidence/oracle/reuse/m02-dedicated-model-20261213/devpair-direct-outer.log --expected-blob c23c420f910d154a0b94febfe25b7a1bcf51d91d
python3 -I -B tools/m01_mission_timing.py evidence/oracle/reuse/m02-dedicated-model-20261213/devpair-direct-outer.log --expected-blob c23c420f910d154a0b94febfe25b7a1bcf51d91d --allow-partial-failed
```

Pas de défaut du parseur sur ce contraste, pas de réparation produit. Aucun rejeu des quatre archives PR51 ni des tests PR55. Les résultats cgroup demeurent valides dans leur scope de mesures partielles indépendantes, même lorsque la jointure mission est UNKNOWN. Prochaine consommation M01/M02 : associer strictement identité et bornes avant attribution d'une mesure à une phase; conserver UNKNOWN sinon, sans nouveau gate général. T-CU03 NON_EXECUTED; C2/R4/hôte partagé non admis par ce lot. Aucun modèle, hôte, droit, coût, activation ou ETAT modifié.
