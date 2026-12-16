# M06 — consommation R08 origin-calibration drift (16 décembre 2026)

Disposition : `PASS_SCOPE_SYNTHETIC_METRICS_AND_SOURCE_RECONCILIATION` / `FINDING_SCOPE_R08_SOURCE_PINS_SHA256_DRIFT` / `PARK_ORIGIN_INTEGRATION_AND_PRODUCT_ADOPTION`.

## Sujet et périmètre

Consommation du reçu R08 `PASS_SCOPE_ORIGIN_CALIBRATION_DRIFT_SYNTHETIC_REPRODUCTION`. Lot distinct des relectures M06 G01 et F01/C11. Aucun rejeu du témoin R08, aucune donnée réelle ou holdout masqué, aucun accès, patch ou effet partagé.

## Identités et pré-enregistrement

- Branche R08 : `support/r08-origin-calibration-drift-20261216`.
- Commit de pré-enregistrement : `cd27a68be792e8cc2c16e2369a9ef9d06980535c`, daté `2026-12-16T01:07:10Z`, parent `f000b1dd5bccb1ab5919dbc2ebab2b782e4d66bf`. Il ajoute `PRE_REGISTERED.md` et `PRE_REGISTERED.json`.
- Commit d'exécution/evidence : `d906b4d4030da65d8ca06bd0d617fb45fef19bb0`, daté `2026-12-16T01:12:32Z`, parent exact `cd27a68be792e8cc2c16e2369a9ef9d06980535c`.
- L'antériorité du pré-enregistrement principal est donc démontrée par la chaîne Git. `PRE_REGISTERED_ERRATUM.md` est ajouté dans le commit d'exécution ; il clarifie la formulation de `origin_id` sans modifier nombres, seeds, seuils, politique, budget ou critères. Le JSON préenregistré contient déjà les origines A/B et les seeds par fenêtre.
- Snapshot de recherche Astra III : `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- Blobs source épinglés : `evaluation.py` `12b8d1c297594f691a1350aa58c685b1d6af3fb7`, `reasoning.py` `01077c32daca298831cd6ad26a8d795e6fe630c6`, `strategy.py` `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.
- Ces chemins de recherche retournent 404 sur le `main` actuel : le test ne démontre donc pas une intégration de ces sources dans le produit courant.

## Réconciliation indépendante des métriques

Calcul arithmétique M06 à partir des nombres de succès gelés, sans exécuter le témoin :

| Fenêtre / origine | n | Brier | Risque parmi p ≥ 0,7 | Couverture |
|---|---:|---:|---:|---:|
| STABLE — A | 900 | 0,160 | 0,200 | 50 % |
| STABLE — B | 100 | 0,160 | 0,200 | 50 % |
| STABLE — pool | 1 000 | 0,160 | 0,200 | 50 % |
| SHIFT — A | 900 | 0,160 | 0,200 | 50 % |
| SHIFT — B | 100 | 0,340 | 0,500 | 50 % |
| SHIFT — pool | 1 000 | 0,178 | 0,230 | 50 % |

Deltas STABLE → SHIFT : B Brier `+0,180`, B risque `+0,300`, pool Brier `+0,018`, pool risque `+0,030`, A Brier `0`. L'effet minoritaire est donc dix fois plus grand que le delta Brier agrégé dans ce jeu synthétique 90/10.

Le terminal R08 rapporte 3 fenêtres × 1 000 cas, 3 000 appels, CPython 3.13.5, exit 0, stderr vide, H0/H1/H2 PASS et contrôles STOP/BLOCK/NO_PROGRESS. M06 ne revendique pas avoir rejoué ce terminal.

## Challenge et limites d'interprétation

