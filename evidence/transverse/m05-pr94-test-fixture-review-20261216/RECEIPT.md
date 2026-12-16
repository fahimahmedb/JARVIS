# Transverse — revue technique ciblée du diff de témoins M05 / PR94

Date : 2026-12-16  
Verdict : `PASS_SCOPE_TEST_WITNESS_DIFF_STATIC` / `NO_CHANGE_REQUIRED_FOR_CURRENT_DIFF` / `PARK_FORMAL_INDEPENDENT_REVIEW`

## Sujet exact et identité

- PR94 : https://github.com/fahimahmedb/JARVIS/pull/94 — OPEN / DRAFT, HEAD `a3ad687f4aa13044a0423ad173d0680d9429dc24`, base `cd93b92726967176acaf8b21e164db1eb5bcfa2e`.
- Diff test-only examiné : commit `57444148e919ea0986ab1c29e8a028b7d867da3c`, branche `dev/m05-pr94-fixture-reconciliation-a5398d3`, parent exact PR94 HEAD. Comparaison GitHub : 1 commit ahead, 0 behind, exactement quatre fichiers.
- HEAD main courant au moment du reçu : `95fd80f21344ae825bf3ede04762ec0ef7a67ac0`.
- Parseur candidat inchangé : `m05-consultation-summary.ts`, blob `52728b0d74aa43760636970346a125f04741cfd2`.
- Producteur M04 courant revalidé sur le HEAD main : `hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b`, `memory.py` blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`, `core.py` blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.

## Quatre fichiers du diff

- `bounds.test.mjs` blob `b840dc7fdebe55701573cdd39e7e3f4a13be1cd9`
- `producer-contract.test.mjs` blob `7f995e97f8d8f15df0691c23920d69a1313d2b94`
- `summary.test.mjs` blob `310777c880910b1055ef4bd0b697ba6322f418db`
- `synthetic-projection.mjs` blob `49f92a1985ca8597fc2d7e700c7f20ee80d1be74`

Le diff ne modifie ni le parseur, ni le producteur M04, ni le runtime. Les témoins positifs auparavant fabriqués avec des offsets arbitraires sont remplacés par des projections synthétiques calculées depuis un texte UTF-8 concret. Les assertions négatives de bornes restent présentes.

## Challenge technique effectué

Comparaison statique du helper avec les sources M04 exactes :

- Découpe en pages de 16 384 octets avec recul maximal sur continuation UTF-8 : même règle que `pinned_document_from_bytes`.
- Recherche littérale, une première occurrence par ligne LF, sélection des trois dernières lignes, fenêtre de 60 caractères avant le hit et extrait maximal de 240 points de code : mêmes sémantiques que `document_matches`.
- Calcul des offsets UTF-8, SHA-256, Git blob SHA-1 et pages recouvertes : cohérents avec les structures produites par M04 pour des chaînes Unicode bien formées.
- Conversion de l'index UTF-16 de `String.indexOf` en colonne de points de code par `Array.from(line.slice(0, at)).length` : correcte lorsque le texte source est bien formé, comme l'exige la source UTF-8 M04.

Couverture visible dans le diff : quatre recherches distinctes contre cinq refusées ; trois lignes correspondantes contre quatre affichées refusées ; requête de 128 points contre 129 ; extrait de 240 points traversant deux pages, témoin Unicode et extrait de 241 refusé ; omissions et littéraux hostiles. Aucun relâchement du parseur ni suppression d'une assertion négative n'est introduit par ce commit.

## Contre-exemples et limites

1. **Entrée source JS mal formée** : le helper ne rejette pas explicitement une chaîne contenant un surrogate isolé. `Buffer.from(source, 'utf8')` le remplace, alors que le parcours de la chaîne originale continue. Un tel appel pourrait donc fabriquer un témoin non représentable comme texte UTF-8 M04. Aucun des cas de ce diff n'utilise une source mal formée ; M04 ne peut pas produire une telle source après validation UTF-8. Limite de robustesse future du helper, non bloquante pour ce diff : `PARK`, pas de patch demandé.
2. **Préfixe masqué** : un extrait qui commence 60 caractères avant le hit ne permet pas, à lui seul, de prouver l'absence d'une occurrence antérieure hors extrait. Le parseur indique déjà qu'il s'agit d'une validation structurelle de présentation, pas d'une authentification de la source ; couverture modèle `EXCERPTS_ONLY`. Ce n'est pas une nouvelle défaillance du diff test-only et aucune garantie d'authenticité n'est revendiquée.

## Exécution et niveau de preuve

- Revue de diff, identités GitHub et comparaison statique réellement effectuées dans ce lot.
- **Aucun test Node/TypeScript n'a été exécuté par ce rôle dans cette session.**
- Les résultats antérieurs du titulaire M05 sont réutilisés sans rejeu : commentaire #7754486732 rapporte 63/63 tests sur le module exact et commentaire #7754505466 rapporte 10/10 comparaisons de témoins synthétiques. Ce sont des preuves rapportées par le titulaire, pas une exécution indépendante de ce rôle.
- Le mandat canonique interdit d'inventer une revue indépendante formelle. Ce reçu est un challenge technique ciblé par le rôle Transverse, pas une approbation GitHub indépendante ni une approbation OWNER.

## Décision et suite

`NO_CHANGE_REQUIRED_FOR_CURRENT_DIFF` : le remplacement des témoins arbitraires par un générateur calé sur les sources M04 est cohérent pour les entrées UTF-8 bien formées couvertes. Garder PR94 OPEN/DRAFT ; aucune fusion, rebase, intégration ou promotion n'est justifiée par cette seule revue. La base PR94 reste `cd93b927...`, distincte du main courant `95fd80f...`; toute réconciliation et requalification de base reste au titulaire M05. Le titulaire M05 décide seul de l'incorporation du diff test-only.

Aucun code M04/M05 produit, ETAT.md, mandat, permission, service, runtime, Oracle, Quant-Trade, projet réel, coût, STOP ou activation n'a été modifié.
