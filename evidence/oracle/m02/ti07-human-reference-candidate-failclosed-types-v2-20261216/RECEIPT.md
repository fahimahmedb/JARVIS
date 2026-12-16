# M02 — candidat TI07 v2 : garde de type fail-closed

Date : 16 décembre 2026  
Statut : PASS_SCOPE_TI07_FAIL_CLOSED_TYPE_GUARD_CANDIDATE / PARK_ADOPTION_PENDING_DISTINCT_REVIEW_AND_REAL_REFERENCE_EVIDENCE

## Base et périmètre

- Base : candidat TI07 précédent, commit `0d8b9899a16308bdb3fe651042f6f2618592cb1f`, prédicats blob `cb840b19d6f8656ac654b4240ea089568acba37b`.
- Finding source : revue evidence-only `m02/ti07-human-reference-candidate-independent-review-20261216`, dernier commit `ddf849781edde086651be4fb323957ff773aa360`.
- Nouvelle branche de candidat séparée ; le candidat initial et la source TI07 restent inchangés. Aucun code produit, seuil, corpus final, modèle ou runtime modifié.

## Correction minimale proposée

- Valider les listes d'identifiants (type liste, cardinalité minimale, chaînes non vides et unicité) avant tout `set()`.
- Valider chaque évaluateur comme dict et chaque ID comme chaîne non vide avant le test d'unicité.
- Exiger un registre auteur non vide et typé ; si absent/malformé, retourner `UNKNOWN_CANDIDATE_PROVENANCE`.
- Appliquer les mêmes préconditions au registre des évaluateurs et à l'arbitre tiers.
- Rejeter une revendication d'horizon si l'objet claim n'est pas un dict ; conserver la règle nombre strictement positif et fini.

## Vérification réellement exécutée

Environnement : CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.  
Exécution : script compilé puis exécuté dans le noyau Python isolé de cette session via `exec(compile(...))`.  
Script SHA-256 : `2d0c851ada311e4aa005c533160f7c164a5f38f6da5538ae8323c60aa9785970`.  
Journal SHA-256 : `2947bce8fd516db2a649ce76b7bd727d6c6444f95d5c864c99d7f772ed518301`.  
Résultat : 38/38 cas attendus ; les cas nominaux restent PASS ; les types malformés et registres absents/malformés retournent UNKNOWN sans exception.

## Limites

Le contrôle SHA-256 reste syntaxique : une valeur nulle de 64 caractères passe volontairement le garde structurel. Le candidat ne vérifie pas l'existence, le contenu, l'autorité ni la provenance d'un reçu de qualification réel ; il ne résout pas les alias d'identité ni ne prouve l'indépendance effective des personnes. Ces éléments restent `UNKNOWN` et doivent être fournis par un registre/validateur de confiance avant toute adoption ou qualification réelle.

Aucun évaluateur humain réel, référence senior/expert, final/holdout, modèle, Hermes, Qwen, runtime, endpoint, réseau, Oracle, Quant, projet réel, permission, service, coût, activation ou seuil n'a été utilisé ou modifié. C2 reste `STOP / NON_EXECUTED`. Aucun APPROVE formel n'est revendiqué ; revue distincte du nouveau candidat encore due.
