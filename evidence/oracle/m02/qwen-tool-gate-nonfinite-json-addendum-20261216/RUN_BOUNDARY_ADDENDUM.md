# M02 — addendum de test du chemin `run()` pour le débordement JSON

Date : 2026-12-16  
Statut : `PASS_SCOPE_M02_JSON_OVERFLOW_RUN_BOUNDARY_3_OF_3` / `PASS_SCOPE_FAIL_CLOSED_RUN_PATH` / `NO_NETWORK`  
Branche evidence-only : `m02/qwen-json-overflow-addendum-20261216`  
Commit précédent : `3675d5617a80c3aba72f5ea4b1f906812c88d135`

## Pins et reproduction

- Snapshot exact `qwen_tool_gate_source.py` : blob PR95 `91402a43d730c80a4c4a4aa6f157898a72b75329`, 7 224 octets, SHA-256 `a31fb970b3429d0b8893ef1024c9959c9d01d959cdba79b28525b88b87adc50d`. Le probe recalcule le Git blob et refuse toute autre source.
- Test `run_boundary_probe.py` : blob `64af546a5206d4bd38bbb4e081473c83b5a28827`, SHA-256 `796e6cddcaef17062b3ff940023e907830551c59915755a8436790cc1d2d4247`.
- Log `run_boundary.log` : blob `75141bee2178d4095551e2e80a67c7de45294303`, SHA-256 `30c4f3d407bc44ac6be0588787f0f9a6e9dd8b24adc6337829edb9bb72211e8a`.
- Le probe applique en scratch une seule substitution à `strict_json` : ajout de `parse_float=finite_float`, utilisant `math.isfinite`. Aucun fichier PR95 n'est modifié.

## Exécution réellement effectuée

Environnement : CPython 3.13.5 ; `py_compile` PASS ; `python3 run_boundary_probe.py` exit 0, 3/3 PASS.

1. **Contrôle RED sur la source originale :** `1e9999` dans `/v1/models` est accepté ; le flux atteint `/slots` puis le point d'appel de complétion. La complétion est remplacée par une exception sentinelle avant tout modèle ou réseau ; le journal contient `meta` puis le verdict sentinelle.
2. **Contrôle corrigé — `/v1/models` :** exit 2, un seul verdict `BLOCK_QWEN_TOOL_CANARY / NONFINITE_JSON`, aucun appel `/slots` ni complétion.
3. **Contrôle corrigé — `/slots` :** exit 2, un seul verdict `BLOCK_QWEN_TOOL_CANARY / NONFINITE_JSON`, aucun appel de complétion.

Le faux transport `request` parse des chaînes JSON synthétiques ; `completion` est stubée ; `mem_available` est fixe. Aucun socket, HTTP, serveur, Qwen, Hermes, Oracle ou Quant n'a été sollicité.

## Décision et limites

**Fait :** sur le vrai `run()` du blob PR95, le garde `parse_float` transforme le débordement observé en refus structuré avant l'appel modèle.  
**Portée :** intégration de contrôle locale avec transport simulé, pas test du canari complet ni de son endpoint réel.  
**Décision :** le finding est confirmé et le correctif proposé passe le chemin `run()` testé. Conserver PR95 OPEN/DRAFT jusqu'à intégration de la régression et revue distincte. `allow_nan=False` reste une défense complémentaire recommandée, non intégrée.

Aucun modèle, runtime, service, permission, coût, C2, STOP ou lot masqué n'a été sollicité/rejoué ; aucun code produit ou main n'a été modifié dans ce batch.
