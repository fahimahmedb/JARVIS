# M06 — recheck consommateur de la correction R08 : identité familiale et estimand

Date : 2026-12-16
Nature : revue documentaire evidence-only ; aucun rejeu des expériences R08.

## Base et non-chevauchement

- Base exacte : main @ 684126d24e3a11e02d1a8c5cb25d71789b87e7c2.
- ETAT main blob au relevé : d9c6d4f2be45b218d50dcf6ef2e840e56322243d.
- Le commit main 684126d24e3a11e02d1a8c5cb25d71789b87e7c2 ne modifie que ETAT.md ; ce reçu est isolé sur une branche M06 dédiée.
- Reprise du seul delta R08 publié après la revue M06 précédente. Aucun des quatre témoins R08 n'est rejoué ; aucun ancien test M06 n'est recompté.

## Sources exactes relues

- Revue M06 précédente : commit ec11785add706e860b52c0558cc22782072f14c0, reçu blob 70d7ae38ab24f307cb63701a07681fe9b1005fbe.
- Correction R08 : commit 37e56963fc8f81476484b31af4bc5d58085cc25c, reçu blob 4d5ab78a13688e88ed4d0afa607d1551ecadbd41.
- Pré-enregistrement R08 : blob 3c1eeeddaff6f745bfe8d92f895bdcf3e0ce4d47.
- Runner R08 : blob a404cfec44a17f29ac5d61eeca6e2fcecdd86a5f.
- SHA256SUMS R08 : blob 827fa318ef167ddcd7e8a924788f88f2619b1a93.

## Recheck N5

Le pré-enregistrement définit N5 comme N3 sur le couple (registry_namespace, label). Le runner exact conserve toutefois, dans key(), le choix norm(value, "N4" if method == "N5" else method), puis ajoute le namespace. La correction R08 ne modifie ni le pré-enregistrement ni le runner.

Décision :
- le score publié N5 (2 FN, 1 FP) décrit N4+namespace, pas la méthode pré-enregistrée N3+namespace ;
- le 6/6 reste limité à la matrice effectivement codée ;
- le spot-check M06 N3+namespace (3 FN, 1 FP) est rapporté, non reproduit par R08 dans cette correction et non vérifié par une identité GitHub indépendante ;
- la correction de reporting est acceptée ; aucune mesure corrigée indépendante, aucun gain et aucune qualification N4/N5 ne sont revendiqués.

Le finding de dérive N5 demeure donc pertinent, avec une attribution désormais explicitement corrigée. Ne pas réécrire le pré-enregistrement ni les reçus historiques.

## Recheck bibliographique et portée méthodologique

La page officielle Cochrane, relue, cite Higgins, Eldridge et Li, chapitre 23, dernière mise à jour octobre 2019, dans le Cochrane Handbook version 6.5 (2024). Elle confirme que l'unité d'allocation d'un essai randomisé en grappes est le cluster et que des observations intra-cluster peuvent être corrélées ; ignorer cette structure peut artificiellement resserrer les intervalles de confiance et réduire les valeurs P. Référence : https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-23

Les deux références BMJ sont bibliographiquement confirmées :
- McKenzie et al., CONSORT extension for cluster randomised crossover trials, BMJ 2025;388:e080472, publié le 6 janvier 2025, DOI 10.1136/bmj-2024-080472.
- Kahan et al., CRT-Estimands Framework, BMJ 2026;393:e089050, publié le 21 mai 2026, DOI 10.1136/bmj-2025-089050.

Ces sources portent sur des essais randomisés en grappes ou croisés en grappes. Elles sont des analogies méthodologiques, pas un contrat universel pour JARVIS et ne démontrent aucune dépendance réelle dans les données JARVIS.

## Décision consommateur

`PASS_SCOPE_M06_R08_CORRECTION_CONSUMED` /
`CLOSED_FINDING_COCHRANE_BIBLIOGRAPHIC_METADATA` /
`FINDING_N5_ATTRIBUTION_CORRECTED_NOT_REPRODUCED` /
`UNKNOWN_JARVIS_ORIGIN_FAMILY_INDEPENDENCE_AND_CUSTODY` /
`BLOCK_CONSUMER_STATUS_FIRST_INTEGRATION` /
`PARK_CONTRACT_ADOPTION_SOURCE_INTEGRATION_AND_PROMOTION`.

Préserver la séparation :
1. `origin_id` : unité d'échantillonnage/dépendance seulement si lignée, custody et indépendance sont attestées ;
2. `family_ref` : groupe de transfert/généralisation, distinct de l'indépendance statistique ;
3. `estimand` : population cible, endpoint, résumé et pondération.

Le consommateur doit traiter `status=VETO` avant tout nombre. M02 reste propriétaire du contrat statistique et du comportement status-first ; M03/M04 restent propriétaires des sources d'identité/provenance ; M06 reste consommateur/relecteur de rôle. Aucun reviewer distinct par identité GitHub ni APPROVE formel n'est démontré.

## Limites, protections et prochaine action

Aucun test, témoin, terminal ou expérience R08 rejoué ; aucun payload/corpus/holdout/solution masqué consulté. Aucun modèle, runtime, réseau d'inférence, Oracle, Quant, projet réel, credential, service, permission, quota, coût, code produit, pré-enregistrement, seuil, STOP, main, ETAT, PR, merge ou activation modifié.

C2 reste STOP / NON_EXECUTED ; N4/N5 restent BLOCK. Aucune admission, adoption, intégration ou promotion n'est revendiquée.

Prochaine action propriétaire : attendre le contrat gelé M02/M03 couvrant les trois axes et le contrôle consommateur status-first ; M06 consommera ce seul artefact. Ne pas relancer les quatre expériences R08.


## Réconciliation de branche après publication

- Commit du reçu initial : `5f5cfe41075bf38e00a992821fd0e34278a373ac`.
- Main observé ensuite : `256b258472b20fc2e684bb7e8ff4772990e4b344` ; son delta depuis la base `684126d24e3a11e02d1a8c5cb25d71789b87e7c2` est limité à `ETAT.md` (+19 lignes).
- Compare main → branche : 1 commit ahead / 1 behind, merge-base `684126d24e3a11e02d1a8c5cb25d71789b87e7c2`; l'unique chemin ajouté par cette branche est ce reçu M06.
- Aucun rebase, merge, PR ou changement de main/ETAT effectué. Les changements ETAT concurrents ne chevauchent pas le reçu evidence-only.
