# M05 DEV — challenge ciblé du parseur de projection M04

<em>État corrigé après réconciliation avec le HEAD main actuel.</em>

## Décision de réconciliation

`PARK_DUPLICATE_EVIDENCE_NOT_FOR_INTEGRATION`.

Le test ciblé ci-dessous a bien été exécuté dans cette session, mais le dernier `ETAT.md` main, blob `7b01460a515d4cf6da32fde052c851901b095354`, au HEAD `e39d028587001fe3d127dddc77b7f9c504c0f224`, consigne déjà le challenge comportemental 34/34 et un cross-check 10/10 sur le même parseur et la même fixture M05. Le périmètre est donc redondant pour la progression du projet. Ce reçu et sa branche ne doivent pas être intégrés, promus ni comptés comme un nouveau jalon. Aucun changement de `main` ou d'`ETAT.md` n'a été effectué par ce lot.

## Résultat de l'exécution locale (conservé à titre de trace)

Le parseur M05 a passé dix cas ciblés sur ses limites de projection, ses coupes de segments et la cohérence inter-requêtes. Aucun défaut nouveau n'a été observé ; aucune modification du parseur n'est justifiée.

- Runtime : Node.js `v22.16.0`.
- Commande : `node --experimental-strip-types --test m05-current-parser.challenge.test.mjs`.
- Résultat : **10/10 PASS**, exit `0`.
- Harness ciblé : `m05-current-parser.challenge.test.mjs`, SHA-256 `f75888de0e531c0bb5ddf32f087ef060a69805dd16d44dd14cb1ff256ea1da08`.
- Résumé du run : `m05-current-parser.challenge.log`, SHA-256 `5012f1c1af2364cef2bdefb99c4a9a8f5b3c9068e5a899df19e8c6c9aef9b3ea`.
- Sortie TAP complète de l'exécution locale : SHA-256 `a50059d9dca4dc590f1b62da2a28fb6cebbf3cb67ed9ab55c2edc92c8a1f8ba1` (le fichier commité est un résumé, pas la sortie TAP complète).

## Identités exactes

- Base candidate : `support/m05-projection-contract-bounds-20261215` @ `a3ad687f4aa13044a0423ad173d0680d9429dc24`.
- Parseur M05 testé, blob Git exact : `52728b0d74aa43760636970346a125f04741cfd2`.
- Fixture M04 synthétique, blob Git exact : `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.

## Portée et limites

- Le parseur et la fixture sont byte-identiques aux blobs Git épinglés ci-dessus.
- Le harness est un challenge ciblé nouvellement écrit, pas la suite React/Vitest permanente ni une qualification de l'interface.
- Aucun changement de code produit, de M04, transport, authentification, session, runtime, renderer, navigateur, Safari, simulateur ou iPhone physique.
- Aucun service, projet réel, hôte, accès, permission, workflow, déploiement, activation, coût, STOP, Quant-Trade ou état Oracle touché.
- PR #94 reste OPEN/DRAFT et non revue. C01/C10 restent PARTIAL ; l'admission mobile et le handoff renderer restent BLOCK ; F21/F22 restent PARK.
- Ce PASS est strictement un test DEV source-only. Il ne prouve ni l'intégration, ni l'activation, ni la qualification native ou E2E.

## Prochaine action

Ne pas poursuivre ce sous-lot : il est PARK comme redondant. Reprendre uniquement un lot M05 indépendant lorsque le chemin de build autorisé, le handoff renderer/fixture et l'admission de l'environnement mobile sont réellement disponibles. Ne pas rejouer le staging ni les tests déjà consignés.
