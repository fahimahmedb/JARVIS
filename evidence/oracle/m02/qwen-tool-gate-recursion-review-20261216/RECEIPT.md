# M02 — contre-épreuve de profondeur JSON du canari Qwen

Date : 2026-12-16 CET  
Statut : `FINDING_UNCAUGHT_JSON_RECURSION` / `PASS_SCOPE_SOURCE_DERIVED_REPRODUCTION` / `PARK_SOURCE_FIX_PENDING_DISTINCT_REVIEW`  
Branche evidence-only : `m02-review-qwen-tool-gate-recursion-20261216`  
Base main : `28be3a12a3b50525685f4b9e97d2ff91a1796476`

## Sujet exact et réconciliation

PR #95 `m02/qwen-tool-gate-shape-guards-20261215`, HEAD `cceaeacef4a6301d78befe49fd2704f9136dd24f`, OPEN/DRAFT. Contrôle GitHub du 16 décembre : 0 revue et 0 commentaire inline. Aucun fichier PR95 ni main n'a été modifié dans ce lot.

Source exacte relue :
- `tools/qwen_tool_gate.py`, blob `91402a43d730c80a4c4a4aa6f157898a72b75329`.
- `strict_json`, lignes 31–39 : `json.loads(..., object_pairs_hook=pairs, parse_constant=constant)`; aucun traitement de `RecursionError`.
- `request`, lignes 80–91 : réponse limitée à 1 MiB puis transmise à `strict_json`.
- `run`, lignes 99–129 : le fichier de sortie est ouvert avant le `try`; le tuple d'exceptions géré est `(OSError, ValueError, TypeError, KeyError, StopIteration, IndexError, http.client.HTTPException)`. `RecursionError` n'y figure pas et n'est pas une sous-classe de `ValueError`.

## Contre-exemple réellement exécuté

Environnement scratch : CPython 3.13.5.

Contrôle positif : une réponse JSON ordinaire `{"data":[{"id":"jarvis-qwen35-4b"}]}` est acceptée.

Entrée négative source-derived : objet JSON valide contenant un champ supplémentaire imbriqué à 10 000 niveaux :
```python
raw = (
    '{"data":[{"id":"jarvis-qwen35-4b"}],"ignored":'
    + '[' * 10000 + '0' + ']' * 10000
    + '}'
)
```
- Taille : 20 048 octets, sous la limite de 1 048 576 octets.
- SHA-256 de l'entrée : `cc5593f2085243b3e8516840881151ed7cb9520d71e1346889db776ea2de119e`.
- La fonction `strict_json` exacte, recopiée du blob source, lève `RecursionError: maximum recursion depth exceeded while decoding a JSON array from a unicode string`.
- `issubclass(RecursionError, ValueError)` retourne `False`.
- Le tuple de capture exact de `run` ne capture pas cette exception. Dans le harnais run-style, l'exception s'échappe et le fichier de sortie, déjà créé, reste vide : aucun enregistrement `BLOCK_QWEN_TOOL_CANARY` n'est produit.
- Contrôle correctif du harnais : ajouter `RecursionError` au tuple de capture produit un unique enregistrement `BLOCK_QWEN_TOOL_CANARY`. SHA-256 de cette ligne JSONL terminée par newline : `81eb09004dce50b26815d951a2a53e7f3d3a67d2e6f1b124aaaaea99b96fb04c`.

Le harnais a exécuté le corps exact de `strict_json` et le tuple exact de capture, dans un petit contrôle de flux de type `run`. Ce n'est pas l'import du module complet, ni un appel HTTP, ni l'exécution de `run()` contre un serveur local. La preuve porte sur la propagation de l'exception et le défaut de capture ; elle ne revendique pas un test end-to-end.

## Conclusion et limites

**Fait :** un document JSON de 20 048 octets, donc inférieur au plafond de réponse, peut faire lever `RecursionError` dans le parseur. Le traitement d'erreur de `run` ne la capture pas.  
**Conséquence :** la sortie peut être laissée sans verdict structuré plutôt qu'avec `BLOCK_QWEN_TOOL_CANARY`. Ce finding ne démontre ni faux PASS, ni exécution d'outil, ni effet externe.  
**Correction minimale candidate :** capturer explicitement `RecursionError` dans `run`, ou le convertir dans `strict_json` en `Block("JSON_NESTING_LIMIT")`. Ajouter une régression qui vérifie qu'une réponse imbriquée sous la limite d'octets donne un verdict BLOCK et aucun POST de complétion. Aucune correction source n'a été appliquée.

**Décision :** `PARK_SOURCE_FIX_PENDING_DISTINCT_REVIEW`. PR #95 reste DRAFT. Cette contre-épreuve est distincte du finding `1e9999` publié sur la branche `m02-review-qwen-tool-gate-nonfinite-json-20261216` ; aucun de ses tests n'a été rejoué ici.

Aucun modèle, runtime Hermes/Qwen, HTTP, Oracle, Quant, C2, corpus masqué, projet réel, permission, service, coût, STOP ou activation n'a été sollicité ou modifié.
