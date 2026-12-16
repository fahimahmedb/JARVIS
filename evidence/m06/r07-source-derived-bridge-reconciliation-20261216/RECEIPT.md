# M06 — réconciliation du pont R07 après correction du contrat binder

Date : 2026-12-16

**Verdict :** `PASS_SCOPE_M06_R07_BINDER_SIGNATURE_CORRECTION_CONSUMED` / `SUPERSEDE_M06_SOURCE_DERIVED_CALLBACK_MISMATCH_FOR_THIS_SEAM` / `BLOCK_FULL_CHECKOUT_REGRESSION` / `PARK_FULL_PACKAGE_AND_TRUSTED_M03_ORIGIN`.

## Objet et anti-doublon

Revue consommateur M06, statique et evidence-only. Elle corrige une contradiction entre deux reçus M06 déjà existants ; aucun témoin n'est rejoué par M06 et aucun code produit, candidat M04 ou skill actif n'est modifié.

## Objets primaires exacts

- Binder JARVIS sur main : `jarvis/hermes_document.py`, blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- Contrôleur M04 candidat : branche `m04/controller-m03-project-binding-20261216` @ `5ae667f920f9b87b2d24045b61520e4eb854ec7d`, `jarvis/m04_controller.py` blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`.
- Contrôleur M04 sur main : blob `044a820bccb84ff87db9744c21e6953feddf1538` ; la candidate reste non intégrée.
- Ancien reçu R07 source-derived : branche `support/r07-m03-m04-m06-source-derived-bridge-20261216` @ `ccfe5f1e522f6e851546dd4545e2f1a81f74807f`, reçu blob `e9295ad70b44cb61ad01be7edb3114c958ffb74d`.
- Correctif R07 : branche `support/r07-m03-m04-m06-binder-signature-correction-20261216` @ `de22db9053a4e42748c3603a2c392eb21fe7329c`, reçu blob `0334833ad1f1db90b27a5418f6491e7163a54c29`, patch blob `21bde28b5fba713034dcff709ff0bdf37c77d5e2`, terminal blob `dc1f76452ac6ff68651fa8e1501ef18bb82bc569`.
- Revue M06 antérieure du pont source-derived : branche `m06/r07-source-derived-bridge-consumer-review-20261216` @ `3d01d59aa861b46cd184888649733536bd21672a`, reçu blob `6452397c268e5695a31832d15cf038749c33cc7a`.
- Revue M06 correcte du binder/dispatch : branche `m06/r07-binder-signature-dispatch-consumer-review-20261216` @ `ba990e30997b8b2dae1f13e0a52d4e6cb04285d9`, reçu blob `137905a73e58d058d4d38713a259dcc5d58291be`.

## Constat source et challenge

Lecture des blobs exacts :

- Dans `jarvis/hermes_document.py`, le handler appelle `result_reader(grant,args)` (ligne source 326).
- Dans le contrôleur M04 candidat, la callback est `def result_reader(request_grant, args)` (ligne source 53).

Les signatures correspondent. Le premier témoin R07 avait transcrit à tort `result_reader(args)`, puis utilisé `partial(controller_read,grant)` pour compenser. Cette partial pré-lie déjà le grant alors que le binder passe le grant une seconde fois : elle est donc le contrôle négatif, pas l'adaptateur nominal.

Conséquence : le reçu M06 source-derived précédent qui affirme que le raccord direct échoue et que la partial permet le nominal est supersédé pour ce seam. Son PASS ne doit pas être cité comme preuve de la composition réelle binder/callback. Le reçu M06 binder/dispatch et le correctif R07 identifient correctement le contrat.

## Test exécuté — attribution exacte

M06 n'a exécuté aucun test dans ce lot. Le terminal R07 corrigé rapporte CPython 3.13.5, scratch Python isolé, exit 0, stderr vide, aucun réseau ni credential :

- wiring direct `result_reader(grant,args)` : PASS, une lecture ;
- partial pré-liée : refusée avant lecture ;
- composition source-derived corrigée : PASS dans le seul périmètre synthétique ;
- scope M03, transport et reader synthétiques ; révocation et fermeture refusées dans le témoin.

Ce terminal n'est pas issu d'un checkout JARVIS ni d'un runtime DEV autorisé. Il ne prouve pas l'import complet Hermes/JARVIS, un GET GitHub réel, ni une admission.

## Décision et limites maintenues

Le reçu R07 corrigé remplace le faux mismatch de signature et le nominal qui dépendait de la partial. La composition corrigée est seulement source-derived, sur scope synthétique.

- `BLOCK_FULL_CHECKOUT_REGRESSION` : package Hermes, package JARVIS et suite M04 maintenue non exécutés.
- `UNKNOWN_M03_TRUSTED_ORIGIN_AND_FRESHNESS` : aucune provenance de requête de confiance ni fraîcheur M03 réelle démontrée.
- `PARK_ACTUAL_F29_BRIDGE_AND_LIVE_ROUTE_ADOPTION` : candidat M04 non fusionné, transport/reader synthétiques.
- Aucun gain F29, transfert d'expertise, qualité modèle, N4/N5 ou usage produit revendiqué.
- C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`. Aucun STOP, permission, grant, skill actif, runtime, modèle, Oracle, Quant, projet réel, coût, installation, déploiement ou activation modifié.

**Prochaine action utile :** M04 termine la régression checkout complet et obtient la revue distincte applicable ; M03 fournit séparément l'origine fiable/fraîche du scope. M06 ne reconsomme que ces nouvelles preuves exactes, sans rejouer les témoins corrigés.
