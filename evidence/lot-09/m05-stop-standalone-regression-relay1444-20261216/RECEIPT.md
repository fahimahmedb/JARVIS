# M05 — non-régression du candidat autonome exact

Parent testé : b2039b4e19e721db2b731bdd4094edb9c03ba7eb. Candidat autonome révisé, distinct du blob composé avec quarantaine. But : éviter de transférer abusivement le 7/7 de composition à l'artefact autonome. Pas de modification produit.

Pins dans l'ordre d'injection du runner :
- jarvis/dashboard.py 17452c1317ae8a6bb8e8a9818a4d22c94e33a84f
- tests/test_dashboard_freshness.py b62efedc4d47b6a9fb72ed39ab46a92847bb73dc
- tests/test_dashboard_rg04.py 09583f21dd8ca07318035bdd6901bfc6b0223c95
- tests/test_dashboard_temporal.py bc18dcd98112a47e7cb8e3624445defa15c0434b
- tests/test_dashboard_stop_scope.py be4f9f59b5f44752aa8d796d6540545d7379c7e1

Exécution MacBook-Air.lan CPython 3.13.7 PID 21040 terminé. Chaque source Git rehashée avant compilation en mémoire. runner.py reçoit la liste records (path, sha, content), avec le contenu exact à ce parent ; python3 -I -B -c. Store/Workspace factices bloquants, sauf mocks explicitement prévus par RG04. Aucun serveur démarré, aucune écriture de projet, aucun navigateur, aucune recette iPhone. terminal.log transcrit la sortie du connecteur (hors décoration de statut).

Résultat 20 méthodes sur 20 OK, dont 18 maintenues historiques et 2 STOP scope ; marqueur PASS_EXIT_0 observé, processus terminé ; code retour numérique non exposé. Ce n'est pas la suite complète du dépôt. Les deux méthodes STOP recouvrent le lot antérieur, et les 7 méthodes de composition restent distinctes par artefact : aucun cumul artificiel. NO_CHANGE_REQUIRED pour ce périmètre. Adoption/PARK : revue indépendante puis sélection et recette native sous admission existante, sans ouverture de droits ni levée de STOP.
