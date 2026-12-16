# M02 — contre-épreuve du sous-débordement JSON et de la fidélité des journaux PR95

Date : 2026-12-16 CET  
Statut : `PASS_SCOPE_M02_JSON_UNDERFLOW_LOGGING_BOUNDARY` / `FINDING_NONZERO_JSON_UNDERFLOW_LOSS_IN_LOG` / `NO_CHANGE_REQUIRED_TO_CANARY_VERDICT` / `PARK_RAW_JSON_FIDELITY_REPAIR`  
Branche evidence-only : `m02/qwen-json-underflow-boundary-20261216`  
Base main : `61c464fbf03e3fb2ad6852f3871b5f5cb8d7aeb0`  
HEAD de la branche après publication du script et du journal : `99ca6d740b766fac2853852fcd5f3a5fb823d4b1`

## Sujet exact et réconciliation

PR #95 `m02/qwen-tool-gate-shape-guards-20261215`, HEAD `cceaeacef4a6301d78befe49fd2704f9136dd24f`, OPEN/DRAFT, 0 commentaire et 0 revue au relevé. Source exacte `tools/qwen_tool_gate.py`, blob `91402a43d730c80a4c4a4aa6f157898a72b75329`, SHA-256 du snapshot connu `a31fb970b3429d0b8893ef1024c9959c9d01d959cdba79b28525b88b87adc50d`.

Le canon mentionnait déjà le sous-débordement `1e-9999 → 0.0` comme limite distincte non qualifiée. Cette contre-épreuve le qualifie au périmètre strict parser/final/logging, sans modifier PR95.

## Exécution réellement effectuée

Environnement : CPython 3.13.5 ; `py_compile` PASS ; probe local exit 0 ; aucun réseau.

Le script réutilise textuellement les implémentations PR95 de `strict_json`, `message`, `final` et `check_slots` depuis le blob source exact, ainsi que le garde scratch `parse_float=finite_float` proposé dans l'addendum M02 précédent.

Contre-exemple :
1. Réponse JSON synthétique avec `usage.ratio=1e-324`, modèle exact et message assistant `PARK`.
2. Le parseur original accepte la réponse ; le garde `parse_float + math.isfinite` l'accepte aussi.
3. `Decimal("1e-324") != 0`, mais la conversion float donne `0.0`, qui reste fini.
4. Le contrôle `final(body, "PARK")` accepte le message attendu.
5. La sérialisation JSONL par `json.dumps` écrit `"ratio": 0.0`, perdant le token numérique non nul d'origine.

Contre-épreuve de portée :
- `n_ctx=1e-324` ne franchit pas `check_slots` : la valeur est un float, alors que le garde exige `type(n) is int` et au moins 64 000.
- Bornes observées : `1e-323` conservé ; `5e-324` conservé comme plus petit sous-normal positif ; `1e-324` converti en zéro ; `0e-9999` représente bien zéro.

## Artefacts et empreintes

- Probe : [underflow_boundary_probe.py](underflow_boundary_probe.py), Git blob `16d5e824218ba224b960b214f0344d292bc8abd2`, SHA-256 `f56c495a1714c60769c5feec41ae037d8840bc74090fc26b409fafd8fd9ff120`.
- Journal : [underflow_boundary_probe.log](underflow_boundary_probe.log), Git blob `da887b494ac8b8ed47b3db87f1a88159be1e2385`, SHA-256 `9f7216d12eb60a592eeffecf8463f7eeedf4aec85ae542124379530630e78690`.

## Conclusion et limites

**Fait :** un nombre JSON décimal non nul trop petit pour un float IEEE-754 peut être normalisé en `0.0` dans le journal ; le garde `math.isfinite` ne le détecte pas.  
**Fait :** dans les champs effectivement utilisés par le canari, le garde de contexte exact-int refuse cette forme ; le cas démontré affecte un champ supplémentaire `usage` ignoré par le verdict.  
**Déduction limitée :** perte de fidélité du journal, pas contournement du verdict ni faux succès démontré.  
**Décision :** ne pas modifier PR95 ni ses seuils. `NO_CHANGE_REQUIRED_TO_CANARY_VERDICT`. `PARK_RAW_JSON_FIDELITY_REPAIR` : si ce sujet est repris, conserver le corps JSON brut ou définir explicitement la politique de précision numérique avant toute correction.

Pas d'exécution complète de `run()`, pas de Qwen/Hermes, HTTP, Oracle, Quant, C2, lot masqué, STOP, service, permission, coût, activation ou modification de source. Cette preuve n'est ni une qualification du canari complet ni une revue GitHub formelle distincte.
