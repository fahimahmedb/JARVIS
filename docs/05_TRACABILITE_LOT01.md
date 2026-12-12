# Traçabilité BA — L01
Références : 02_RECUEIL_BESOINS.md, 03_SFD.md, 04_STRATEGIE_TESTS.md. Les identifiants de test ci-dessous renvoient à tests/test_core.py et tests/test_challenge.py. Résultats historiques exacts dans evidence/lot-01/. Périmètre local seulement.

| Besoin | Règle / composant | Tests | Statut |
|---|---|---|---|
| B01/B06 | séparation projets, rotation, priorité | T09, T03, T15 | PASS local |
| B02 | réservation, génération, expiration, reprise | T02/T14, heartbeat, retry limit | PASS processus ; reboot OS non testé |
| B03 | référence gelée et reçu unique ; refuse faux succès | T08, T11, T16, challenge reçu altéré | PASS déterministe |
| B04/B10 | allowlist, fixtures, aucune exécution du texte | T13, T05 | PASS applicatif ; isolation OS non démontrée |
| B05 | aucun accès réseau implémenté, quota simulé | T04 | PASS simulation ; API réelle non testée |
| B07 | intégrité, backup/restauration vers nouveau fichier | T11, T12 | PASS local ; hors hôte non testé |
| B08 | supervision | T01 | PASS réouverture état ; PWA/iPhone PARK |
| B09 | challenge, preuve, pas de tâche fictive | T08, T16 | PASS borné ; apprentissage futur |
| B02/B04 | STOP global/projet durable | T10 | PASS réouverture DB ; reboot OS non testé |

T07 modèle non exécuté. T06 absence de Mac simulée, aucune coupure réelle. T14 crash réel avant commit SQLite, pas d'effet externe. T15 identité structurée, pas de similarité sémantique libre. Recette CLI et livraison à clôturer. Aucun résultat économique ni travail réel sur les projets.
