# M06 — revue consommateur R08 F01/C11 placebo-UNKNOWN v2

Date : 2026-12-16

**Verdict :** `PASS_SCOPE_M06_F01_C11_LINKED_COMPOSITION_AND_PLACEBO_UNKNOWN_V2` / `NO_CHANGE_REQUIRED_TO_R08_V2_WITNESS` / `UNKNOWN_ORIGINAL_PREREGISTRATION_CHRONOLOGY` / `PARK_ADOPTION_PENDING_DISTINCT_REVIEW`.

## Périmètre et état de reprise

Revue consommateur M06, read-only et evidence-only, du complément R08 v2 répondant au finding M06 #7755756732. M06 n'a exécuté ni rejoué le témoin : les résultats d'exécution ci-dessous proviennent du terminal R08, consommé sans rejeu.

- Main courant à la reprise : `c041b5f57b4ddde9dbf626e5b0f0f55619001dce`.
- ETAT courant : blob `b18f737d436a9249d0d9ef293cb5747251a6fde2`.
- Branche R08 : `support/r08-falsification-loop-composition-20261216`, HEAD vérifié `a4808dc1d4849775c4c2149ba4ce0238863c051a`.
- Activité du précédent fil M06 : UNKNOWN ; aucun reçu M06 de consommation v2 n'a été trouvé dans les surfaces vérifiées au moment de cette revue. Aucun arrêt du fil n'est revendiqué.

## Identités exactes

Chronologie Git vérifiée :
- Composition post-revue v1 : `4aa3c91ff46aa36ad8e83085587680ad12b0c72a`, parent `737f633934d8482a8b798283de3332bc4ff44712`.
- Pré-enregistrement complémentaire placebo-UNKNOWN : `42d87854249a8908c02a890bceead57cab7c3bbe`, parent `4aa3c91ff46aa36ad8e83085587680ad12b0c72a`.
- Exécution v2 : `a4808dc1d4849775c4c2149ba4ce0238863c051a`, parent `42d87854249a8908c02a890bceead57cab7c3bbe`.

Artefacts v2 :
- Protocole `COMPOSITION_PLACEBO_UNKNOWN_PREREGISTERED.md`, blob `3cd77cd71bd8e4ffb759effaf5df39a08e976d06`.
- Témoin `composition_witness_v2.py`, blob `66dbe057e20a0475d5e45518812ba3667381dca9`.
- Terminal `composition_terminal_v2.log`, blob `d8200e9e1fb451e52af69d80d43f9ab6259ae673`.
- Reçu R08 `COMPOSITION_RECEIPT_V2.md`, blob `988cf8a8f32c9329df9b7f7ba957717ab9aa5c36`.
- Pins `source-pins-v2.json`, blob `b62770ec49f9bb9324cc377d0bea8dd7183f7f4e`.
- Manifeste `SHA256SUMS_V2`, blob `dea9637e005f62b3850e454635842ba9a5c07829`.
- Sources inchangées : `science.py` blob `71a281f1179d338ce9fe873266b0b865b94824fa`, `strategy.pyfrag` blob `5b8fd8454c705130a9d716ef2e475f1df8c935d5`.

## Vérifications consommateur

1. **Chronologie :** le commit de protocole placebo-UNKNOWN précède le commit du run v2 dans la chaîne parentale. Le complément n'est pas appliqué rétroactivement au run v1.
2. **Contrat placebo inconnu :** le protocole exige exactement `UNKNOWN`, aucun survivant/gagnant/primary confirmation, clé placebo conservée dans `unknown`, `execution_authorized=False` et `promotion=False`.
3. **Témoin :** `test_missing_placebo_outcome_unknown` utilise une issue primaire qui favoriserait le modèle médiateur et `placebo_outcome=None`; il vérifie le statut UNKNOWN, les clés placebo UNKNOWN pour les deux hypothèses, `survivors=[]`, `winner=None`, `primary_confirmation=False`, autorité et promotion fausses.
4. **Contre-exemple placebo contradictoire :** le test distinct conserve `VETO`, deux hypothèses contredites, aucun survivant/gagnant/confirmation, autorité et promotion fausses.
5. **Composition et régressions :** les 10 tests couvrent les deux vérités synthétiques, issue primaire inconnue, placebo contradictoire, placebo seul, baseline incompatible, budget nul, placebo inconnu, contrôle absent, designs équivalents ambigus et flux sélection → predict → falsifiers.
6. **Terminal R08 :** CPython 3.13.5, `python -I -B -S composition_witness_v2.py`, 10 tests, 0 échec, 0 erreur, exit 0. M06 n'a pas exécuté cette commande.
7. **Intégrité :** recalcul indépendant des quatre SHA-256 du manifeste v2 : 4/4 concordants pour le témoin, le terminal, le reçu et `source-pins-v2.json`. Les Git blobs concordent avec les identités publiées.

## Décision et limites

- Le finding M06 #7755756732 est traité dans le scope : le verdict placebo-UNKNOWN est maintenant pré-enregistré avant le run v2 et explicitement testé.
- `NO_CHANGE_REQUIRED_TO_R08_V2_WITNESS` dans le périmètre examiné.
- La chronologie du pré-enregistrement original reste `UNKNOWN` : le protocole original, son témoin et son terminal étaient dans le même changeset. Les addenda post-revue ne transforment pas le run initial en confirmation.
- Témoin et oracle synthétique restent de même auteur ; aucune réplication scientifique indépendante ni revue humaine indépendante formelle n'est démontrée.
- Résultat limité à la composition logicielle DEV sur fixtures synthétiques. Il ne prouve ni causalité réelle, qualité de modèle, utilité/gain, intégration native, F29, N4/N5 ou adoption. Adoption `PARK`.
- C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`.
- Aucun code source Astra, main, ETAT, PR, permission, modèle, runtime, Oracle, Quant, projet réel, coût, activation ou STOP n'a été modifié par cette revue.

**Prochaine action M06 :** consommer uniquement une nouvelle preuve R08 indépendante ou une correction vérifiée de ses métadonnées de calibration par origine ; ne pas rejouer le témoin v2.
