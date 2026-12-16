# M06 — recontrôle de réparation des métadonnées origin-calibration (16 décembre 2026)

Disposition : `PASS_SCOPE_ORIGIN_CALIBRATION_MANIFEST_REPAIR_VERIFIED` / `CLOSED_FINDING_SCOPE_R08_SOURCE_PINS_SHA256_DRIFT` / `PARK_ORIGIN_INTEGRATION_AND_PRODUCT_ADOPTION`.

## Sujet et base

Consommation du correctif minimal annoncé par R08 #7755903967 pour le finding M06 #7755689364. Le choix retenu est la branche de réparation de provenance, qui conserve les octets du pré-enregistrement et de l'archive et corrige les métadonnées pour décrire les blobs réellement commités. La branche alternative `support/r08-origin-calibration-integrity-repair-20261216` restaure un LF final ; elle n'est pas choisie ni fusionnée.

- Base main de cette branche M06 evidence-only : `48448db134cca242f1c8eb8b6dad60fd7e4c15f9`.
- `ETAT.md` à cette base : blob `86e4ce770725323861fb7d5226b9b1cd56f8712e`, non modifié.
- Finding M06 initial : commit `0e7b84909cedf1a5f936b42ea8fc82bb465a482e`, reçu blob `79af41dcf906b8a8798da78d9f82cd8ce4b29146`.
- Branche R08 retenue : `support/r08-origin-calibration-provenance-repair-20261216`, HEAD `5c321e45883c99f7b9fe1117f91ee6e3899975de`.
- Addendum R08 : `PROVENANCE_REPAIR_ADDENDUM.md`, blob `20df31889b4f919162e1669c5906fba224e02b4c`.
- `source-pins.json` corrigé : blob `84b866382ee627aa372afd97693b8615c8a43c70`.
- `SHA256SUMS` corrigé : blob `a2f01daeb801543e3a8704387c3b44dc22996fca`.

## Préservation des artefacts scientifiques

Les identités du run historique restent inchangées :
- Pré-enregistrement JSON : blob `5e86ecc2677686d358a54f2e761effc93c8d1c49`, 1 630 octets.
- Archive témoin : blob `c983687945d851fc79e78d61e67001eb16fc54ac`, 6 180 octets.
- Loader : blob `d616e6c7c253a3c58f487c1dd709ae24b0772d9a`.
- Terminal : blob `6cbb9461c7642832e9e8dd983de0b8bddd2d10c1`.
- Résultats : blob `7ae0bc1d23fe2a2bbeedab38f5d2bab10fc0b4e2`.
- Reçu R08 original : blob `44832716ffe7f437a7e0ab4c6e2733bc769b6783`.
- Commit de pré-enregistrement : `cd27a68be792e8cc2c16e2369a9ef9d06980535c`, distinct et antérieur au run ; contenu inchangé.

## Vérification réellement exécutée

Relecture des 10 entrées de `SHA256SUMS` depuis la branche R08 réparée et recalcul SHA-256 UTF-8 sur les octets distants exacts. L'implémentation a passé le vecteur standard `abc`.

| Fichier | SHA-256 recalculé | Résultat |
|---|---|---|
| `PRE_REGISTERED.md` | `77e7a203d7bd2035384f7fe966543161368ef3c24fac263b40a5ee15d407f0ba` | PASS |
| `PRE_REGISTERED.json` | `2b5197c19212ef1571c682571ab3766671ad5d28134c387657663b438f74d4f5` | PASS |
| `PRE_REGISTERED_ERRATUM.md` | `10199e146a0bb5230aaa43e037147a0877689ec2bd8f08582b1251d517303ba3` | PASS |
| `RECEIPT.md` | `a43c3cad8cccfba2632656a47e3438a73c5b623d66e6896d329e20b69705b0c5` | PASS |
| `RESULTS.json` | `1cce53c72c75a959a6ac3a1131e218193e2e3718dbd144db06f125bb819a9e81` | PASS |
| `source-pins.json` | `1ca4411ea269c911e164b97a3d9912e10e19ba7883f3a91da3fa1faf0f62ab95` | PASS |
| `terminal.log` | `25a4ddfa12f2eae96a942153e70ea4e2fb6580d7d3327a471cce182aa3d4a932` | PASS |
| `witness.py` | `72791fcb19de9163c01cd15b93539ddb8da0df3de67e83e469901396a114d81b` | PASS |
| `witness.py.gz.b64` | `5970011fc6f20831d44ff03af241babb84679688bf607daa1f9d045576b40050` | PASS |
| `PROVENANCE_REPAIR_ADDENDUM.md` | `6065967070415f57cb8ece49c1f1df5bf39d128cdeeec2326177e00ef90e05fb` | PASS |

Résultat : **10/10 PASS**. Le manifeste décrit désormais les octets réels ; aucun pré-enregistrement, archive, loader, terminal, résultat, source Astra ou critère n'a été modifié. Le témoin, le loader et les calculs scientifiques n'ont pas été rejoués.

## Décision

- `FINDING_SCOPE_R08_SOURCE_PINS_SHA256_DRIFT` : **CLOSED** pour la branche de réparation de provenance.
- `PASS_SCOPE_ORIGIN_CALIBRATION_MANIFEST_REPAIR_VERIFIED` : intégrité documentaire des 10 fichiers vérifiée.
- La démonstration métrique synthétique reste inchangée et bornée au jeu 90/10. `origin_id` et le ledger global ne sont toujours pas portés par `evaluation.calibration`/`reasoning.route`; les sources snapshot restent absentes du main actuel.
- `PARK_ORIGIN_INTEGRATION_AND_PRODUCT_ADOPTION` : contrat de provenance/origine, budget global runtime, source produit courante, indépendance réelle et revue/qualification distincte restent non démontrés.

Aucun rejeu, source Astra, main, `ETAT.md`, PR, pré-enregistrement, modèle, runtime, Oracle, Quant, projet réel, permission, coût, STOP/C2 ou activation modifié.
