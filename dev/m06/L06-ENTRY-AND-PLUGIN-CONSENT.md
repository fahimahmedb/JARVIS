# L06 — autorisations distinctes à l'entrée et à la remise (revue M06)

Deux contrôles DEV ciblés, exécutés indépendamment le 17 décembre 2026 avec des profils/comptes/clefs fictifs. Ce sont deux frontières séparées, pas la preuve d'une route en service. Les sept pièces historiques n'ont pas été relues.

## Producteur : un mandat expiré ne prend plus de bail

Source exacte [M03 e811fa9](https://github.com/fahimahmedb/JARVIS/commit/e811fa9adce6c703f538b42a30f4c64c143b1c99), 26 objets Git du moteur, du lecteur et du banc reconstitués par leur empreinte dans un répertoire isolé. `python3 -B -m unittest -v tests.test_m03_authorized_documents.AuthorizedDocumentTest.test_detached_expired_document_never_claims_but_another_project_finishes` : **1/1, exit 0**.

Le producteur dépose puis sort. Avant le réveil séparé, les sources et clefs de test ne sont plus disponibles. À l'heure exacte de l'expiration signée, la demande documentaire est bloquée avant admission à l'exécution : **génération 0, zéro tentative, zéro bail, zéro reçu**. Sur la même file, la demande d'un autre projet atteint `DONE_VERIFIED` en une tentative ; elle seule a un reçu. Le moteur ne doit ni consommer le mandat périmé ni figer une demande indépendante déjà admissible. La recette utilise une horloge contrôlée et ne prouve pas l'absence de toute course entre machines. Responsable si réfuté : M03 (bail), M04 seulement si un accès au lecteur est observé sans droit.

## Destinataire : chargement natif optionnel et consentement révoqué

Rejeu de [M05 2e3d54e](https://github.com/fahimahmedb/JARVIS/blob/2e3d54e39ac1b5cd77381242abed93c60c768c54/dev/m05/lease-readback/native-decision-plugin-receipt.json), neuf objets M05 vérifiés et checkout propre [Hermes 750c82](https://github.com/NousResearch/hermes-agent/commit/750c82d8c6ea29fe0d431cd71d4baef86692eb64). `python -B dev/m05/lease-readback/test_native_decision_plugin.py --hermes <checkout épinglé> --scratch <répertoire jetable>` : **exit 0, les 15 champs du JSON concordent**.

- Avant opt-in, le fichier fictif n'est pas importé ; la route répond 404. Après opt-in seul, absence de décision d'ingress : vue neutre.
- Authentification Hermes réelle dans ASGI sans listener ; client anonyme refusé. Avec compte fictif authentifié **et** décision d'ingress positive simulée, la même vue nominale vérifiée est remise sans cache.
- Après préparation d'une réponse signée, retirer l'opt-in empêche la remise et remplace les octets par le neutre. Route de nouveau absente à l'appel suivant ; SQLite inchangée.

Une importation avant opt-in, une remise anonyme ou après retrait, ou une mutation de la file réfuterait cette preuve ; M05 est le destinataire du correctif. Le test ne lance pas le serveur, ne teste pas le mode plugin hébergé `host`, et ne démontre ni l'authentification amont du véritable canal privé ni une lecture iPhone. Un profil de test ne vaut pas autorisation du service réel. Pour conclure à la livraison : paquet intégré exact sur un service admis, preuve du vrai destinataire et du vrai bord privé. Aucune mise en production ni promotion R09, F29, N4 ou N5.
