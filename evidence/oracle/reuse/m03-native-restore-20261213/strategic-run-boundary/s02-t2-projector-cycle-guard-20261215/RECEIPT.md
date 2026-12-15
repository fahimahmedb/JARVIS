# M03 — S02/T2 : garde de cycle du projecteur (DEV uniquement)

**Verdict :** PASS_SCOPE_M03_S02_T2_PROJECTOR_CYCLE_GUARD_DEV_ONLY · NO_PRODUCT_INTEGRATION · PRIORITY_P_B_UNKNOWN.

- Base main vérifiée avant le lot : `3ca202f508731063f6580431a487838f0d1e69df`.
- Source candidate originale : `m03_graph_projection.py`, Git blob `839c9cec298bece06bfb1636105ae2ca9c245239`.
- Baseline RED : le graphe cyclique P↔A2 était exposé avec `DEV_GRAPH_ONLY`.
- Correction minimale : `graphlib.TopologicalSorter(graph).prepare()`; un cycle déclenche le chemin d'exception existant et renvoie `UNKNOWN` sans exposer le graphe.
- Candidat corrigé : Git blob `adfa4f55d3c0f6719b3eb3314df90ff01875b46c`, SHA256 `b8505112bebdf07af266f751d6d36a2408369a8fd2b6ad2f43ad8348d9b79aa8`.
- Test exécuté : Python 3.13.5, SQLite 3.46.1, `python -I -S -B test_m03_s02_t2_candidate.py`, exit 0, stderr vide, 5/5 scénarios PASS.
- Scénarios : nouveau prérequis, prérequis satisfait, DAG valide, parent absent, cycle rejeté en UNKNOWN. Bases SQLite synthétiques distinctes, mode ro + query_only, hash inchangé.
- Limites : schéma synthétique limité aux colonnes lues ; DEFAULT_STATUSES issu de Hermes amont exact `750c82d8c6ea29fe0d431cd71d4baef86692eb64`. Aucun runtime Hermes, Oracle/ARM, modèle, projet réel, service, budget, permission ou état partagé utilisé.
- Aucun choix P/B, aucune qualification du contrôleur natif, aucune intégration produit, aucun merge et aucune activation. Le gel BA/QA reste requis.

Archive reproductible : `m03-s02-t2-consumer-bundle.tar.gz.b64` — SHA256 du TAR décodé `6032badcbfb876d75a7cb408cfc0bbb574b079f10b4e554c186f75874adaa8b9`, SHA256 du fichier base64 `7a27d0c4351140e0d252ddb25c5ff2dcdf112a1cc32bac984f3c7937ee5cfcd1`.

Contenu détaillé, test, patch, source originale et logs dans l'archive. Aucun ETAT modifié : la qualification native et la décision P/B restent inchangées.
