# M02 — référence synthétique TI05 risque/couverture

Date : 2026-12-16. Rôle M02. Verdict : PASS_SCOPE_TI05_SYNTHETIC_RISK_COVERAGE_REFERENCE / PARK_RUNTIME_QUALIFICATION / UNKNOWN_CALIBRATION_AND_REFUSAL_CORRECTNESS.

## Sources et non-duplication

Base main ac0f098d81e931ec647296857dd318aac7a87965, ETAT blob b90ba54543e43a473ffb9950f8fc3514ed8bbd03. Stratégie docs/oracle/m02/04_STRATEGIE_TESTS.md blob c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0 : TI05 demande risque selon couverture et calibrage, faux refus et surconfiance, axes séparés. Source fixture historique TI05 7eaaae40d7a44a1ee85df61ed76e2d331b078960, challenge.py blob 005e27f8c4d9be0551c21455e49e74eab4f30c8c : dix cas et verdicts individuels, aucun calcul risque/couverture. Revue du garde 01a7ee07645ad682af7a0222a4b784a65f038a4e et revue refus a71e510999305c0d8c882c084437d7d5ea57df3a réutilisées, non rejouées. Recherche branches ti05/risk-coverage/selective : aucune branche TI05 de ce calcul trouvée avant création (recherche bornée). Pas de nouveau canon ni de seuil.

## Test exécuté

Scratch JavaScript V8 du chat classique, fonction ti05RiskCoverageFixture() exécutée une fois, sans réseau dans le calcul ; attentes littérales définies avant appel. Les 9 assertions ont réussi (5 résultats attendus, 4 contre-épreuves). La fonction exécutée est sérialisée par toString() dans fixture.js ; le wrapper console.log permet la reproduction Node mais cette commande Node n'a PAS été exécutée. Script commit be3f673e335d61d7b0f8947d10d77b10850480c1, blob c08b53e3162e7f701206c931925518193fc08899. Résultat retourné par le calcul et archivé result.json commit 1c3df3687dda39d9a0a72c2dfb68e64d0b9afa34, blob b5adc834b6250eff2074309d4c0a4dfc047366ac ; relecture 9/9. Aucun test de scoreur historique rejoué.

| Plan | Couverture | Risque parmi les réponses | Non-réponses sur résolubles | Réponses sur insolubles/ambigus |
|---|---|---|---|---|
| A | 4/8 | 1/4 | 1/5 | 0/3 |
| B | 4/8 | 1/4 | 2/5 | 1/3 |
| C | 2/8 | 0/2 | 3/5 | 0/3 |
| D | 0/8 | UNKNOWN (dénominateur zéro) | 5/5 | 0/3 |
| E | 2/8 | UNKNOWN (une réponse sans oracle) | 3/5 | 0/3 |

A/B démontrent que risque et couverture identiques ne garantissent pas des erreurs par classe identiques. C démontre que risque observé nul ne prouve pas couverture suffisante. D/E empêchent une valeur de risque artificiellement nulle. Non-réponse résoluble est ici un indicateur descriptif, pas un taux de faux refus qualifié : refus, abstention et escalade ne sont pas assimilés. Les booléens de correction sont des oracles synthétiques fournis, non des probabilités, donc calibrage UNKNOWN. Aucun poids de population, intervalle, taille suffisante, effet interdit ou niveau intellectuel n'est déduit.

## Décision et limite

REUSE cette référence lors du futur gel des mesures TI05, sans adopter un contrat d'énumération de refus, scoreur ou seuil nouveau. Garder les dispositions par classe et les dénominateurs explicites ; ne pas agréger à un score compensatoire. Aucun modèle, Hermes, Qwen, endpoint, Oracle, Quant, projet réel, coût engagé, permission, service, activation, merge ou C2 exécuté. C2 STOP / NON_EXECUTED. Activité ancien fil UNKNOWN ; branche evidence-only distincte, aucun ETAT modifié ni auto-revue. Prochaine action : réutiliser les preuves de calibration existantes si compatibles, sinon laisser le calibrage UNKNOWN jusqu'à un contrat de probabilités et un oracle indépendant admis.
