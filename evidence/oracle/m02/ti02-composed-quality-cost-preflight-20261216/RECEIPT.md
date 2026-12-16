# M02 — composition du préflight TI02 qualité + coût externe

Date : 16 décembre 2026  
Rôle : M02 — Intelligence  
Statut : \`PASS_SCOPE_M02_TI02_COMPOSED_PREFLIGHT_CANDIDATE\` / \`FINDING_TI02_SOURCE_FALSE_PASS_BOOLEAN_BUDGET\` / \`FINDING_TI02_UNHASHABLE_VERDICT_ORACLE_TYPEERROR\` / \`PARK_SOURCE_INTEGRATION_PENDING_DISTINCT_REVIEW\` / \`UNKNOWN_REAL_LEDGER_COST\`

## Sources et dépendances réutilisées

- Branche evidence-only : \`m02/ti02-composed-quality-cost-preflight-20261216\`.
- Base main à la création : \`6f1d6b37be4363049512345cc4faa652f3cef834\`.
- Contrat TI02 source : \`m02/ti02-full-cost-ledger-contract-20261216\`, \`challenge.py\` blob \`5747a1a26a902e3fed55b94579002261f622943b\`.
- Première contre-épreuve types/coût : \`m02/ti02-ledger-shape-challenge-20261216\`, helper blob \`77a34b1a1f45f0cace8b423603375b5a6d66b41b\`.
- Contre-épreuve résiduelle verdict : \`m02/ti02-quality-verdict-shape-residual-challenge-20261216\`, helper blob \`8769113be6d4dcf04faab7f50fbe4b5e4677ea10\`.

## Constat nouveau

Les deux correctifs scratch précédents sont séparés :
- le premier durcit le type de \`oracle_kind\` et le budget \`external_cost_eur\`, mais pas le type de \`verdict\` ;
- le second vérifie les types de \`verdict\` et \`oracle_kind\`, mais son préflight n'intègre pas le contrôle strict du budget de coût.

Le candidat composé vérifie, avant d'appeler les prédicats source dérivés :
1. le budget est un dictionnaire ;
2. \`external_cost_eur\` est exactement un \`int\` ou \`float\` (pas \`bool\`), fini et numérique ;
3. un coût numérique non nul conserve \`BLOCK_NONZERO_EXTERNAL_COST\` ;
4. un coût absent, booléen, textuel ou non fini retourne \`UNKNOWN_BUDGET_CAP\` ;
5. \`quality\` est un dictionnaire et \`verdict\` et \`oracle_kind\` sont des chaînes avant toute appartenance à un ensemble ;
6. les chaînes hors vocabulaire retournent \`UNKNOWN_INDEPENDENT_QUALITY_ORACLE\`.

Le préflight est appliqué aux deux runs (baseline et candidate) avant l'appel du prédicat source. Il ne modifie aucun seuil, estimand ou critère du mandat.

## Test prévu et test réellement exécuté

Commande réellement exécutée : \`python3 -I -B challenge.py\`.  
Environnement : CPython 3.13.5 ; Linux 6.18.64 x86_64.  
Résultat : exit 0 ; **20/20 tests PASS**.

Cas couverts :
- paire nominale et valeurs numériques zéro conservées ;
- contre-exemple source : \`False == 0.0\` permet au prédicat source de produire PASS ; le préflight composé retourne UNKNOWN ;
- booléens true/false, coût absent, texte, NaN, infini ;
- coût numérique positif/négatif conserve le BLOCK ;
- verdict/oracle_kind non hashables (liste/dictionnaire) : TypeError source, UNKNOWN composé ;
- chaînes inconnues, toutes les valeurs nominales de verdict/oracle ;
- contrôles effectués sur baseline et candidate ; forme de paire invalide.

Artefacts :
- \`challenge.py\` : 8 384 octets ; SHA-256 \`af0669981029a48e8dd508f09a07c6856767d012a8c83986300095933488fd6d\` ; Git blob \`2a46bc6b5e02643d4c547b8aef65751cb0abf2f4\`.
- \`run.log\` : 2 667 octets ; SHA-256 \`ec65a312d6ab0926900689a0c223e2a18e09ca71b2cd97a2d7c0994e47c51213\` ; Git blob \`ecf5ac6e6cedda23d4829ffa37d9494e7ff7be42\`.

Le script exerce les deux fragments de prédicats source pertinents et le wrapper scratch ; il ne charge ni n'exécute byte-identiquement le module TI02 complet. Une erreur de warmup du composant spreadsheet de l'environnement Python est apparue sur stderr au démarrage ; le processus du script a néanmoins retourné exit 0 et le rapport de tests stdout est 20/20. Cette erreur d'environnement n'est pas comptée comme un résultat de test.

## Décision, limites et prochaine action

Candidat evidence-only uniquement. Aucun correctif appliqué à la source TI02, aucune intégration, adoption, revue distincte, APPROVE, merge ou PR revendiqué. UNKNOWN sur un ledger réel et sur toute valeur de méthode.

Aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, coût réel, corpus final/holdout, Oracle, Quant, projet réel, permission, service, seuil, activation ou C2 exercé. C2 reste **STOP / NON_EXECUTED**.

Décision : \`PARK_SOURCE_INTEGRATION_PENDING_DISTINCT_REVIEW\`. Prochaine action précise : revue indépendante du candidat composé ; toute intégration ultérieure devra rester distincte de la qualification réelle, qui requiert admission et traces backend fiables. Aucun lancement n'est autorisé par ce reçu.
