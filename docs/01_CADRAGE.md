# JARVIS — cadrage v0.1
Date : 2026-12-12. OWNER : utilisateur. Périmètre : pilote local isolé, sans installation ni accès externe en écriture.
Objectif : démontrer une unité minimale de travail autonome utile, vérifiée, reprise et supervisable, indépendamment du chat.
Contraintes : budget logiciel/API/hébergement additionnel 0 € ; aucune clé API, aucun ordre financier, candidature, publication, accès aux dépôts réels ou modification Oracle. Aucun téléchargement de modèle. Aucune exposition réseau.
Existant vérifié : Quant-Trade code/canonical, blobs github_state.py ec541265e43211babec183a097b9e27f57fea22c (CAS Git), oracle_worker.py 9588b89cf1b744711c364b420c536fcbdb371a77 (bail/génération), model_backend.py c3f0d8f7871515cb57c0f170128df1223a64aeb0 (abstraction). Canari Oracle historique c5c86ea780330c6eea8c360dbe15fab816b33b2b. Réutiliser les principes, sans importer le contrôleur financier ni écrire dans Quant-Trade.
Mac réellement inspecté : Intel i5, 8 Gio, espace limité ; Python 3.13.7, SQLite 3.50.4. Oracle 2 OCPU/12 Go historiques, état actuel inconnu. SSH direct précédemment bloqué : ne pas contourner.
Décisions : Python standard + SQLite journal DELETE (WAL non retenu sur version non qualifiée) ; Git local ; un worker IA futur, aucun modèle dans ce lot ; interfaces et réseau reportés. Aucun service permanent installé.
Livrable : dossier versionné local, documentation séquencée, pilote exécutable et résultats vérifiables. GO de construction du pilote, pas GO production. Deuxième recherche en attente : choix réversibles.
Critères d'arrêt : risque de toucher un projet réel, dépense, manque disque, impossibilité de produire une preuve, ou objectif du lot atteint.
