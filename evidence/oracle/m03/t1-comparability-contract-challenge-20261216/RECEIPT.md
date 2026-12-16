# M03 S01/T1 — challenge de comparabilité D/F/A

**Verdict :** `PASS_SCOPE_M03_T1_SOURCE_CONSISTENCY_CHECK` / `FINDING_T1_DFA_COMPARABILITY_FIELDS_NOT_EXPLICIT` / `PARK_T1_QA_FREEZE`

## Portée

Contrôle statique documentaire du contrat de comparabilité de la préparation T1. Ce reçu n'est ni une revue QA indépendante, ni un gel de critères, ni une campagne D/F/A, ni un test du scheduler ou du runtime. Aucun seuil, corpus, holdout, droit ou autorisation n'est créé.

## Identités exactes

- Base `main` observée : `16f2b6135f84ae77810d4209cb387818cf267893` (16 décembre 2026, 01:59:07Z).
- `docs/oracle/m03/04_STRATEGIE_TESTS.md` : blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.
- `docs/oracle/m03/03_SFD.md` : blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- Proposition T1 : branche `support/m03-t1-qa-freeze-prep-20261216`, commit `98c8a5fd523b36537bd954d000efed133fffbff4`, `PROPOSAL.md` blob `92601ed2e039995d5230d3d3e65499ca1c14d290`.
- Sources stratégiques et SFD rechargées sur le HEAD courant : blobs inchangés par rapport aux pins de la proposition.

## Contrat canonique comparé

La stratégie M03 exige, pour D/F/A : mêmes poids, runtime, outils, fixtures, enveloppe, capacité 1, contexte, seed/paramètres, budget total de tokens entrée+sortie, appels outils, CPU/temps mural et politique de preuve ; seuls le routage et sa consommation changent.

La proposition T1 indique : même état initial, tâches, événements, informations, outils, capacités, plafonds, budget, temps logique et politique de preuve ; seul le routage varie. Ses mesures nomment notamment CPU/temps logique/ressources et temps humain total.

## Contrôle statique exécuté

Comparaison directe des chaînes issues des trois blobs GitHub récupérés, sans rejeu des tests T1 :

| Champ exigé par la stratégie | Présence explicite dans la proposition |
|---|---|
| Seed/paramètres identiques ou plan de randomisation pré-enregistré | NON |
| Plafond total tokens entrée + sortie | NON — seul « budget » générique est indiqué |
| Plafond d'appels outils | NON — seul « budget » générique est indiqué |
| CPU et temps mural comparables/mesurés | PARTIEL — CPU et temps logique sont nommés, pas le temps mural |
| Politique de preuve identique | OUI |
| État initial, tâches, événements, outils et capacités identiques | OUI |
| Capacité 1 du scénario T1 | OUI dans les faits du scénario ; pas répétée dans le paragraphe D/F/A |

Résultat des assertions textuelles exécutées : les 7 champs sélectionnés dans la ligne de stratégie sont présents ; dans la proposition, seed/paramètres, budget tokens détaillé, appels outils et temps mural ne sont pas explicités. Les valeurs de tâche et la capacité 1 existent dans la description factuelle T1 ; elles ne sont donc pas comptées comme finding indépendant.

## Finding et correction minimale proposée

Le paragraphe D/F/A de la proposition ne reprend pas explicitement quatre dimensions imposées par la stratégie. Un « budget » générique ne permet pas de vérifier séparément plafond tokens et appels outils ; le temps logique n'est pas le temps mural ; l'absence de seed/paramètres ou d'un plan de randomisation laisse un facteur de variation non pré-enregistré.

Avant le gel QA, compléter uniquement le paragraphe de comparabilité et les mesures avec :
- seed et paramètres épinglés par bras lorsque le runtime le permet ; sinon blocs randomisés équilibrés et appariement par scénario, sans prétendre à des tirages identiques ;
- plafond total tokens entrée+sortie et plafond d'appels outils, enregistrés séparément ;
- CPU-seconds et temps mural, mesurés sur la mission entière selon l'enveloppe admise ;
- maintien des mêmes poids, contexte, fixtures, capacité, outils, enveloppe et politique de preuve.

Aucune modification de la proposition existante n'est faite ici. Le titulaire QA distinct doit confirmer les définitions, marges, dénominateurs et l'unité d'analyse avant observation.

