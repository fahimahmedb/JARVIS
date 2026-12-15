# M02 — raccord DEV de l'échange HTTPX et du second tour B/E

## Décision de périmètre

REUSE du parseur `m02_native_response.py` blob `8564f7df04477ea42a623f1316e2ffe04da4de4f`, du chargeur Astra et du contrat `feedback_turn`. Ce lot vérifie le lien entre requête HTTPX réellement capturée, réponse tamponnée et identité de tentative ; puis la continuité exacte d'une révision B/E sans outils.

Aucun changement du pilote C2, d'Astra suspendu, du moteur, du modèle, de l'état de tentative natif ou de l'autorité. Aucun send/retry/dispatch n'est créé par ces fonctions. Un résultat positif reste `execution_authorized=False`.

## Livraison courante

- `m02_feedback_exchange.py` corrigé : blob `e8ff5b605246fb20f3620d279cfc2e949459a6d1`, 13 653 octets.
- `test_m02_feedback_exchange.py` : blob `7311131822860b0bf3b26586fde33c39ef1450be`, 14 méthodes.
- Reçu de correction ciblée : [REVISION_REQUEST_CAPTURE_GUARD_20261215.md](REVISION_REQUEST_CAPTURE_GUARD_20261215.md).
- Reproducteurs initiaux et deux tours : [branche B/E](https://github.com/fahimahmedb/JARVIS/tree/m02/be-budget-continuation-20261215/evidence/oracle/reuse/m02-dedicated-model-20261213/native-response-adapter/be-budget-20261215).

La correction revalide l'objet `httpx.Request` de la révision au point du garde : type, méthode POST, URL et corps courant identiques à la capture. Toute mutation retourne `EXCHANGE_DRIFT`. Le caller doit invoquer ce garde au point d'envoi et envoyer le même objet sans mutation après le contrôle.

## Preuves et limites

- Le raccord historique 13/13, le garde budget initial 5/5 et la composition deux tours 5/5 proviennent de trois exécutions différentes sur des versions antérieures du candidat ; ne pas sommer ni les présenter comme une suite unique.
- Le challenge du Request live a reproduit un bypass avant patch (capture 96, Request réel 4096, ancien résultat `REVISION_BODY_MATCH`) puis refusé les mutations corps/méthode/URL après patch (3/3), avec nominal inchangé.
- Le scratch ciblé Python 3.13.5 / HTTPX 0.28.1 n'a utilisé ni réseau, ni modèle, ni dispatch.
- La suite complète du module n'a pas été exécutée après patch ; le nouveau test unitaire est versionné mais non revendiqué comme exécuté dans le checkout complet.
- L'intégration au caller natif, la consume atomique, l'autorité/STOP, l'identité authentifiée et le budget total restent non prouvés.

Aucun merge, aucun changement main/ETAT, aucun accès Oracle, aucune permission, aucun coût, aucun modèle ou activation. Revue indépendante due.