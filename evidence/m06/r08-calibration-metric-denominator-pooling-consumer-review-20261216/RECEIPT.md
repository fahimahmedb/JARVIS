# M06 — revue consommatrice R08 : dénominateurs de métriques et pooling (16 décembre 2026)

**Disposition :** `PASS_SCOPE_M06_METRIC_SPECIFIC_DENOMINATORS_RECHECK` / `FINDING_POOL_HELPER_BRIER_SUM_UPPER_BOUND_MISSING` / `UNKNOWN_TRUSTED_RUN_TIMESTAMP_AND_RUNNER_CUSTODY` / `PARK_POOL_HELPER_ADOPTION_AND_SOURCE_INTEGRATION`.

## Identité et périmètre

- R08 evidence-only : branche `support/r08-calibration-metric-denominator-pooling-20261216`, HEAD `c381dc47f64b7ee5643d22e82b384ee99e1f79e4`, merge-base `a4b6477765ea68a582e26a22e2b3890a1314e4f9`. Comparaison au main observé `92d945d4f6153dcd3bdb30db10a28ef6f94c3106` : 15 commits ahead / 16 behind, 10 chemins divergents, tous sous `evidence/r08/calibration-metric-denominator-pooling-20261216/`. Aucun rebase, merge ou PR.
- Main M06 au début de la revue : `92d945d4f6153dcd3bdb30db10a28ef6f94c3106`.
- Blobs Git relus : `PRE_REGISTERED.json` `6c160eaf335b277fb09bd0c939aed37496c2cbb0`, `PRE_REGISTERED.md` `2bc57c3fd9b804cc818a2a5c4581b6e7f5276fc2`, `RECEIPT.md` `db7776ee3f33bfe25dcda0f415422d16f974c83f`, `RESULTS.json` `a57aa1f86c1db9586748aea8de6fe6c2bf8c55a6`, `SHA256SUMS` `9416b40c521336e284bdb8972b9e611deb3b4f95`, `calibration_source.py` `b635c79e5679249dc8d739fa4be8e6d8e4cf5bde`, `pool_metrics.py` `ee5d248d9f0acf0d4138ea05c641bd4b555c009c`, `require_source.py` `52c6ff306724accc99707fa8c1d1960d2af782a5`, `terminal.log` `96557d2871421aa9bc633096dfdc6f7c5acfa26d`, `witness.py` `8a3b248b737a80d5defb0c366166156227b7ecfa`.
- Sources épinglées au snapshot `44661d5efa3892cd41492a4eeab87c9da9242ea4` : `evaluation.py` blob `12b8d1c297594f691a1350aa58c685b1d6af3fb7`, `strategy.py` blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`. Les fragments de fonction sont publiés séparément et vérifiés par le témoin.
- Le manifeste SHA-256 a été lu et les dix identités Git blob ont été re-fetchées. M06 n'a pas recalculé tous les SHA-256 du manifeste dans ce lot.

## Chronologie et terminal

L'ascendance Git place les commits de pré-enregistrement avant les commits du témoin, des résultats et du terminal. Le journal rapporte le hash du runner et un readback GitHub identique aux octets locaux déclarés exécutés. Il indique cependant `RUNNER_CUSTODY=local hash match only; no independent trusted attestation` et `TIMESTAMP=UNKNOWN`. Les dates Git restent des métadonnées producteur, non une attestation indépendante de l'heure réelle. Le résultat est consommable dans cette portée, pas confirmatoire indépendant.

Le terminal producteur rapporte 22/22 tests PASS, notamment les tests de pooling, dénominateurs, contrôle de couverture égale, doublons d'origine, bornes `answered` et `errors`, source pins et cas sans réponses. M06 n'a pas rejoué les 22 tests.

## Recalcul exact M06 des dénominateurs

La source épinglée calcule :
- Brier = moyenne de `(p-y)^2` sur toutes les lignes assignées ;
- coverage = réponses / toutes les lignes assignées ;
- risk = erreurs / lignes ayant répondu.

Fixture synthétique :
- Origine A : 900 lignes, 810 réponses, 81 erreurs, somme Brier = 423/5 ;
- Origine B : 100 lignes, 20 réponses, 10 erreurs, somme Brier = 10.

Recalcul indépendant CPython 3.13.5 avec `Fraction` :
- Brier poolé = `473/5000 = 9,46 %` ;
- coverage poolée = `83/100 = 83 %` ;
- risk conditionnel poolé = `91/830 ≈ 10,963855 %` ;
- pondération naïve des risques par la population 90/10 = `7/50 = 14 %`, soit un écart de `63/2075 ≈ 3,0361` points par rapport au risque conditionnel poolé ;
- Brier pondéré par les seuls répondants = `3907/41500`, soit `189/415000` sous le Brier poolé — démonstration que le même poids ne peut pas agréger les trois métriques ;
- contrôle négatif à couverture égale 50/50 : risk poolé = pondération population = 14 %.

Le finding central est valide dans cette portée : Brier et coverage ont le dénominateur de toutes les lignes ; risk conditionnel a le dénominateur des seules réponses. Les trois statistiques ne peuvent pas être fusionnées avec un seul poids de pooling.

## Challenge M06 du helper candidat

Le helper `pool_metrics.py` contrôle que `brier_sum` est une `Fraction` non négative, mais ne vérifie pas `brier_sum <= n`. Or, avec une probabilité `p` dans [0,1] et un résultat binaire `y`, chaque terme `(p-y)^2` est dans [0,1] ; la somme Brier d'une strate de `n` lignes doit donc être au plus `n`.

M06 a exécuté un contre-exemple synthétique ciblé sur la fonction candidate (pas le runner R08) :
`pool_metrics((("A", 1, Fraction(2, 1), 1, 0),))`
Le helper accepte l'entrée et retourne un Brier de 2 pour une ligne, valeur impossible pour la source épinglée. Le résultat est une preuve d'exécution locale de ce cas négatif, pas une modification du helper.

**Correction minimale candidate :** rejeter `brier_sum > n` et ajouter un test négatif correspondant. Ne pas modifier le helper dans cette revue. Cette lacune bloque son adoption, mais n'invalide pas le calcul des dénominateurs ni le résultat principal de la fixture.

## Décision et limites

- `PASS_SCOPE_M06_METRIC_SPECIFIC_DENOMINATORS_RECHECK` : le pooling doit conserver les statistiques suffisantes et dénominateurs propres à chaque métrique ; couverture nulle => risk conditionnel `UNKNOWN`.
- `FINDING_POOL_HELPER_BRIER_SUM_UPPER_BOUND_MISSING` : helper candidat incomplet ; guard et test nécessaires avant adoption.
- Le résultat ne choisit aucun seuil, poids, politique d'allocation, estimand global, contrat de statut ou intégration. Le helper ne prouve ni identité de famille, ni indépendance, ni provenance réelle ; les axes `origin_id`, `family_ref` et `estimand` restent distincts.
- Revue M06 de rôle, mais pas review GitHub par identité distincte ; les artefacts R08 et M06 proviennent du même principal connecté. Aucune indépendance reviewer formelle n'est revendiquée.
- Aucun modèle, corpus réel/masqué, holdout réel, Oracle, Quant, runtime, scheduler, service, projet réel, credential, permission, coût, code source Astra, main, seuil ou activation touché. Aucun test R08 rejoué. C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`. Adoption du helper et intégration source `PARK`.
