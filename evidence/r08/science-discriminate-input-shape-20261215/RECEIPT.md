# R08 — Astra II science.discriminate : garde de forme d'entrée

Date : 15 décembre 2026
Verdict : PASS_SCOPE_R08_SCIENCE_DISCRIMINATE_INPUT_SHAPE_GUARD_DEV_ONLY
Adoption : PARK_ADOPTION_PENDING_M02_REVIEW_AND_SOURCE_INTEGRATION

## Objet

Corriger le point d'entrée mal formé relevé par M06 sur `astra2.science.discriminate`, sans modifier le sélecteur, les hypothèses, les partitions, la frontière de Pareto ou les règles d'autorisation.

Ce lot prolonge le candidat R08 déjà revu par M06. Il ne rejoue ni le témoin oracle de 2 500 scénarios ni le benchmark R09. Il ne modifie aucun fichier source sur la branche de recherche Astra, aucun consommateur, `main`, ETAT, PR23, modèle, runtime, Oracle, Quant, projet réel, permission, coût ou activation.

## Sources primaires

- Canon de départ : `main` `914ed5aa914c1c3f85d87f5ec6999484d49f43f7`.
- Snapshot de recherche Astra III : `research/astra-intelligence-phase3` @ `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- Source : `research/astra-intelligence/phase2/astra2/science.py`, Git blob `71a281f1179d338ce9fe873266b0b865b94824fa`, SHA-256 complet `49dbd7d9693cfe2391c8e0d9d0e130ae692703b806ebbd14f32afa496899ebed`. Le SHA Git blob a été recalculé sur le contenu reçu et correspond exactement au blob épinglé.
- Tests source existants : `research/astra-intelligence/phase2/tests/test_science.py`, blob `4c02a6fdab963d40f4192c361396cff6ae5bfdaa`.
- Helpers : `research/astra-intelligence/phase2/astra2/strategy.py`, blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.
- Challenge M06 : commentaire #7739979470, reçu `dd5463688bf4975f87a49a66942ea548ea2d3c95`.
- Caractérisation R09 réutilisée sans rejeu : commentaire #7740626145, candidat distinct et toujours DEV-only.

## Défaut reproduit

Le code original lit `next(iter(models.values())).keys()` avant de valider la forme de chaque modèle. `models={"M1": None}` provoque donc `AttributeError: 'NoneType' object has no attribute 'keys'`, plutôt qu'un refus contrôlé par `require`.

## Correction candidate minimale

Insérer immédiatement avant cet accès :

```python
require(all(type(m) is dict for m in models.values()))
```

Le contrôle est cohérent avec le contrat existant : `models` est déjà un `dict` exact, et `predict` exige aussi un `dict` exact pour chaque modèle. Il ne change pas les données ni le domaine bien formé.

Le patch ajoute également `test_science_input_shape.py` avec cinq tests : valeur `None` en première position, valeur `None` après un modèle valide, liste, sous-classe de `dict`, et contrôle valide qui conserve `execution_authorized=False`.

## Vérifications réellement exécutées

Environnement : CPython 3.13.5, Linux x86_64.
Commande : `python3 -I -B -S witness.py`, après décodage de l'archive `witness.py.gz.b64`.

- Baseline : le cas `{"M1": None}` reproduit exactement l'AttributeError.
- Suite existante reproduite depuis le fichier de tests épinglé : 4/4 PASS.
- Candidat corrigé : suite existante + 5 régressions : 9/9 PASS.
- Le contrôle valide conserve les deux modèles compatibles, le design `probe` et `execution_authorized=False`.
- Le patch a passé `git apply --check` puis `git apply` dans un arbre scratch initialisé avec le contenu exact de `science.py` (blob source vérifié). Cet arbre scratch n'est ni la branche source Astra ni une intégration.

Limite : les helpers de stratégie sont chargés sous forme de fragments isolés ; le graphe d'import complet du package Astra et son consommateur natif ne sont pas exécutés. Le résultat qualifie le garde d'entrée, pas l'intégration ni l'usage réel.

## Challenge et décision

Le garde est volontairement strict (`type(m) is dict`). C'est cohérent avec le contrat de `predict`, mais M02 doit confirmer qu'aucun consommateur admissible n'envoie volontairement un mapping non-`dict`. Si M02 confirme ce contrat, la correction peut être intégrée par le titulaire de la source ; sinon, adapter le type accepté et les tests sans relâcher les autres validations.

La revue M06 est déjà acquise pour le domaine bien formé ; la revue M02 n'est pas observée. Le candidat R09 de réutilisation call-local de l'ordre topologique reste PARK jusqu'à cette revue et à l'intégration du garde. R08 ne s'auto-approuve pas.

## Artefacts publiés sur la branche support

Branche : `support/r08-science-discriminate-input-shape-20261215`.
Le témoin est archivé en gzip puis base64 pour conserver un blob texte lisible côté GitHub. Reconstitution :
`base64 -d witness.py.gz.b64 | gzip -d > witness.py`.

- `witness.py.gz.b64` — blob `34d8f814ce88ce076e5e2fa48b8c352a402ca8b7`; SHA-256 du témoin décodé `fe8ace013a9e05aefad4bc93a61f6b5de639e176d95e8be5274a64239fe82746`.
- `terminal.log` — blob `10e2c6a96803ac2a9a86de6d830c8384bf35f714`; SHA-256 `3bc66e981aaf61217147f9ce08d4e041eb8fed6a5ae8a5db215a4696b8dee71b`.
- `candidate.patch` — blob `220604f277f6cac1cae688257813daa7ed70a891`; SHA-256 `2ffd23fde3c6acbb0b83bee168c8c52ce628056d594670e69beb6e65f2144f23`.
- `test_science_input_shape.py` — blob `998177bdea81b9394afc038e593149516a89c6bc`; SHA-256 `18c1c2188419afa9c3e580d520131a2c757807f3a27b59448169074a1929e24e`.
- `SHA256SUMS` — blob `c43dea1f1777fef0120a3b38fc5ade75791446f7`.

Aucun changement de code source Astra n'a été poussé. Le patch reste un candidat destiné à la revue du titulaire M02.


## Reconciliation with pre-existing R08 science oracle (15 Dec 2026)

The branch `support/r08-science-discriminate-oracle-20261215` already qualifies the same `science.predict/discriminate` source against a finite-assignment oracle (57,694 prediction comparisons and 2,500 selector comparisons). This branch is **supplementary input-shape and provenance evidence**, not a new independent science experiment or a new selector qualification. M02's input contract verdict remains NO_CHANGE_REQUIRED; V3 only closes the runner-helper provenance and manifest-path defects. Source integration/adoption remains PARK with the source owner and M02/M06 review. No further parallel science-discriminate experiment is justified.
