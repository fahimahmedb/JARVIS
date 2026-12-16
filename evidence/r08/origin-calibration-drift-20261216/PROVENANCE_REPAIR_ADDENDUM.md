# R08 — addendum de réparation des métadonnées de provenance

Date : 2026-12-16  
Lot : `origin-calibration-drift-20261216`  
Disposition : `PASS_SCOPE_ORIGIN_CALIBRATION_HASH_METADATA_RECONCILIATION` / `NO_REPLAY_OF_SCIENTIFIC_WITNESS` / `PARK_ORIGIN_INTEGRATION_AND_PRODUCT_ADOPTION`.

## Sujet et preuves primaires

- Branche source evidence-only : `support/r08-origin-calibration-drift-20261216`.
- Commit source : `d906b4d4030da65d8ca06bd0d617fb45fef19bb0` ; reçu initial conservé sans réécriture, blob `44832716ffe7f437a7e0ab4c6e2733bc769b6783`.
- Revue consommateur M06 : commit `0e7b84909cedf1a5f936b42ea8fc82bb465a482e`, reçu blob `79af41dcf906b8a8798da78d9f82cd8ce4b29146` ; finding `FINDING_SCOPE_R08_SOURCE_PINS_SHA256_DRIFT`.
- Le pré-enregistrement principal reste le commit distinct `cd27a68be792e8cc2c16e2369a9ef9d06980535c`, parent `f000b1dd5bccb1ab5919dbc2ebab2b782e4d66bf`. Aucun contenu préenregistré n'est modifié.

## Réconciliation des deux écarts

1. `PRE_REGISTERED.json` : Git blob inchangé `5e86ecc2677686d358a54f2e761effc93c8d1c49`, 1 630 octets. SHA-256 UTF-8 exact `2b5197c19212ef1571c682571ab3766671ad5d28134c387657663b438f74d4f5`. L'ancienne valeur `e8a4a268bcadbd3d2d929d7b118c5ec7ac296d4d758b106871337357b671f08a` n'était pas l'empreinte des octets commités.
2. `witness.py.gz.b64` : Git blob inchangé `c983687945d851fc79e78d61e67001eb16fc54ac`, 6 180 octets. SHA-256 UTF-8 exact `5970011fc6f20831d44ff03af241babb84679688bf607daa1f9d045576b40050`. L'ancien manifeste annonçait 6 181 octets et `0e7d1a9d9ffdb384a7b24b6a350bd2a3e03a34976b64388e8791438ead385d18`, valeur reproduite en ajoutant un LF final. Le fichier commité n'est pas modifié ; le manifeste décrit désormais les octets réellement commités.

## Correction minimale publiée

- `source-pins.json` ne change que les deux métadonnées ci-dessus : SHA-256 réel de `PRE_REGISTERED.json`, taille et SHA-256 réels de l'archive base64. Les Git blobs du pré-enregistrement, du témoin et du loader restent identiques.
- `SHA256SUMS` met à jour les entrées `PRE_REGISTERED.json`, `witness.py.gz.b64` et `source-pins.json`, puis ajoute ce présent addendum. Les sept autres entrées antérieures restent inchangées.
- Le terminal historique conserve le payload décompressé `374bb3c4deca0b9f9ebc22fd7cbc0efcdf4cc653106b0215fd36d2407093767f`. Le loader utilise `.strip()` avant le décodage base64. Cette réparation ne rejoue ni le loader ni le témoin scientifique et ne requalifie pas leur exécution.

## Limites et décision

- Réparation d'intégrité documentaire seulement ; les métriques synthétiques, H0/H1/H2 et le terminal historique ne sont ni recalculés ni réattribués.
- `D01` reste `PARK` : aucune transaction native, exploration réelle ou intégration runtime n'est démontrée.
- `evaluation.calibration` et `reasoning.route` ne portent toujours pas `origin_id` ; la stratification et le budget demeurent caller-side dans ce témoin.
- Aucun code source Astra, `main`, `ETAT.md`, PR, seuil, pré-enregistrement, modèle, runtime, Oracle, Quant, projet réel, permission, coût, STOP/C2 ou activation modifié.
- Adoption et intégration produit restent `PARK` ; une revue M06 peut consommer ce seul addendum et les nouveaux pins sans rejouer l'expérience.
