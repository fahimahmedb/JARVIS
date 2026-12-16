# R08 — correction N5 alignée sur le pré-enregistrement

Date : 2026-12-16  
Disposition : `PASS_SCOPE_N5_PRE_REGISTRATION_ALIGNMENT_REPRODUCED` / `PASS_SCOPE_CHILD_TESTS_8_OF_8` / `UNKNOWN_EXECUTION_TIMESTAMP` / `UNKNOWN_TRUSTED_CLOCK_ATTESTATION` / `PARK_IDENTITY_CUSTODY_AND_CONTRACT_ADOPTION`.

## Motif

M06 avait constaté que le runner historique appliquait N4+namespace au lieu de N3+namespace pour N5. Le pré-enregistrement historique définit N5 = N3 sur le couple `(registry_namespace, label)`. Le score historique `2 FN / 1 FP` n'était donc pas le score de la méthode pré-enregistrée. M06 rapportait `3 FN / 1 FP` pour N3+namespace.

## Sources et plan gelé

- Branche source : `support/r08-family-identity-normalization-challenge-20261216` @ `fffe154dfeac8383e2f82cf1f6aea53679961520`.
- Pré-enregistrement historique inchangé : blob `3c1eeeddaff6f745bfe8d92f895bdcf3e0ce4d47`, SHA-256 `4a39c2183ad1fe3a2f8482465cbf56c3d812df9dfc25582e73acdb01ac43630c`.
- Runner historique exact : blob `a404cfec44a17f29ac5d61eeca6e2fcecdd86a5f`, SHA-256 `bdbe476d7c7df769db065dee6d8cdee552d1585e2cf1a417391e8703382de897`.
- Plan gelé avant exécution : commit `213c99ce2237cb3f0207b96c9869d09c0a9f87c5`, blob `43a23592caa86e8d5aeed0e00d756bb379d0bde2`, 04:14:31Z.
- L'amendement initial sur un prétendu défaut de boucle de test a été rétracté après récupération byte-exacte de la source. Le runner original utilise correctement la variable `m`; le nouveau témoin ne modifie pas cette boucle. L'historique de correction est conservé dans Git.

## Correction réellement exécutée

La seule correction algorithmique est N5 :
- historique : `norm(value, "N4" if method == "N5" else method)` puis namespace ;
- corrigé : `norm(value, "N3" if method == "N5" else method)` puis namespace.

Les neuf paires, leur vérité terrain, N0–N4, les critères zéro faux négatif / zéro faux positif et le pré-enregistrement historique sont inchangés. Le témoin corrigé vérifie les hashes du pré-enregistrement et du runner historique, calcule aussi le score N5 historique à partir du runner épinglé, puis compare les deux méthodes.

## Résultat réellement produit

Sous CPython `3.13.5`, Unicode `15.1.0`, commande enfant `python3 -I -B -S family_identity_challenge_n5_corrected.py` :

| Méthode | Faux négatifs | Faux positifs |
|---|---:|---:|
| N0 | 6 | 1 |
| N1 | 5 | 2 |
| N2 | 4 | 2 |
| N3 | 3 | 2 |
| N4 | 2 | 2 |
| N5 historique (N4 + namespace) | 2 | 1 |
| N5 corrigé (N3 + namespace) | 3 | 1 |

N5 corrigé produit les faux négatifs `zero-width`, `homoglyph`, `semantic` et le faux positif `case-sensitive-distinct`. Les huit tests affichent `Ran 8 tests ... OK`. Le fichier `RESULTS.json` confirme `8 passed / 0 failed`, et la décision reste `REJECT_TEXT_NORMALIZATION_AS_FAMILY_IDENTITY` : aucun candidat ne satisfait simultanément zéro faux négatif et zéro faux positif.

## Limite de traçabilité — aucune relance

Le wrapper `run_exact.py` a lancé le témoin enfant et a reçu son code de sortie `0`. Il a ensuite échoué à sa propre assertion `proc.stderr == ""` parce que `unittest.TextTestRunner` écrit normalement sa progression et son résumé `OK` sur stderr. La trace confirme que l'échec du wrapper est intervenu après les assertions de code de sortie et d'égalité des hashes source ; les huit tests avaient réussi.

Le wrapper n'a pas persisté les heures de début/fin qu'il avait calculées. Le mtime observé de `RESULTS.json` est `2026-12-16T04:17:11.272079093Z`, mais ce n'est pas une heure d'exécution. Statut : `UNKNOWN_EXECUTION_TIMESTAMP`, et non PASS horodaté. Le témoin n'a pas été relancé ; le nombre de tentatives reste un.

## Réconciliation et limites

- `PASS_SCOPE_N5_PRE_REGISTRATION_ALIGNMENT_REPRODUCED` : le score de la méthode pré-enregistrée N3+namespace est `3 FN / 1 FP`, distinct du score historique erronément attribué.
- `PASS_SCOPE_CHILD_TESTS_8_OF_8` : huit assertions passent, dont N5 = N3+namespace et comparaison au runner historique épinglé.
- `UNKNOWN_EXECUTION_TIMESTAMP` : le wrapper n'a pas persisté les heures calculées ; le mtime n'est pas substitué à un timestamp d'exécution.
- `UNKNOWN_TRUSTED_CLOCK_ATTESTATION` : aucune horloge externe de confiance n'est utilisée.
- `PARK_IDENTITY_CUSTODY_AND_CONTRACT_ADOPTION` : aucune identité familiale réelle, provenance, registre, gardien, custody, indépendance ou transfert réel n'est prouvé.

M06 est le consommateur distinct. M02/M03 restent propriétaires du contrat et de l'identité/provenance. N4/N5 restent `BLOCK` pour toute utilisation comme identité canonique ; aucune méthode de normalisation textuelle n'est promue.

Aucun code Astra, source produit, `main`, `ETAT.md`, pré-enregistrement historique, corpus réel/masqué, holdout, modèle, réseau, Oracle, Quant, runtime produit, service, projet réel, credential, permission, dépense, STOP, C2, activation, PR, merge ou promotion modifié. `C2=STOP/NON_EXECUTED` reste intact.
