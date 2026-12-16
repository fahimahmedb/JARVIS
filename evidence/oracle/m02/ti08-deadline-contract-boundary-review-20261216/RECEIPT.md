# M02 — revue de frontière et de types du contrat TI08

Date : 16 décembre 2026  
Statut : `PASS_SCOPE_M02_TI08_INPUT_TYPE_GUARDS_10_OF_10` / `FINDING_TI08_EQUALITY_BOUNDARY_POLICY_UNSPECIFIED` / `OBSERVED_TI08_REQUIRED_FLAGS_OMISSION_RAISES_TYPEERROR` / `PARK_POLICY_AND_PROVENANCE_REVIEW`

## Identités exactes et séparation auteur/reviewer

- Candidat source relu : branche `m02/ti08-deadline-contract-fixture-20261216`, HEAD `2e60fe77a2b67d5dc7b495aae8cc15301e893ec5`.
- Module source `ti08_deadline_contract.py` : Git blob `5715b61ab2f608c59db0961d247ef4b2e2e47dec`, SHA-256 `028e51c76861a84392566e91c8da47f1be419b95c3ff055d3e04a44687753ee1`.
- Reçu de l'auteur : blob `37ddabd6a2066a114834e1f2a5a02c289fcee33d` ; tests initiaux `test_ti08_deadline_contract.py` blob `dcd74cbc78fc0adcd17b20726136588e0bd9c48b` ; journal initial `run.log` blob `dae13cac6e8cc4da6d1b55c44e2e817d3982c6a4`.
- La présente branche est une revue distincte du candidat source ; aucun changement au module ni aux tests originaux.

## Revue et exécution nouvelle

Branche evidence-only créée depuis le HEAD source exact : `m02/ti08-deadline-contract-boundary-review-20261216`, HEAD `9b5e97b66ed45bcb394e2abfb6768950f2d72eae`, 4 commits ahead / 0 behind.

- `boundary_probe.py` : 694 octets ; blob `d0f4150de72a5cbc3d2709ee0a4c423dcdd2a550` ; SHA-256 `9f5d886718abda70824530cdec0fc19a95fa2d94309bc5fc4452728e2ca59fba`.
- `test_boundary_review.py` : 3 038 octets ; blob `d172654402e356673419ef0276a42c48884b2bad` ; SHA-256 `191373bebb71c11f45a9bf75c58373feefcfb3305d9bf7a556d4de717dacdfeb`.
- `compile.log` : 18 octets ; blob `474a04be55ac6c86643610025e7d35e7fbb7ddc3`.
- `run.log` : 1 894 octets ; blob `c2eaa4170d7cdb3e52a3a366e54f7d54075f3ec0` ; SHA-256 `9ae746b48a1e980e056a1b2e16e4c4309668ae0aa358391e64aead7bdf24df6d`.
- Environnement : CPython 3.13.5 ; Linux 6.18.64 x86_64 ; glibc 2.41.
- `py_compile` : exit 0. `python3 -I -S -B test_boundary_review.py` : exit 0 ; **15/15 tests PASS**.
- Deux tests vérifient que le fichier importé est au chemin attendu et que son Git blob calculé correspond au pin source exact.

## Résultats

Dix contrôles de type/provenance d'entrée sont fail-closed : chaînes `true` pour les booléens, entiers `1` utilisés comme booléens, booléens utilisés comme timestamps, NaN/Inf, type de deadline non textuel et entier `1` utilisé comme indicateur de pré-enregistrement ne donnent aucun PASS. Ils produisent `UNKNOWN` ou `UNKNOWN_SOFT_POLICY`.

Deux comportements restent à clarifier :

1. **Frontière exacte** : `finished_at == deadline_at` retourne actuellement `PASS_DEADLINE`, car le code teste `finished_at > deadline_at`. Le reçu initial ne définit que les cas avant/après, pas l'égalité. Il s'agit d'une hypothèse inclusive non qualifiée, pas d'un défaut corrigé par ce reviewer. Décision de politique OWNER requise avant adoption.
2. **Omission des flags requis** : omettre `clock_trusted` ou `finish_verified` provoque `TypeError` au binding de l'appel, plutôt qu'un statut `UNKNOWN`. Ce n'est pas un faux PASS ; l'adaptateur appelant doit fournir explicitement les deux attestations ou convertir leur absence en `UNKNOWN`.

Les flags présents restent des entrées synthétiques déclaratives : même `True`, ils ne prouvent ni l'horloge ni la fin réelle. Le reçu auteur le dit explicitement. Les 8 tests initiaux sont réutilisés comme preuve existante, pas rejoués.

## Décision et limites

`PASS_SCOPE` limité aux dix gardes de type observées et à l'identité exacte du module. `FINDING_TI08_EQUALITY_BOUNDARY_POLICY_UNSPECIFIED` et `OBSERVED_TI08_REQUIRED_FLAGS_OMISSION_RAISES_TYPEERROR` restent ouverts. `UNKNOWN` pour l'authenticité des preuves temporelles, l'horloge, la fin réelle, le fuseau, la dérive et la provenance ; `PARK_POLICY_AND_PROVENANCE_REVIEW`. Aucun changement du contrat, du consommateur M03, des seuils ou de la politique ; aucune intégration ni promotion.

Aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, Oracle, Quant, projet réel, permission, service, coût, activation, merge, PR, C2 ou lot masqué/refusé touché. C2 reste `STOP / NON_EXECUTED`.
