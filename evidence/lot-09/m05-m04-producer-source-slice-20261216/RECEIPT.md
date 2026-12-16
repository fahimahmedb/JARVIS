# M05 — exécution source-slice du producteur M04

Date : 16 décembre 2026

**Verdict :** PASS_SCOPE_M04_PRODUCER_SOURCE_SLICE / UNKNOWN_M05_CONSUMER_EXECUTION / PARK_PRODUCER_CONSUMER_E2E.

## Identités et périmètre

- Base de la branche à sa création : main 92d945d4f6153dcd3bdb30db10a28ef6f94c3106.
- Producteur M04 actuel, blobs vérifiés à la base puis re-vérifiés sur main au terme du lot :
  - jarvis/hermes_document.py blob e77afaed5b0722eb708af82a577d1851cda19d8b.
  - jarvis/memory.py blob 74fe8113f3512d58450d3342d33ed8cdaebd8d56.
  - jarvis/core.py blob c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601.
- Consommateur M05 visé, inchangé : m05-consultation-summary.ts blob 3731b4306767f8c4592f65c8c0a6f54d77aedb56.
- Harness source-slice :
  - producer_slice.py SHA-256 b11b887f2a83bf5cf6c4ab047f68975990d3800d32adcb3b67fb4897ba394419 ; Git blob f04437c459d84e068fe4e29cdd12c83dab729c2a.
  - producer_unicode.py SHA-256 7d79741293df39f52d6eb3318fa564ee21e67a11becff5f767bc5493d70129d4 ; Git blob 59fb61e3fe0768af38b016e20d3037a8d9bf8bc9.
- Journaux exécutés :
  - producer-ascii.log SHA-256 8a34c201565d486a1a94d7ed6ce99d5c6359618e7680ff2b35990f02e4dc32fc ; Git blob dde1bcae4b5abaf7a5ec9200c16aa15f1ddadc36.
  - producer-unicode.log SHA-256 6bbd977d88650f260baf7a47b4b0f8b7d9e2324d3c066cfcc3dc0f9146581aad ; Git blob 789910ad8a44fd0980ae56eec90bce2d001ba92d.

Ce lot exécute en scratch local des extraits de fonctions M04 copiés depuis les blobs épinglés, avec des types et une exception Refusal minimaux pour isoler le comportement documentaire. Ce n'est pas un import du package JARVIS complet ; le binder outil, le schéma enregistré et _checked_projection ne sont pas exécutés.

## Tests réellement exécutés

1. **ASCII, extrait traversant la limite 16 KiB** — 16 442 octets, 2 segments. BLOCK_LATE apparaît ligne 2 colonne 16 402 ; extrait [16 352, 16 422), pages [0,1]. PASS_FIXTURE apparaît ligne 3, pages [1]. ABSENT retourne 0 correspondance. Six contrôles is_running observés. Résultat PASS_M04_PRODUCER_SOURCE_SLICE.
2. **UTF-8, caractère multioctet à la frontière** — 16 391 octets, segments [16 383, 8]. Le premier octet de é se trouve à 16 383 ; le producteur recule la coupe au début du caractère. éQUERY est retrouvé ligne 2 colonne 16 373 ; extrait [16 323, 16 390), pages [0,1]. Quatre contrôles is_running. Résultat PASS_M04_UTF8_SOURCE_SLICE.
3. **Contre-exemple** — find_many avec deux requêtes identiques est refusé DOCUMENT_REQUEST_INVALID avant tout appel au lecteur (0 lecture).
4. **Compatibilité historique** — l'appel unitaire find retourne la forme search (sans searches) ; le consommateur M05 exige searches. Ce lot n'a pas exécuté le parseur M05 contre cette sortie.

Le premier lancement du scratch a échoué sur une assertion de longueur de fixture : les séparateurs de ligne étaient encodés littéralement. Le harness a été corrigé avant les deux exécutions réussies ; aucune source JARVIS n'a été modifiée.

## Challenge, limites et décision

- Le test couvre le producteur source-slice et ses offsets/pages, pas le consommateur exact. Le test M05 direct producteur→parseur reste UNKNOWN.
- Les reçus R07 10/10 et M05 9/9 restent des validations séparées sur fixtures/projections ; ils ne sont pas requalifiés en preuve end-to-end.
- Aucun test React/Vitest/DOM/renderer/Safari/iPhone ; aucune qualification native.
- Aucun accès au MacBook : sa configuration Remote Desktop indique allowedDirectories=[] (accès filesystem non restreint) ; ce périmètre large n'a pas été utilisé. L'appareil quant-p0-targer était offline lors du contrôle.
- Aucun changement à main, PR94, producteur, parseur, fixture existante, permission, service, runtime, Oracle, Quant, coût ou activation.

## Réconciliation après publication

- Main ensuite observé à deb01f7ca1a07ab3e07c0f20fa186a9dabbdff67 (revert M06 d'une consolidation ETAT non autorisée), ETAT blob 3a5bb142b2c9267cc4b11757dfdab4375237d549.
- Le tree main conserve les trois blobs M04 ci-dessus. L'ETAT courant conserve les quatre BLOCK M05 et C2 STOP / NON_EXECUTED ; les reçus M05 R3/R07 et nested-disclosure sont des lots séparés et ne démontrent pas ce test producteur→parseur.
- Compare main courant → cette branche : diverged, 14 ahead / 7 behind ; les cinq chemins du delta sont exclusivement sous evidence/lot-09/m05-m04-producer-source-slice-20261216/. Aucune rebase, fusion ou consolidation ETAT ; le delta reste evidence-only. Activité du chat M05 précédent : UNKNOWN.

**Décision :** conserver PASS_SCOPE_M04_PRODUCER_SOURCE_SLICE, mais UNKNOWN_M05_CONSUMER_EXECUTION. PARK la preuve producteur→consommateur exacte jusqu'à disponibilité d'un chemin scratch restreint permettant d'exécuter le blob parseur M05 exact contre ces sorties. Maintenir BLOCK_M05_BUILD_AUTHORIZED_PATH, BLOCK_LOCAL_BROWSER_POLICY, BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF, BLOCK_MOBILE_ENVIRONMENT_ADMISSION et C2 STOP / NON_EXECUTED.