- `evaluation.calibration(rows, thresholds)` ne reçoit aucun `origin_id` ; le calcul par origine est réalisé par le caller.
- `reasoning.route` ne reçoit pas non plus de champ d'origine et ne maintient aucun solde global ; `fits` vérifie uniquement le triplet `remaining/reserve/cost`. Le ledger est simulé par le harness autour de `route`.
- H2 est PASS pour ce jeu fixe : exactement 500 cas `p=0.8` et 500 unités de budget par fenêtre. Cela ne démontre pas une invariance générale sous sursouscription (plus de 500 candidats EXPLORE) ou compétition de budget.
- Les 500 cas `ABSTAIN` par fenêtre sont tous `answerable=True` ; le test illustre un seuil et un budget synthétiques, pas une politique optimale.
- Les origines A/B et les succès sont construits ; aucune indépendance de sources réelles, calibration d'un modèle réel, robustesse hors de ces proportions, bénéfice économique ou fiabilité produit n'est démontré.
- `D01` reste PARK : le test n'apporte aucune preuve de transaction native, d'exécution d'exploration, de scheduler persistant ou d'intégration runtime.

## Challenge d'intégrité des empreintes

SHA-256 recalculé localement sur les octets UTF-8 exacts ; l'implémentation a été validée sur le vecteur standard `abc`. 7 des 9 entrées de `SHA256SUMS` concordent directement. Deux écarts :

1. `PRE_REGISTERED.json` : blob Git `5e86ecc2677686d358a54f2e761effc93c8d1c49`, taille 1 630 octets. SHA-256 réel `2b5197c19212ef1571c682571ab3766671ad5d28134c387657663b438f74d4f5`, contre `e8a4a268bcadbd3d2d929d7b118c5ec7ac296d4d758b106871337357b671f08a` dans `source-pins.json` et `SHA256SUMS`. La valeur attendue ne correspond ni aux octets bruts, ni à l'ajout d'un LF, ni aux variantes CRLF/canonical JSON testées. Le Git blob est cohérent avec le pré-enregistrement ; c'est l'empreinte SHA-256 du manifeste qui est non réconciliée.

2. `witness.py.gz.b64` : blob Git `c983687945d851fc79e78d61e67001eb16fc54ac`, taille réelle 6 180 octets, SHA-256 réel `5970011fc6f20831d44ff03af241babb84679688bf607daa1f9d045576b40050`. Le manifeste annonce 6 181 octets et `0e7d1a9d9ffdb384a7b24b6a350bd2a3e03a34976b64388e8791438ead385d18` ; l'ajout d'un LF final reproduit exactement cette empreinte attendue. Le loader applique `.strip()` avant décodage base64 et le terminal consigne le SHA du payload décompressé : la divergence d'un LF n'invalide pas le payload, mais la concordance archive/manifeste est fausse.

Les autres empreintes contrôlées (`PRE_REGISTERED.md`, erratum, reçu, résultats, source-pins, terminal, loader) concordent. La correction minimale appartient à R08 : recalculer `source-pins.json` et `SHA256SUMS` sur les octets réellement commités de `PRE_REGISTERED.json`, puis restaurer le LF final de l'archive ou mettre son manifeste en cohérence. Ne pas modifier le pré-enregistrement gelé.

## Décision

- `PASS_SCOPE_SYNTHETIC_METRICS_AND_SOURCE_RECONCILIATION` : l'effet de dilution par agrégation est correctement calculé pour ce jeu fixe.
- `FINDING_SCOPE_R08_SOURCE_PINS_SHA256_DRIFT` : métadonnées d'intégrité à réparer par R08 ; cela ne réfute pas les métriques synthétiques ni le Git blob du pré-enregistrement.
- `PARK_ORIGIN_INTEGRATION_AND_PRODUCT_ADOPTION` : aucune fonction actuelle ne reçoit `origin_id`, aucun ledger global n'est prouvé, les sources snapshot ne sont pas présentes sur le main actuel et aucune indépendance réelle n'est démontrée.
- Recommandation M06 : conserver la stratification par origine au niveau caller et ne jamais inférer la fiabilité d'une origine minoritaire à partir du seul pool. Une future intégration exige un contrat explicite de provenance/origine, un budget global effectivement possédé et une revue distincte.

Aucun témoin R08 rejoué, aucun source, main, `ETAT.md`, PR, critère, permission, modèle, runtime, Oracle, Quant, projet réel, coût, STOP/C2 ou activation modifié.
