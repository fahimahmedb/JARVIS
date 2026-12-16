# M02 — addendum de contre-épreuve du débordement JSON exponentiel

Date : 2026-12-16  
Statut : `PASS_SCOPE_M02_JSON_FLOAT_OVERFLOW_FIXTURE_CHALLENGE` / `PASS_SCOPE_PARSE_FLOAT_FINITE_GUARD` / `RECOMMEND_EMIT_ALLOW_NAN_FALSE` / `UNKNOWN_FULL_CANARY`  
Branche evidence-only : `m02/qwen-json-overflow-addendum-20261216`  
Base main : `715342880a4d19e0a11e8ceb84bdecfac326f963`

## Sujet exact et réconciliation

- PR #95 `m02/qwen-tool-gate-shape-guards-20261215`, HEAD `cceaeacef4a6301d78befe49fd2704f9136dd24f`, OPEN/DRAFT, inchangée au contrôle.
- Source candidate `tools/qwen_tool_gate.py`, blob `91402a43d730c80a4c4a4aa6f157898a72b75329`.
- Reçu initial du finding : `m02-review-qwen-tool-gate-nonfinite-json-20261216`, commit `4c1605236c08e34eba0f25fe76c71f99ee8b38ff`, blob `911a92a0d6d2d11de6644ee0004a7da759640dd4`. Il avait déjà exécuté quatre cas ; aucun de ces cas n'a été rejoué ici comme preuve nouvelle.
- HEAD main avant ce lot : `715342880a4d19e0a11e8ceb84bdecfac326f963`. Trois commits main depuis le HEAD précédent `528c6ca1be91f5f0eca3da1a8bba093647d27aad` ne changent que `ETAT.md` et concernent M03 ; aucun fichier source M02 n'a changé.

## Test réellement exécuté

Environnement scratch : CPython 3.13.5. Le script `probe.py` extrait le contrat exact de `strict_json` du blob source ci-dessus et compare le parseur courant au correctif proposé `parse_float=finite_float`. Ce n'est pas une exécution du module complet.

- `python3 probe.py` — exit 0, 9/9 tests PASS.
- Le parseur courant convertit `1e9999` en `inf` ; le finding est confirmé.
- Le correctif `parse_float` refuse les débordements positifs/négatifs, y compris dans les objets/tableaux imbriqués et avec exposant majuscule.
- Les valeurs finies `1.25`, `1e308`, `-1e308`, `-0.0`, `1e-308` restent acceptées.
- Les constantes `NaN`/`Infinity` et les clés dupliquées restent refusées.
- Contre-exemple de portée : `1e-9999` est converti en `0.0` (sous-débordement fini). Ce comportement est distinct du finding non-fini ; si des champs numériques devaient devenir autoritaires, il faudrait définir séparément une politique de précision/range, pas étendre silencieusement ce correctif.
- `json.dumps` par défaut émet `Infinity` pour `float("inf")`; `allow_nan=False` refuse ce cas et accepte une valeur finie. Ce garde est testé comme comportement de la bibliothèque standard, mais n'est pas encore intégré dans `emit`.

## Challenge, décision et limites

**Fait :** le correctif `parse_float=finite_float` est suffisant pour fermer le débordement exponentiel reproduit sur le chemin de parsing testé.  
**Déduction :** ajouter `allow_nan=False` dans `emit` donne une seconde barrière indépendante contre une ligne JSONL non standard si un autre chemin introduit ultérieurement un flottant non fini.  
**Décision :** conserver PR95 DRAFT jusqu'à l'intégration de la régression et à la revue distincte applicable. Le changement de source n'est pas appliqué par cet addendum ; PR95 et main ne sont pas modifiées.

Aucun modèle, Hermes, HTTP, Oracle, Quant, projet réel, permission, service, coût, C2, STOP ou lot masqué n'a été sollicité/rejoué. Aucun test complet du canari, aucune suite PR95 complète et aucune qualification Hermes–Qwen ne sont revendiqués.
