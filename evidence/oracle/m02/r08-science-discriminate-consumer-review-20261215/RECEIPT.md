# M02 — revue du contrat consommateur R08 `science.discriminate`

Date : 2026-12-15  
Verdict : `PASS_SCOPE_M02_R08_CONSUMER_CONTRACT_REVIEW` / `NO_CHANGE_REQUIRED_FOR_INPUT_TYPE_CONTRACT` / `UNKNOWN_EXACT_RUNNER_EXECUTION_PROVENANCE` / `PARK_SOURCE_INTEGRATION_AND_ADOPTION`.

## Canon et sujet exact

- JARVIS main au début de la revue : `da8ee71bb17528155e2f21024c300ca080f60068`.
- ETAT blob au début de la revue : `4343f0edff68b5e7163870fe77bde6aa0056475a`.
- Branche R08 support : `support/r08-science-discriminate-input-shape-20261215`, HEAD vérifié `876b2775618ddc5e0adcb5092f1e960509d8e025`.
- Comparaison main→support : 3 commits propres à R08 / 14 commits de retard ; les 11 chemins du diff sont tous des artefacts sous `evidence/r08/science-discriminate-input-shape-20261215/`. Aucun fichier source Astra, main, ETAT ou consommateur n'est modifié par cette branche.

## Sources exactes examinées

- Astra III snapshot annoncé par R08 : `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- `science.py` baseline, Git blob `71a281f1179d338ce9fe873266b0b865b94824fa`.
- `strategy.py` helper, Git blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.
- Tests source existants, blob `4c02a6fdab963d40f4192c361396cff6ae5bfdaa`.
- Patch candidat R08, blob `220604f277f6cac1cae688257813daa7ed70a891`.
- Nouveau test R08, blob `998177bdea81b9394afc038e593149516a89c6bc`.
- Addendum de provenance R08, blob `88e8b220d6aa16f659633594220d5e23b6d95008`.
- Runner R08 exact, blob `22980649713d4b1d764f0f729143838a13da236c`.
- Terminal R08 rapportant 5/5, blob `c171211148d97998fe88ad36353614cef7597900`.
- Manifeste SHA-256 R08, blob `9340d8c3af5775250495bb273237ffebc0b26b23`.
- Recheck M06 ultérieur : commit `9556107696b3fbcf23b9fc76d7462ccb85721bc9`, reçu blob `52e94a629575be99c11e847aba3d10d589560f01`, commentaire #7752660384.

## Revue du contrat — résultat M02

Dans le code source exact :

1. `predict(equations, intervention)` exige `type(equations) is dict`.
2. `discriminate(models, ...)` exige déjà que le conteneur externe `models` soit un `dict` exact.
3. Chaque valeur de `models` est ensuite transmise à `predict`, qui refuse déjà tout modèle qui n'est pas un `dict` exact.
4. Avant cet appel, la baseline lit `next(iter(models.values())).keys()`, puis appelle `.keys()` sur toutes les valeurs. Une valeur `None` ou un autre objet non-dictionnaire peut donc provoquer un `AttributeError` prématuré, avant le refus contrôlé de `predict`.

Le garde proposé par R08 :

```python
require(all(type(m) is dict for m in models.values()))
```

placé juste avant le premier accès `.keys()`, est cohérent avec le contrat effectif de `predict`. Il ne rejette aucune forme qui aurait été acceptée jusqu'au bout par la baseline : les sous-classes de `dict` et autres mappings étaient déjà refusés par `predict`. Il transforme seulement le plantage prématuré en `ValueError` contrôlé, via le helper `require`.

Le fichier de test versionné couvre : `None` en première position, `None` après un modèle valide, liste, sous-classe de `dict`, et entrée valide conservant `execution_authorized=False`. Le test source historique utilise également des modèles dictionnaires ordinaires. Aucun contre-exemple valide à l'exigence de type exacte n'a été identifié dans le contrat source examiné.

Décision M02 sur le contrat : `PASS_SCOPE_M02_R08_CONSUMER_CONTRACT_REVIEW` ; `NO_CHANGE_REQUIRED_FOR_INPUT_TYPE_CONTRACT`. Le garde minimal est justifié. Cette revue ne réalise pas l'intégration : R08 demeure propriétaire de sa source et de ses tests.

## Challenge de provenance — résultat distinct

Le terminal archivé rapporte 5 tests / 5 PASS et exit 0. Le fichier de test versionné et son blob sont identifiés. Cependant, le runner actuellement commité ne peut pas produire ce terminal dans son état exact :

- Le runner exact a été récupéré par GitHub et son Git blob SHA-1 recalculé en Python : `22980649713d4b1d764f0f729143838a13da236c`, correspondant au blob GitHub.
- SHA-256 recalculé en Python : `a542ceef7b280b67b425ca475f99ac10686a41813031c8baf6e13439cdd8d634`.
- Le manifeste `PROVENANCE_SHA256SUMS` attend à la place `ecaf38f3779ed31d8ed7867026cac91db36c72235a6d37fbfa300b744c739dde` pour ce runner.
- Test réellement exécuté par M02 : `ast.parse` sur les octets textuels du runner exact, après vérification de son Git blob SHA-1 et de son SHA-256.
- Résultat : `SyntaxError: unmatched ')'`, ligne 56, offset 58.

Le terminal 5/5 ne consigne pas le hash du runner. Il peut provenir d'une version antérieure valide, mais cette hypothèse n'est pas prouvée. Le résultat 5/5 reste rapporté ; son lien avec le runner actuellement commité est `UNKNOWN`. Cette anomalie n'invalide pas le contrat du garde.

L'exécution du runner R08 n'a pas été rejouée par M02. Le constat syntaxique est confirmé indépendamment et concorde avec le recheck M06 #7752660384. Le runner ne doit pas être utilisé en l'état. R08 doit corriger le runner et son manifeste, puis fournir un terminal lié aux octets exacts ou la version exacte du runner qui a produit le terminal existant.

## Limites, décisions et exclusions

- `PARK_SOURCE_INTEGRATION_AND_ADOPTION` : le patch reste un candidat ; aucun fichier source Astra n'a été modifié par M02.
- `UNKNOWN_EXACT_RUNNER_EXECUTION_PROVENANCE` : le 5/5 archivé n'est pas lié au runner exact actuellement commité.
- Le candidat R09 de réutilisation call-local ne devient pas adoptable par cette revue : l'intégration du garde dans la source propriétaire et la consommation effective par un parcours de mission admissible restent non démontrées.
- La restriction ETAT §R09 `PARK_END_TO_END_BENCHMARK` / `PARK_PERFORMANCE_MEASUREMENT` reste inchangée ; aucun nouveau benchmark, test, patch ou instrument R09 n'a été exécuté.
- C2 : statut existant `NON_EXECUTED`, aucun artefact, code, reçu ou exécution C2 inspecté. Lot masqué non consulté.
- Aucun modèle, runtime Hermes/Qwen, service, Oracle, Quant, projet réel, permission, dépense, activation ou effet partagé. Aucun accès ou droit ajouté.
- Aucun niveau N4/N5, gain F29, causalité réelle, performance mission ou qualification de production n'est revendiqué.

Prochaine action précise : R08 répare le runner/manifeste et intègre le garde ainsi que la régression dans sa branche source propriétaire ; M02 peut alors consommer les preuves exactes sans rejouer les essais. R09 reste PARK jusqu'aux prérequis ETAT existants.
