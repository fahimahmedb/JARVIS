# Réutiliser un dépôt Git local préalimenté (DEV, sans accès réseau)

Le raccord M04 est fermé sur un dépôt local donné et un commit complet. Il peut maintenant lire aussi dans un **miroir Git nu**, explicitement demandé. Les objets d’un test ont été copiés indépendamment dans ce miroir local et les sept pièces du commit précédent ont été retrouvées, même si HEAD a avancé. Le résultat est resté identique : **7 documents, 14 requêtes, 7 recherches avec succès, 7 lignes distinctes et 14 occurrences**. Un objet présent à un autre commit reste refusé.

`make_local_git_adapter(private_cache, declared_repository, exact_commit, guard, bare=True)` :
- le cache fictif est préparé séparément, sans alternates ni accès distant ;
- l’adaptateur vérifie le commit et l’arbre exact et lit seulement les blobs déclarés ; il ne demande pas le HEAD ;
- le transport Git est désactivé pour ce helper. Il ne faut pas substituer le lecteur GitHub qui impose HEAD main à cette lecture historique.

**11/11 tests** avec le lecteur lié au bail, les cas négatifs du Git local et l’équivalence démontrée du miroir. Aucun cache réel n’a été ouvert, aucun client réseau ajouté, aucun accès Oracle, aucune activation. Avant un éventuel usage réel, le contrôleur doit encore fournir indépendamment l’autorisation, la provenance/custodie du cache, les fichiers et leurs empreintes, et garantir que le miroir local est exclu des chemins d’écriture non autorisés.
