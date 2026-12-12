# Stratégie de tests — lot déterministe v0.1
Date : 2026-12-12. Baseline développement : 1552fdb1423beb73ae9fe78279dafcb447905b37.
Objectif : tester des propriétés observables sur Mac, base et fixtures temporaires, puis parcours CLI sur une base de démonstration isolée. Aucun accès aux projets réels, réseau, modèle, hébergement, installation ou donnée privée.
## Admission
Python standard, SQLite journal DELETE, dépôt local sans remote. Fixtures gelées par SHA256. Références de comptage pré-déclarées dans manifest.json ; le vérificateur relit les octets. Exécuter unittest en processus réel, compiler et vérifier git diff --check. En cas d'échec, conserver le constat et corriger minimalement puis rejouer.
## Couverture et frontières
| ID | Méthode v0.1 | Critère | Limite de portée |
|---|---|---|---|
| T01 | commandes CLI distinctes | état survit à la fin du client | iPhone non connecté |
| T02 | processus enfant arrêté après claim | reprise du bail, rejet du vieux jeton | pas de reboot physique |
| T03 | deux processus concurrents | un claim / reçu pour une tâche | une seule machine |
| T04 | compteur local simulé et absence d'appel réseau | refus à zéro, autre projet continue | aucun vrai fournisseur/API |
| T05 | fichier manquant | BLOCK, autres tâches continuent | outil déterministe |
| T06 | capacité Mac simulée absente puis disponible | PARK ciblé, unpark explicite | pas de coupure Mac réelle |
| T07 | non exécuté | modèle interchangeable | aucune intégration modèle |
| T08 | proposition falsifiée, référence erronée, source modifiée | aucune preuve de succès créée | oracle de test déterministe |
| T09 | plusieurs projets, rotation et priorité | absence de famine sur petit lot | pas de charge longue |
| T10 | STOP global et projet, fermeture et réouverture DB | état persistant, anciens baux invalides | pas de redémarrage OS |
| T11 | fichier DB invalide et reçu supprimé | refus structurel et invariant | pas de corruption toutes formes |
| T12 | backup SQLite et restauration en nouveau fichier | intégrité et état conservés | pas de sauvegarde hors hôte |
| T13 | texte hostile et chemins interdits | données inertes, aucun accès hors fixtures | pas de prompt IA ni sandbox OS |
| T14 | crash réel enfant après lecture avant reçu | relecture, une intégration | aucune écriture externe, pas exactly-once général |
| T15 | même opération et SHA, autre libellé | NO_CHANGE_REQUIRED ; contrat divergent refusé | dédup structurée, pas de similarité libre |
| T16 | file vide ou terminale | IDLE, pas de tâches inventées | lot borné |
## Seuils
100% des tests critiques locaux réussis ; 0 faux DONE, 0 doublon d'intégration ; 100% des DONE ont un reçu exact ; 0 accès externe implémenté. Toute violation = BLOCK livraison. Les tests de reboot Oracle, API réelle, PWA iPhone, sandbox OS, endurance 24h/7j/30j demeurent distincts et non exécutés. Une livraison locale ne vaut ni qualification production ni activation permanente.
