# M02 — contre-épreuve qualité du parseur JSON du canari Qwen

Date : 2026-12-16 CET  
Statut : `FINDING_NONFINITE_JSON_EXPONENT_OVERFLOW` / `PASS_SCOPE_FAIL_CLOSED_FIXTURE_REPRODUCTION` / `PARK_SOURCE_FIX_PENDING_DISTINCT_REVIEW`  
Branche evidence-only : `m02-review-qwen-tool-gate-nonfinite-json-20261216`  
Base main : `cc8e7cb1b2cc51aa5a34253c17ab91251b92a173`

## Sujet exact et réconciliation

PR #95 `m02/qwen-tool-gate-shape-guards-20261215`, HEAD `cceaeacef4a6301d78befe49fd2704f9136dd24f`, OPEN/DRAFT, 0 revue et 0 commentaire inline au contrôle. Comparaison au main courant : 5 commits ahead / 54 behind ; le diff contient le candidat `tools/qwen_tool_gate.py`, les tests et le reçu. Aucun fichier PR95 ni main n'a été modifié dans ce lot.

Sources exactes relues :
- candidat `tools/qwen_tool_gate.py`, blob `91402a43d730c80a4c4a4aa6f157898a72b75329` ;
- test de contrôle `tests/test_qwen_tool_gate_run.py`, blob `86e371a80592246175d6e542531c9a80a7f8926a` ;
- tests unitaires existants `tests/test_qwen_tool_gate.py`, blob `cf6a7feeabaa506bb55e92cdfcf09a57acbbaf0f` ;
- source antérieure `tools/qwen_tool_gate.py`, blob `2af1b1073dba519e8b8397772f849052c594fd7d`.

## Contre-exemple exécuté

Environnement scratch : CPython 3.13.5.

La fonction exacte `strict_json` rejette les tokens explicites `NaN` et `Infinity` via `parse_constant`, mais ne fournit pas de `parse_float`. Python convertit donc le nombre JSON valide `1e9999` en `float('inf')`, sans appeler `parse_constant`.

Reproduction :
1. Entrée synthétique de réponse : `{"model":"jarvis-qwen35-4b","choices":[{"index":0,"message":{"role":"assistant","content":"PARK"},"finish_reason":"stop"}],"usage":{"ratio":1e9999}}`.
2. `strict_json` accepte la réponse avec `usage.ratio = inf`.
3. Le contrôle `final(body, "PARK")` passe, car il ne contrôle que le message assistant et ignore le champ supplémentaire.
4. `emit` appelle `json.dumps(..., allow_nan=True par défaut)` : la ligne JSONL contient `Infinity`.
5. Le même `strict_json` refuse ensuite cette ligne avec `NONFINITE_JSON`.

SHA-256 de la ligne JSONL non standard reproduite : `027257ddb8ebf70182377a98db6e4b2bd220ebc954f9bbd20963efeceda491d9`.

Résumé structuré du challenge et du contrôle corrigé : SHA-256 `e90011a0061d1b03c781b4d4e6d3cfe1e33bd7857916a84666e08c7e3092a9c9`.

## Correction minimale vérifiée en scratch

Variante locale du parseur : ajouter `parse_float=finite_float`, où `finite_float(token)` convertit puis refuse toute valeur pour laquelle `math.isfinite(value)` est faux. `math` est déjà importé dans le fichier.

Résultats exécutés :
- `1.25` : ACCEPT, fini ;
- `-1e308` : ACCEPT, fini ;
- `1e9999` : REJECT `NONFINITE_JSON` ;
- `NaN` : REJECT `NONFINITE_JSON`.

Ce contrôle valide uniquement la correction du parseur isolé ; il ne s'agit pas d'une exécution complète du canari ni de la suite PR95.

## Conclusion et limites

**Fait :** un exposant JSON extrême est accepté comme infini, peut être sérialisé en `Infinity` dans le journal, et ne bloque pas à lui seul le contrôle final.  
**Risque :** intégrité et relisibilité du journal de preuve ; le statut applicatif peut rester PASS malgré une ligne JSONL non standard.  
**Protection :** aucune commande, aucun outil, aucune inférence et aucun effet externe ne sont déclenchés par ce chemin ; le défaut observé porte sur le parseur et le journal.

**Décision :** `PARK_NONFINITE_JSON_FLOAT_OVERFLOW_FIX_PENDING_DISTINCT_REVIEW`. La correction minimale est vérifiée en scratch mais n'est pas appliquée à PR #95. Conserver PR #95 en DRAFT jusqu'à revue distincte et intégration du test de régression dans un lot autorisé. Aucun lancement Qwen/Hermes, aucun HTTP, Oracle, Quant, projet réel, permission, service, coût, C2 ou lot masqué.

Cette contre-épreuve M02 n'est pas une revue GitHub formelle par un reviewer distinct et ne constitue pas un nouveau test complet du canari.
