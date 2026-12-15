# R08 — Ordre observé et retour B/F29/B (DEV uniquement)

## Identités et périmètre

- Claim #7720541453 dans issue #21; précédent lot Trial.first terminé #7720511008, non rejoué.
- Base main d8e3a3b80f979d3db49741bd7862a57bf6addaab, AGENTS 60aacdfab4617ce65fbb07360c2ab221e604d411.
- Astra II au commit 53dfe5207c9c647bb63bbaa8db9f4cb520ea57cd; evidence.py 137383196ff4c4dc61f27bf937859edf06decdf5 et strategy.py 37b5a6e3e5b631ede7cb9b7160a07f8571165e9e, blobs entiers recalculés indépendamment en JS (vecteur SHA1 abc vérifié).
- Critères existants : RECETTE.md 03f994012608fbc9913fa9678c62018127d563aa et BA_L10_EXPERTISE.md 1813c4fd3fd009ad108883f30754d21f74f4b8b8. Aucun nouveau seuil ou admission.
- Scratch local privé, Python 3.13.5, PID388 terminé; aucune inférence, interaction Hermes, Oracle/Mac/Quant, projet réel, modification de branche consommateur ou activation. Aucun coût additionnel engagé.

## Expérience réellement exécutée

Deux extraits exacts (exposure et helpers) épinglés avant compilation. Six permutations exhaustives des trois sessions synthétiques. Le caller fictif reclasse les lignes selon leurs rôles déclarés au lieu de préserver la chronologie. Oracle indépendant : position centrale du traitement pour le motif physique; identité exacte des sessions pour le plan figé de la fixture.

- Reclasser a posteriori : 6/6 EXPOSURE_ONLY, dont 4/6 avec motif chronologique physiquement incompatible avec B/F29/B.
- Passer l'ordre réel : 2/6 EXPOSURE_ONLY (les deux permutations avec traitement au milieu).
- Joindre l'ordre indépendant aux identités déjà figées : 1/6 EXPOSURE_ONLY, 5/6 INCOMPARABLE_ORDER (dont une avec motif B/F29/B valide mais identités avant/après inversées).
- Ordre absent -> UNKNOWN_ORDER; 5 traces discordantes/incomplètes -> INCOMPARABLE_ORDER; 3 contrôles négatifs originaux préservés.
- Deux mondes synthétiques avec comportement final différent ont la même exposition: EXPOSURE_ONLY ne prouve ni résultat intellectuel, ni rollback comportemental.

Terminal: 4/4 méthodes, exit 0. Aucun défaut de l'évaluateur d'exposition identifié; le contre-exemple concerne un caller hypothétique et lossy, non une observation de production. La fonction de jointure du harnais est illustrative et ne doit pas créer un nouveau registre, critère ou garde.

## Décision de consommation

CONNECT_EXISTING_EXPOSURE / NO_CHANGE_REQUIRED côté Astra. Préserver l'ordre des événements réellement observés et réconciliés dans le reçu existant; ne pas reconstruire l'ordre à partir du plan, des noms des bras ou d'un tri. Si provenance/chronologie de la séquence non établie, UNKNOWN pour l'exposition séquentielle. Si les identités avant/après ne sont pas préalablement fixées, ne pas transformer leur permutation en faux échec du motif physique. L'ordre indépendant de fixture est supposé fiable, pas authentifié par ce test; un ordre autoproduit reproduirait la faille.

F29 natif/R8 NON_EXECUTED; gain et rollback comportemental UNKNOWN. M06/M02 restent propriétaires des consommateurs. Aucun merge, auto-revue ou changement de seuil; ne pas rejouer le test natif.

## Reproduction et intégrité

Archive JSON nom->texte, gzip/base64. Extraire uniquement les quatre noms ci-dessous dans un scratch neuf privé; python -I -B test_return_order.py. Les fichiers contiennent uniquement des extraits de code et données synthétiques.
- helpers.py (255 B) aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4
- exposure.py (927 B) dab37f39993b85ac9575e391d10a57ab0940c73d
- test_return_order.py (4494 B) b8a41e153cd13f751458580f29e0f449a470ce34
- terminal.log (1178 B) 7a85f8cb0490ef9a3b9b67d4e464a03ff613c169
- gzip 2448 B, SHA256 627184bed2235f7912e1593251ea74759acf3271969d3ae45ab699082822baf0; base64 3264 caractères.

```base64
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
```
