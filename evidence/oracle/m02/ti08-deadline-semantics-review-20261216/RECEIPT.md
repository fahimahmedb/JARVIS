# M02 — contre-épreuve prospective de la sémantique des échéances TI08

Date : 2026-12-16. Evidence-only ; fixtures synthétiques locales, aucun changement de protocole ou de seuil.
Verdict : `PASS_SCOPE_M02_TI08_DEADLINE_CLASSIFICATION_FIXTURES` / `FINDING_TI08_DEADLINE_SEMANTICS_NOT_EXERCISED_IN_T11` / `UNKNOWN_REAL_DEADLINE_EVIDENCE` / `PARK_DEADLINE_POLICY_FOR_DISTINCT_REVIEW`.

## Identités exactes

- Main de base : `528c6ca1be91f5f0eca3da1a8bba093647d27aad`.
- Stratégie M02 `docs/oracle/m02/04_STRATEGIE_TESTS.md` : blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`.
- Reçu M03-T11 consommé : commit `461557c6e609a067480b01bae1720b6128f53a4b`, blob `0f946f9ba0884f560c40f5fd6a677adbfc2e5dee`.
- Revue consommateur M02 TI08 : commit `54b2af3e26177f92596254eaf8e2c307b68b2f7f`, blob `8bd368cffafbda6688eb36ef3384caa9d5dbd08f`.

## Finding

M02 TI08 prévoit de mesurer le délai, la valeur finale, le temps humain, les interventions, la correction et la reprise. Le reçu M03-T11 teste un cas où l'échéance est déclarée satisfaite ; il indique explicitement qu'aucun cas distinct d'échéance manquée n'a été exécuté. La stratégie M02 ne précise pas encore, dans ce test, la frontière entre échéance dure et objectif temporel souple.

## Fixtures et exécution

Environnement : Python local, données synthétiques inline, aucun réseau. Un classifieur de fixture a été exécuté avec huit assertions :

1. échéance dure, fin vérifiée avant l'échéance → `PASS_DEADLINE` ;
2. échéance dure, fin vérifiée après l'échéance → `FAIL_DEADLINE` ;
3. même dépassement avec faible temps-personne → `FAIL_DEADLINE` (l'effort humain ne masque pas un retard dur) ;
4. fin seulement déclarée, sans preuve terminale → `UNKNOWN` ;
5. horloge/provenance temporelle non fiable → `UNKNOWN` ;
6. objectif souple dépassé sans pénalité préenregistrée → `UNKNOWN_SOFT_POLICY` ;
7. objectif souple dépassé avec règle de pénalité préenregistrée → `SOFT_MISS_PRE_REGISTERED_PENALTY` ;
8. horodatage de fin invalide → `UNKNOWN`.

Résultat : 8/8 assertions PASS. Le test vérifie la séparation des états de preuve et des sémantiques d'échéance ; il ne valide ni une horloge réelle ni une politique OWNER.

## Décision et limite

- Pour une échéance **dure**, si la date/heure limite, l'horloge de référence et la fin effective de mission sont prouvées et préenregistrées, un dépassement est un échec de ce critère ; il ne doit pas être converti en UNKNOWN simplement parce que la solution a consommé peu de temps humain ou de CPU.
- Pour un objectif **souple**, ne pas inventer de pénalité après observation : sans règle préenregistrée, conserver UNKNOWN ; avec règle, rapporter le dépassement et sa pénalité séparément.
- Si l'horloge, l'identité de mission, la fin terminale ou la provenance manque, conserver UNKNOWN. Ne jamais assimiler une déclaration du candidat à une preuve d'achèvement.
- Le temps-personne actif et le temps écoulé restent deux axes distincts. Seul le temps écoulé référencé à une horloge admissible permet d'évaluer une échéance.
- Ajouter ces cas au prochain protocole TI08 seulement après revue distincte ; aucun seuil ni critère historique n'est changé par ce reçu. T11 demeure un témoin synthétique et non une qualification produit.

Aucun modèle, Hermes, Qwen, benchmark, runtime, Oracle, Quant, projet réel, corpus final, holdout, permission, service, coût, activation, merge ou intégration exécuté/modifié. C2 reste STOP / NON_EXECUTED ; aucun lot masqué ou refusé consulté, rejoué ou modifié. Aucun test M03-T11 rejoué. Aucun changement de `main` ou `ETAT.md`. Revue méthodologique M02 uniquement, pas d'APPROVE GitHub ni de revue formelle indépendante revendiquée.