## Limites et prochaine action

- Aucune exécution de code produit, de package, de scheduler, de modèle, d'Oracle ou de Quant-Trade.
- Aucun test T1 antérieur rejoué ; les reçus 22/22 du guard et 5/5 du préflight sont réutilisés comme références documentaires seulement.
- Aucun changement de MANDAT, AGENTS, SFD, stratégie, ETAT, PR, service, permission, quota, STOP, coût, installation, déploiement ou activation.
- Les lots T2 et T7 sont observés actifs dans les commentaires récents de l'issue #21 ; ce challenge T1 est disjoint. L'activité physique de l'ancien chat M03 reste UNKNOWN.
- `PARK_T1_QA_FREEZE` jusqu'à prise en compte du contrat de comparabilité complet et gel QA distinct. `BLOCK_RUNTIME_ACCESS` demeure inchangé.

**Prochaine action précise :** faire intégrer ces quatre dimensions à la préparation T1 par son titulaire, puis demander le gel par la surface QA/OWNER déjà autorisée ; ne pas lancer la campagne avant ce gel et l'admission propre au lot.


## Addendum — correction documentaire appliquée

Le titulaire M03 a appliqué la correction minimale à la proposition existante, sans toucher à la stratégie ni aux critères :

- Branche proposition : `support/m03-t1-qa-freeze-prep-20261216`.
- Commit de correction : `a9342c31eb9807fb2dea3cc62f603dccb8a48133`.
- Nouveau blob `PROPOSAL.md` : `2d0af685e75c808f4f34bed78daead2ee7c7206b`.
- Ancien blob : `92601ed2e039995d5230d3d3e65499ca1c14d290`.
- Comparaison exacte : 1 commit ahead / 0 behind par rapport au commit de préparation `98c8a5fd523b36537bd954d000efed133fffbff4` ; un seul fichier modifié, `PROPOSAL.md`, avec 3 additions / 2 suppressions.

Contrôle statique post-correction, exécuté sur le blob exact récupéré : seed/paramètres, plafond tokens entrée+sortie, plafond d'appels outils, CPU-seconds/temps mural, runtime/outils/fixtures, capacité 1, politique de preuve et stratégie de randomisation de repli sont tous explicités. Les mesures distinguent maintenant tokens, appels outils, CPU-seconds, temps mural et temps logique.

**Résultat :** `PASS_SCOPE_M03_T1_SOURCE_CONSISTENCY_CORRECTION`. Le finding documentaire est corrigé dans la préparation T1. Cela ne constitue toujours pas un gel QA, une recette, une campagne, une qualification runtime ou une admission : `PREPARATION_ONLY / NOT_FROZEN / PARK_T1_QA_FREEZE` demeure. Aucun seuil, corpus, holdout, résultat, droit ou permission n'a été ajouté. Aucun test T1 antérieur rejoué ; aucun code, modèle, Oracle, Quant, ETAT, PR, service, STOP, coût, installation, déploiement ou activation modifié par cette correction.


## Addendum 2 — plafond CPU/temps mural explicité

Le contrôle post-correction a relevé que la mesure CPU/temps mural était explicite, mais que leur plafond commun restait seulement implicite dans le mot « enveloppe ». Correction documentaire minimale appliquée :

- Commit proposition : `e6cf76587191752ffb4a98453d58d1b137f7bee0`.
- Blob final `PROPOSAL.md` : `c99236ecf527255508efa581011f80354f4a7cb3`.
- Diff : un seul fichier, une ligne modifiée ; ajout explicite de `plafond CPU/temps mural` à l'enveloppe D/F/A.

Assertions textuelles postérieures exécutées sur le blob exact : seed/paramètres, tokens entrée+sortie, appels outils, plafond CPU/temps mural, mesures CPU-seconds/temps mural, capacité 1, randomisation de repli et politique de preuve = **8/8 présents**.

Le statut reste `PREPARATION_ONLY / NOT_FROZEN / PARK_T1_QA_FREEZE`. Ce contrôle ne fixe aucun seuil, marge ou dénominateur ; QA distinct doit encore les pré-enregistrer. Aucun test T1 antérieur rejoué, aucun test scheduler/runtime, aucun changement de stratégie, SFD, ETAT, code, permission, STOP, coût, Oracle ou Quant.
