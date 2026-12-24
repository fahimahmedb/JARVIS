# Journal M01 — transport et plateforme (24/12/2026)

Branch: dev/20261224-vultr-m01-infra ; base main f133dc777404acd6ca827fddc4e7d1a28b7bf9ef.

## Lot 1 — transport isolé
- Objectif : fournir une couche de transport exact-free Vultr, explicitement inactive en production, pour le contrat natif JARVIS, en évitant toute file/ordonnanceur concurrente.
- Source : documentation officielle [Messages](https://api.vultrinference.com/docs/reference/create-message), [alias strict](https://api.vultrinference.com/docs/workflows/claude-code), [usage](https://api.vultrinference.com/docs/reference/get-usage), [SKU](https://api.vultrinference.com/docs/models/deepseek-v4.1-flash-1214%3Afree).
- Résultat : parser de streaming strict, identité exact catalogue/response, route TLS sans proxy/redirect, état native authority début/mark/settle, réserve, usage compte rapproché, no replay, preuve prix catalogue zéro distincte du coût facturé. Outils proposés jamais exécutés par transport. Clé FD owner-private, aucun secret en argv/env/log. Enfant local borné avant egress, arrêt local distinct annulation distante.
- Tests reproductibles : `cd dev/20261224-vultr-m01-infra && python3 -B test_vultr_transport.py`; fixtures SQLite + fil synthétique/no network + vrai subprocess factice. La variante publique ne contient aucun reçu utilisateur ni donnée de compte.
- Contre-exemple corrigé : counters auxiliaires manquants, index bool SSE, cache_creation explicit null ; comparaison canonique usage, timeout mural, troncature connue distincte UNKNOWN.
- Limites : route live désactivée par défaut ; code pins ne remplacent pas staging OS immuable ; egress/secret custody/authority native doivent être qualifiés ; aucun SLA, aucune garantie facture, aucune qualification ARM ou activation. Aucun appel modèle, push main, fusion ni déploiement.

## Prochain raccord
Un seul consommateur natif détenu par son auteur. Qualification de l'interface et recette réelle exigent preuves/autorisation propres. Le paquet plateforme et SFD public expurgé suivront sur cette branche. Les preuves historiques privées restent conservées séparément.
