# M02 · C1 : quel diagnostic distingue la correction du défaut historique ?

17 décembre 2026 · [Mandat M02 examiné](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/roles/m02-cerveau-operationnel.md) · Revue distincte, sans approbation de mise en service.

**Décision : retenir le candidat corrigé pour un diagnostic hors modèle sous conditions.** Le fichier de [main](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/evidence/oracle/reuse/m02-dedicated-model-20261213/explicit-context-denial-dev.py#L11) accepterait encore les quatre tentatives GET suivies du POST observées dans le [témoin historique](https://github.com/fahimahmedb/JARVIS/blob/5580b335292eaa5aa4c54371ebfcd42d434b69ad/evidence/oracle/reuse/m02-dedicated-model-20261213/metadata-denial-outer.log#L39-L47). Le [candidat](https://github.com/fahimahmedb/JARVIS/blob/5085635075ecb0c2f53b0cb1ac62af0753a0c067/evidence/oracle/reuse/m02-dedicated-model-20261213/explicit-context-denial-dev.py#L11) les rejette. Ce changement n’est pas intégré à main et ne démontre ni la disparition de ces GET sur Oracle, ni une inférence.

## Vérification indépendante des prédicats

Les quatre identités Git ont été recalculées sur les octets lus.

| Objet | Blob vérifié |
|---|---|
| Diagnostic de main | `71d3825b73fb918b298e1b407f1843d7d27dcca5` |
| Candidat corrigé, 24 996 octets | `5ac5c052b4982c2f493de18fe190c0ef501ee2f1` |
| [Suite liée à la source](https://github.com/fahimahmedb/JARVIS/blob/5085635075ecb0c2f53b0cb1ac62af0753a0c067/evidence/oracle/m02/hermes-context-denial-exact-http-oracle-20261216/test_exact_http_oracle.py) | `e2d73140447b2972c99d70389c6b431f50a4f7f3` |
| Témoin historique | `163847bba4178342658638c1403b6f7bc02713bc` |

- Par rapport à main, seules les lignes 11 et [193](https://github.com/fahimahmedb/JARVIS/blob/5085635075ecb0c2f53b0cb1ac62af0753a0c067/evidence/oracle/reuse/m02-dedicated-model-20261213/explicit-context-denial-dev.py#L193-L196) changent : prédicat de séquence et marqueurs intérieur/extérieur. SHA-256 du candidat : `b2f862f07a3eea33e958b6e3c08ef245a0ba75799f5be1342640f464d273e590`.
- **12/12 tests réussis** sous CPython 3.12.16, Linux x86_64, sortie 0. Suite publiée inchangée, lecture du fichier attendu servie en mémoire par le blob exact, sans checkout complet. Seules les expressions extraites du candidat par analyse syntaxique ont été évaluées. Cela complète le [test de fragment précédent](https://github.com/fahimahmedb/JARVIS/blob/5085635075ecb0c2f53b0cb1ac62af0753a0c067/evidence/oracle/m02/hermes-context-denial-exact-http-oracle-20261216/RECEIPT.md#L30-L38).
- **Contre-épreuve** : les cinq tuples du témoin historique, avec appels et retours synthétiques vides, sont acceptés par l’ancien prédicat et rejetés par le nouveau. Le dernier tuple seul est accepté par le nouveau.
- **Domaine fini** : toutes les suites de longueur 0 à 5 sur ces cinq tuples (méthode, schéma, hôte, port, chemin), avec et sans appel enregistré, avec et sans retour enregistré. Sur 15 624 combinaisons, l’ancien prédicat en accepte 3 905, le nouveau **une seule**, conforme à l’attendu. Ce ne sont ni des requêtes ni un taux de fiabilité en conditions réelles.

## Limite et remise à M01/M02

Les témoins [gestionnaire et chaîne Python](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/evidence/oracle/reuse/COORD_M02_PM_OFFLINE_QUALIFICATION_20261213.md#L70-L112), [application](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/evidence/oracle/reuse/COORD_M02_APP_OFFLINE_QUALIFICATION_20261213.md#L16), [CLI hors ligne](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/evidence/oracle/reuse/COORD_M02_HERMES_NATIVE_WITNESS_20261213.md#L237-L254) et [boucle native DEV](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/evidence/oracle/reuse/m02-dedicated-model-20261213/native-exclusive-arm-cold-outer.log#L73-L81) restent acquis dans leur périmètre historique. Ils ne remplacent pas le [reçu final, toujours non établi, du bootstrap isolé du 12 décembre](https://github.com/fahimahmedb/JARVIS/blob/b0ec767e0eb51c098b28aabf0042afac2e840829/evidence/m01/hermes-bootstrap-witness-reconciliation-20261216/RECEIPT.md). Le [retour Oracle du 16](https://github.com/fahimahmedb/JARVIS/blob/c40178fcf47db9aa1344ee78046975927d12654a/evidence/m01/oracle-online-readonly-reconciliation-20261216-160120Z/RECEIPT.md) ne vaut ni disponibilité actuelle ni admission.

M01 : rapprocher les témoins et la disponibilité actuels par la seule voie admise, sans rejeu d’un refus. M02 : sous réserve d’une admission OWNER ciblée, de l’identité du candidat, du créneau et des protections effectives, un seul diagnostic hors modèle. Exiger zéro GET, l’unique POST local attendu refusé avant transport, aucun appel ni retour d’outil enregistré, marqueur exact, codes de sortie à zéro et [nettoyage confirmé](https://github.com/fahimahmedb/JARVIS/blob/5085635075ecb0c2f53b0cb1ac62af0753a0c067/evidence/oracle/reuse/m02-dedicated-model-20261213/explicit-context-denial-dev.py#L222-L238). Un [statut de service positif](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/evidence/oracle/reuse/m02-dedicated-model-20261213/exclusive-qa-offline-outer.log#L65-L85) seul ne suffit pas. En cas d’effet incertain, réconcilier avant toute reprise.

Aucun diagnostic hôte, modèle ou appel de test réseau exécuté ici. Corps de requête et qualification QA non testés, à traiter séparément. C1 non résolu sur l’hôte ; C2 **STOP / NON_EXECUTED**, PR 92 en attente. Aucun changement de source, de droit ou d’activation.
