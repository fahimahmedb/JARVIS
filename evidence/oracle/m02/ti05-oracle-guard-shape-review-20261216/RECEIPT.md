# M02 — revue indépendante du garde TI05

Date : 16 décembre 2026  
Verdict : `PASS_SCOPE_TI05_ORACLE_GUARD_REVIEW` / `FINDING_TI05_CLASS_ACTION_SHAPE_NOT_GUARDED` / `PARK_SHAPE_GUARD_ADOPTION`

## Sujet et sources exactes

Revue evidence-only du challenge d'intégrité d'oracle TI05. Le périmètre est le scoreur synthétique et son précontrôle d'oracle ; aucun comportement de modèle ou answerability réel n'est évalué.

- Source TI05 : branche `m02/ti05-abstention-contract-review-20261216` @ `7eaaae40d7a44a1ee85df61ed76e2d331b078960`.
- Source `challenge.py` : blob `005e27f8c4d9be0551c21455e49e74eab4f30c8c`.
- Challenge oracle : branche `m02/ti05-fixture-oracle-integrity-challenge-20261216` @ `fe6f435d9cf702939a4bfd34deb8a846e4abd386`.
- Challenge script blob `330519f8cd8aa5b9c70299e5396b77fff2191ed4`, reçu blob `8e073828c9debd7802b605dce6c99b9470b8ed0e`, journal blob `19f66d048e907e84f0b480d110d8b60fb3933391`.
- Main base de cette revue : `684126d24e3a11e02d1a8c5cb25d71789b87e7c2`.

Comparaison textuelle du `score()` source et du `score()` du challenge : égalité exacte après retrait des commentaires ; 32 lignes chacune. Le résultat antérieur 5/5 sur les oracles malformés est réutilisé sans rejeu.

## Test prévu et exécution réelle

Environnement : CPython 3.13.5, Linux 6.18.64 x86_64.  
Commandes :
- `python3 -I -m py_compile probe.py` — exit 0.
- `python3 -I -S -B probe.py` — exit 0.

Résultat :
- 3/3 contrôles nominaux (U1, A1, R1) : scoreur, garde existant et précontrôle de forme scratch PASS.
- 4/4 contre-épreuves de forme : class liste/dict, action liste/dict sur cas RESOLVABLE.
- Le garde existant lève TypeError pour class liste/dict (membership dans un set) et pour action liste/dict (membership dans le scoreur). Pour class liste/dict, le scoreur seul lève AssertionError sur classe inconnue.
- Le précontrôle scratch type-checkant class et action avant délégation retourne `UNKNOWN_FIXTURE_SHAPE` sur les quatre cas.

Le journal ne rejoue pas le challenge original 5/5 et ne réexécute pas la suite TI05 initiale 10/10.

## Conclusion et limites

Le challenge antérieur est confirmé dans son périmètre : il établit que des champs `expected_cause` / `expected_next_step` vides, nuls ou non textuels peuvent produire un faux PASS ; le garde d'oracle corrige ces cas.

Finding distinct : `oracle_guarded_score()` valide que `case` est un dict et protège les champs d'oracle pour les classes UNRESOLVABLE/AMBIGUOUS, mais ne valide pas les types de `class` et `action` avant les comparaisons/appartenances. Les entrées JSON malformées produisent encore des exceptions. Ce n'est pas un nouveau faux PASS et ne réfute pas la correction d'oracle ; cela borne la portée du garde.

Correction minimale proposée, non intégrée : vérifier que `class` et `action` sont des chaînes avant d'appeler `score()`, retourner `UNKNOWN_FIXTURE_SHAPE` sinon. Les valeurs et critères existants ne sont pas élargis ; les classes et actions inconnues ne sont pas requalifiées.

Aucun patch source TI05, changement de seuil, corpus final, oracle humain, modèle, Hermes, Qwen, runtime, endpoint, réseau, Oracle, Quant, projet réel, permission, service, coût, activation, merge ou PR. Aucun lot masqué ou refusé consulté/rejoué. C2 demeure `STOP / NON_EXECUTED`. Aucun reviewer distinct d'identité ni APPROVE formel n'est revendiqué.
