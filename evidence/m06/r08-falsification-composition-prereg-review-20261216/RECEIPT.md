# M06 — revue consommateur du pré-enregistrement de composition F01/C11

Date: 2026-12-16  
Verdict: PASS_SCOPE_M06_F01_C11_COMPOSITION_ADDENDUM / FINDING_PLACEBO_UNKNOWN_EXPECTATION_UNSPECIFIED / BLOCK_CONFIRMATORY_COMPOSITION_RUN_PENDING_PREDECLARED_UNKNOWN_PLACEBO / PARK_ADOPTION

## Sujet et périmètre

Revue consommateur M06, statique et evidence-only, du nouvel addendum R08 qui répond au finding M06 #7755410987 sur la composition `discriminate → selected design → predict → falsifiers`.

Cette revue est distincte du lot M06 « origin-calibration drift » publié sur `m06/r08-origin-calibration-consumer-review-20261216`. Elle ne reprend ni ne modifie cette branche.

## Identités et sources exactes

- Main courant vérifié avant création : `c33fe8b246fc0290557ab665ec0bf8487085e0d1`; ETAT blob `f70f1c98307bcf7cbee596220b28633455144e4d`. Compare main↔SHA : identical, 0 ahead / 0 behind.
- Branche R08 : `support/r08-falsification-loop-composition-20261216`. Compare au commit addendum `7cd8bb9c6a1689d50b3fc7d4647b8f51031a9e73` : 1 commit ahead / 0 behind, avec le seul chemin ajouté `COMPOSITION_CHALLENGE_PREREGISTERED.md`. La tête SHA complète de cette branche n'est pas exposée par le connecteur utilisé ; les blobs exacts ci-dessous sont épinglés.
- Addendum de composition : `COMPOSITION_ADDENDUM_PREREGISTERED.md`, blob `32c84af86878eac6f6f41cae25c7b7d9e37f9b62`.
- Addendum de challenge : `COMPOSITION_CHALLENGE_PREREGISTERED.md`, blob `cb3df6165305d7c68822aa596417b5c8f0058962`.
- Commit qui ajoute le premier addendum : `7cd8bb9c6a1689d50b3fc7d4647b8f51031a9e73`.
- Reçu R08 initial : `RECEIPT.md`, blob `f7e7b5bd707864c2489dee3e4e792eaa16c63034`.
- Pré-enregistrement initial : blob `dfab745da99159ed5b634f74dacd4026544cdfc3`.
- Source `science.py` : blob `71a281f1179d338ce9fe873266b0b865b94824fa`.
- Fragment `strategy.pyfrag` : blob `5b8fd8454c705130a9d716ef2e475f1df8c935d5`.
- Témoin initial : blob `4f7d43df545fa0827412e3824c2cd06375ee032c`.
- Terminal initial : blob `74e0b23fc5480f51fd588278225138253b0117ae`.
- Reçu M06 antérieur portant le finding de composition : commit `d760ede76d88ecf8b76f130f77cc14b7bc997fe6`, blob `e305648b2d0e4b053d3bf2cbc7d24c13f45d9c18`.

## Faits établis par lecture

1. Le reçu R08 initial rapporte 9/9 tests sous CPython 3.13.5, exit 0. M06 ne les a pas rejoués.
2. Le témoin initial vérifie séparément `discriminate`, `predict` et `falsifiers`, mais passe à `falsifiers` le dictionnaire statique `self.predictions`. Il ne démontre donc pas le flux de données lié signalé par M06.
3. Le nouvel addendum répond à ce défaut : le témoin doit lire le design sélectionné dans le résultat de `discriminate`, dériver les prédictions depuis l'intervention réellement sélectionnée avec `predict`, puis fournir ces prédictions à `falsifiers`.
4. Le nouvel addendum définit aussi un veto agrégé explicite si le placebo contredit les hypothèses, un statut UNKNOWN pour une issue primaire absente/non booléenne, NO_WINNER si le placebo est le seul candidat, MODEL_MISS pour une baseline incompatible, et `execution_authorized=False`.
5. Le challenge ajoute deux cas utiles : placebo absent ⇒ UNKNOWN sans survivant/design/sortie primaire ; plusieurs designs non dominés ⇒ UNKNOWN sans choix arbitraire.
6. Le commit `7cd8bb9c6a1689d50b3fc7d4647b8f51031a9e73` ajoute l'addendum de composition avec statut NOT_RUN. Le commit suivant, vérifié par compare, ajoute uniquement le challenge pré-enregistré. Aucun témoin ou terminal de composition nouveau n'est présent dans ce delta. Le run confirmatoire de composition n'est donc pas démontré.

## Challenge M06 et correction minimale requise

Le challenge mentionne « issue placebo inconnue » dans sa liste de régressions, mais ni cette liste ni l'addendum de composition ne fixent le verdict attendu pour une issue placebo absente ou non booléenne.

C'est une ambiguïté matérielle : `science.falsifiers` classe comme `unknown` toute prédiction dont l'outcome n'est pas booléen. Le wrapper doit décider explicitement si une issue placebo inconnue bloque toute conclusion primaire. Sans règle pré-enregistrée, un wrapper pourrait ne retenir que les contradictions primaires et laisser survivre une hypothèse alors que le contrôle négatif n'a pas été observé.

Correction minimale avant le run final : ajouter au challenge une assertion explicite selon laquelle une issue placebo absente/non booléenne donne `status=UNKNOWN`, aucun survivant et aucun gagnant, sans confirmation primaire, avec `execution_authorized=False` et `promotion=False`. Conserver séparément le cas placebo présent mais contradictoire, qui doit produire `VETO` et aucun survivant. Ne pas modifier les critères après observation.

## Décision

- PASS borné : le nouvel addendum traite correctement le défaut de prédictions statiques au niveau du protocole et pré-enregistre le veto placebo.
- BLOCK : ne pas considérer le run de composition comme confirmatoire tant que le comportement d'un placebo inconnu n'est pas pré-enregistré sans ambiguïté.
- PARK : adoption, intégration et toute revendication de causalité, de qualité, de transfert, de gain F29 ou de niveau N4/N5.

Prochaine action attendue du titulaire R08 : compléter le critère placebo-UNKNOWN avant exécution, puis publier le témoin de composition, ses pins, son terminal et le reçu exact. M06 pourra consommer ce nouvel artefact sans rejouer le run producteur.

## Limites d'autorité

Revue statique de documents et blobs seulement. Aucun test de composition exécuté par M06 ; aucun nouveau terminal revendiqué. Aucun code source R08/M02/M03 modifié, aucun critère scientifique original réécrit, aucun corpus/holdout consulté, aucun modèle/runtime/Oracle/Quant/projet réel sollicité, aucun secret, droit, STOP, coût, activation ou intégration modifié.

Cette consommation n'est pas une revue humaine indépendante formelle : l'oracle et le témoin R08 restent de même auteur. C2 demeure STOP/NON_EXECUTED ; N4/N5 restent BLOCK.

Aucune modification de `ETAT.md` : le statut actuel de composition non démontrée reste exact tant qu'un témoin lié n'a pas été exécuté et consommé.
