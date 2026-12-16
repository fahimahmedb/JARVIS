# M02 — revue de provenance du contrat d'échéance TI08

Date : 2026-12-16  
Statut : `PASS_SCOPE_TI08_FIXTURE_INPUT_GUARDS_13_OF_13` / `FINDING_TI08_CALLER_ASSERTED_PROVENANCE_FLAGS` / `PARK_REAL_DEADLINE_QUALIFICATION`

## Objet et périmètre

Revue source-slice indépendante du témoin TI08 existant. But : déterminer si les entrées de confiance temporelle, de fin de mission et de politique soft sont liées à des preuves indépendantes, ou seulement déclarées par l'appelant.

Lot limité à une fixture synthétique et à ses entrées. Aucun changement de seuil, politique, code produit, comparateur M03, runtime, modèle, permission ou ressource. C2 demeure `STOP / NON_EXECUTED`.

## Identités exactes

- Base `main` vérifiée avant création de cette branche : `f9a792a5ac00c070567f9a5b0931697c4ddd90b5`.
- Branche source de la fixture : `m02/ti08-deadline-contract-fixture-20261216`, HEAD déclaré par son reçu `2e60fe77a2b67d5dc7b495aae8cc15301e893ec5`.
- Source exacte `ti08_deadline_contract.py` : blob `5715b61ab2f608c59db0961d247ef4b2e2e47dec`, SHA-256 `028e51c76861a84392566e91c8da47f1be419b95c3ff055d3e04a44687753ee1`.
- Reçu de fixture : blob `37ddabd6a2066a114834e1f2a5a02c289fcee33d`.
- Challenge consommateur M03 T11 : reçu blob `a0c95fca3b6dc032b045c5dde2447eefa5d742bd`, témoin blob `a24728c419e7070f6c0207279f939b0cf73715b6`, challenge blob `176b8c66a8928b8d88c60183fce268b7a9aecee2`, terminal blob `c34f65d5814c4801fce44157272ced7eb298783e`.

## Constat source

La signature est :

`(deadline_kind, deadline_at, finished_at, *, clock_trusted, finish_verified, soft_penalty_preregistered=False)`

- La source vérifie strictement `clock_trusted is True` et `finish_verified is True`. Les valeurs non booléennes comme `1` sont rejetées en `UNKNOWN`.
- Les timestamps acceptés sont des `int` exacts ou des `float` finis ; booléens, NaN et infini sont rejetés.
- La docstring précise que les booléens sont des entrées de fixture et non des attestations authentifiées.
- Aucun identifiant de mission/run, référence d'attestation d'horloge, reçu terminal, identité/domaine d'horloge, référence/version de politique n'est accepté par la fonction.
- `soft_penalty_preregistered` est également un booléen nu ; aucune référence à une règle préenregistrée n'est liée à ce paramètre.

**Contre-exemples confirmés :**
1. `clock_trusted=True` et `finish_verified=True`, sans objet de preuve ni référence, avec fin 99 et échéance 100, produisent `PASS_DEADLINE`.
2. Pour une échéance SOFT manquée, `soft_penalty_preregistered=True` sans référence/version de politique produit `SOFT_MISS_PRE_REGISTERED_PENALTY`.

Ces résultats ne constituent pas un défaut du témoin dans son périmètre déclaré : ils confirment qu'il formalise la sémantique de la fixture, mais ne vérifie pas l'authenticité des preuves.

## Exécution réellement effectuée

Environnement : CPython 3.13.5, Linux 6.18.64 x86_64, bibliothèque standard uniquement, scratch local sans réseau.

Commande : `python3 -I -S -B challenge.py`.

- Le snapshot source a été comparé au blob Git et au SHA-256 attendus avant import.
- 13 assertions source-slice exécutées, exit 0 : dix contrôles de comportement/entrées et trois constats de provenance.
- Les huit tests originaux de la fixture (8/8) sont réutilisés depuis le terminal existant, non rejoués dans ce lot.
- Script challenge : Git blob `c46553bb0b1199fab7c2c0037e8aa8378361d8ea`, SHA-256 `57b7ac98e8e8afb6d34619144143a8ad9c3bc505cc2af2864af2b9f82fe37d9c`.
- Terminal : Git blob `67baf6a6dceefbe077d771c3a4226253e5c59a4f`, SHA-256 `f4aae5b17a728648a97d4fae7923afb562614531260ab77e44d1b5bee2622c3b`.

## Challenge contradictoire et décision

Le garde de type est correct pour les entrées explicitement fausses/malformées, mais une valeur `True` déclarée par l'appelant n'est pas une preuve. De même, le booléen de pénalité ne prouve pas l'existence ni la version d'une politique préenregistrée. Des timestamps numériques sans domaine d'horloge ni identité de mission/run ne permettent pas de détecter une preuve réutilisée ou deux horloges incompatibles.

**Verdict :** `PASS_SCOPE_TI08_FIXTURE_INPUT_GUARDS_13_OF_13` / `FINDING_TI08_CALLER_ASSERTED_PROVENANCE_FLAGS` / `PARK_REAL_DEADLINE_QUALIFICATION`.

**Correction minimale requise avant tout raccord réel :** remplacer les booléens nus par des références vérifiables, liées au même `mission_id`, `run_id` et `policy_version` :
- attestation d'horloge avec source, domaine temporel, instant d'observation et incertitude/âge ;
- reçu de fin terminal avec identité de mission/run, timestamp et hash de preuve ;
- référence de politique pour toute pénalité soft.

Un consommateur de confiance vérifie ces références et conserve `UNKNOWN` en cas d'absence, de mismatch ou de provenance non démontrée. Cette recommandation ne change pas la politique d'échéance et n'autorise pas une intégration dans le comparateur M03.

## Limites

- Aucune horloge réelle, source NTP, dérive, monotonicité, latence de collecte, terminal de mission ou politique OWNER n'a été vérifié.
- Aucun test M03 T11, test original TI08, modèle, Hermes, Qwen, runtime, Oracle ou Quant n'a été rejoué/exécuté.
- Aucun code produit, seuil, politique, permission, service, STOP, coût, intégration ou activation modifié.
- C2 reste `STOP / NON_EXECUTED`. Le lot est evidence-only et non promu.
