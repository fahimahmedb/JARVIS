# R08 — reçu : dénominateurs métriques de calibration après abstention

Date : 2026-12-16  
Verdict : `PASS_SCOPE_METRIC_SPECIFIC_DENOMINATORS_REQUIRED` / `NO_CHANGE_REQUIRED` pour le source Astra / `PARK_ORIGIN_INTEGRATION_AND_PRODUCT_ADOPTION`.

## Identité et pré-enregistrement

- Branche support R08 : `support/r08-calibration-metric-denominator-pooling-20261216`, créée depuis `main` `a4b6477765ea68a582e26a22e2b3890a1314e4f9` ; `ETAT.md` de base blob `4ee89cbb86fa01b08664764aacec07760607f005`.
- Pré-enregistrement vérifié sur GitHub avant exécution : `PRE_REGISTERED.md` blob `2bc57c3fd9b804cc818a2a5c4581b6e7f5276fc2` ; `PRE_REGISTERED.json` blob `6c160eaf335b277fb09bd0c939aed37496c2cbb0`, SHA-256 `cbe5502dfae50680499cbbc2464386439833c038cb759d7dfde474e2ac32137f`, statut `PRE_REGISTERED_NOT_RUN`.
- Réconciliation juste avant exécution : `main` avait avancé à `79a10f71e1a701768da3f5b150dc35280a2b536c`, `ETAT.md` blob `e7700afdb2dfb50efd7a586621a5941fd44ca046`. Le delta courant conserve le PARK de l'intégration origin-calibration ; aucun changement de mandat ou admission n'a été constaté pour ce lot.
- Source Astra phase2, snapshot `44661d5efa3892cd41492a4eeab87c9da9242ea4` : `evaluation.py` blob `12b8d1c297594f691a1350aa58c685b1d6af3fb7`, fragment exact `calibration` SHA-256 `dc2b5718f44da91823c6e42d13de5a030b2279461c15fffbebc08b55fe09b9a2` ; `strategy.py` blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`, helper `require` SHA-256 `e8266987203d9b2be14a7bc4976d55795744d149748b4f8d27ebf9c148b9cabe`.
- Contexte réutilisé sans rejeu : R08 origin-calibration branche `support/r08-origin-calibration-provenance-repair-20261216` @ `5c321e45883c99f7b9fe1117f91ee6e3899975de`, reçu blob `44832716ffe7f437a7e0ab4c6e2733bc769b6783`, résultats blob `7ae0bc1d23fe2a2bbeedab38f5d2bab10fc0b4e2` ; revue M06 @ `0e7b84909cedf1a5f936b42ea8fc82bb465a482e` et recontrôle @ `76222aea6306033ca9364fe9e49566a228f35aac`. Le précédent lot utilisait 50 % de coverage dans chaque origine ; il n'est pas rejoué.

## Exécution réellement effectuée

Commande : `python3 -I -B -S witness.py`  
Interpréteur : CPython `3.13.5`, Linux `6.18.64` x86_64.  
Exit `0` ; aucune erreur rapportée ; **22 tests réussis, 0 échec**.

Runner exécuté : `witness.py` Git blob `8a3b248b737a80d5defb0c366166156227b7ecfa`, SHA-256 `e6a36dc7419ed7528f38e8ef75fad9745aa8e5a73a0a1b3041e4e34e3b5138b5`. Le readback GitHub correspond aux octets locaux exécutés. Cela lie le contenu, mais pas une custody indépendante : `RUNNER_CUSTODY=LOCAL_HASH_MATCH_ONLY`, attestation tierce `UNKNOWN`. Horodatage réel du run `UNKNOWN` (non fourni par l’outil).

Fragments exacts `calibration` et `require` compilés après vérification SHA-256. Le helper `pool_metrics.py` est un candidat evidence-only ; il agrège les statistiques suffisantes en gardant un dénominateur propre à chaque métrique. Aucun import du package complet, aucune modification du source Astra.

## Résultat discriminant

Fixture synthétique, seuil `0.7` :

| Origine | Assignés | Répondus | Erreurs parmi les répondus | Coverage | Risk conditionnel | Brier sur tous les assignés |
|---|---:|---:|---:|---:|---:|---:|
| A | 900 | 810 | 81 | 90 % | 10 % | 9,4 % |
| B | 100 | 20 | 10 | 20 % | 50 % | 10,0 % |
| Pool | 1 000 | 830 | 91 | 83 % | 10,963855 % | 9,46 % |

- Brier poolé par population : `0.9 × 9.4 % + 0.1 × 10 % = 9.46 %`, concordant avec l'appel `calibration` sur les 1 000 lignes.
- Coverage poolée par population : `83/100 = 83 %`, concordant avec l'appel source.
- Risk poolé sur les seules réponses : `91/830 = 10.963855 %`. Le poids correct est `810/830` pour A et `20/830` pour B.
- Le risk naïvement pondéré par les poids population `90/10` vaut `14 %`, soit une surestimation exacte de `63/2075` (environ 3,036 points).
- Pondérer Brier par les nombres de réponses donne `3907/41500`, au lieu de `473/5000` ; sous-estimation exacte `189/415000` (environ 0,0004554).
- Contrôle négatif : avec 50 % de coverage dans A et B, les poids des réponses et de la population coïncident ; le risk population-pondéré retrouve `14 %`. Cela explique pourquoi le précédent test à coverage égale ne révélait pas ce défaut d'agrégation.
- Le helper `pool_metrics` reproduit exactement Brier, coverage et risk de l'appel source sur les lignes concaténées ; il retourne `None/UNKNOWN` lorsque toutes les strates ont zéro réponse.

## Challenge et limites

- La fonction Astra est correcte sur les lignes qu'elle reçoit : elle calcule Brier sur toutes les lignes, coverage sur toutes les lignes et risk sur les prédictions au-dessus du seuil. Le finding porte sur l'agrégation de résumés par origine avec des dénominateurs différents, pas sur un défaut du code source `calibration`.
- Le test est synthétique et utilise un fragment source exact, pas un import du package complet ni un test de la version courante sur `main`. Aucun comportement d'un caller de production n'est démontré.
- Le helper est un candidat d'analyse, pas un schéma produit, une identité d'origine, une preuve d'indépendance ou une intégration. Rejoindre les lignes et appeler `calibration` une fois reste l'alternative la plus simple lorsque les lignes peuvent être conservées.
- Le main courant `e910ca41122afa64c6fd3915530e737399907c2c` contient maintenant la revue M06 du lot R08 précédent : branche `m06/r08-origin-stratified-estimand-consumer-review-20261216` @ `b998f848533e080cbadbafd89fab2ca4d5b21685`, reçu blob `4fb06efd7e3806a64a4b5c8d7fdbf9eadb0412d3`. M06 confirme le finding de sélection intra-origine, mais garde timestamp/custody UNKNOWN faute de hash runner dans le terminal. Le présent lot ajoute un hash runner vérifié au terminal, sans résoudre l'absence d'attestation indépendante ni l'horodatage.
- La revue M06 de ce nouveau lot reste à faire ; R08 ne s'auto-qualifie pas et ne décide aucune adoption.
- Activité de l'ancien chat R08 : `UNKNOWN`. Aucun arrêt exclusif n'est revendiqué.

## Décision et point de consommation

`NO_CHANGE_REQUIRED` sur la fonction Astra `calibration`. Pour tout agrégateur consommateur, conserver trois dénominateurs explicites : Brier / tous les assignés ; coverage / tous les assignés ; risk / seules les réponses. Pooler les lignes puis appeler `calibration`, ou agréger les statistiques suffisantes avec ces dénominateurs métrique par métrique. Ne jamais utiliser un seul vecteur de poids pour les trois métriques lorsque la coverage varie.

Aucun seuil, politique, schéma, code Astra, `main`, `ETAT.md`, PR, permission, dépense, modèle, runtime, Oracle, Quant, service, projet réel, activation ou STOP modifié. C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`. Prochain consommateur : M02/M06 pour revue distincte et décision d'adoption du contrat de rapport ; intégration/adoption restent PARK.
