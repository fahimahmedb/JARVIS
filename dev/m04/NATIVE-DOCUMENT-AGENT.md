# Document réellement lu et réutilisé par Hermes, avec fournisseur simulé

**Différence avec le [test du registre seul](NATIVE-DOCUMENT-BRIDGE.md) :** ce nouveau banc exécute la vraie classe `AIAgent` de Hermes, le registre natif qu’elle utilise, le bridge documentaire natif M04 et le retour final du même agent. Seul le fournisseur d’inférence est simulé, par transport HTTP en mémoire. Aucun modèle réel n’a tourné.

### Résultat de trois parcours sur cloud, Python 3.14.9

| Document fictif | Sortie contrôlée du fournisseur simulé après lecture | Résultat |
|---|---|---|
| 6 prévu, 3 vérifié en ligne 3 | Réponse dérivée de la vraie page, indiquant 3 | Acceptée |
| 6 prévu, 8 vérifié en ligne 3 | Réponse dérivée de la vraie page, indiquant 8 | Acceptée |
| 6 prévu, 8 vérifié en ligne 3 | Réponse qui indique à tort 3, tout le reste correct | Refusée après les deux tours |

Chaque parcours accepté a produit deux appels au fournisseur simulé, avec exactement un vrai appel du lecteur entre les deux. Le deuxième message fournit le résultat du même appel, lié par son identifiant ; le compteur, la ligne, le chemin, l’empreinte et le témoin fraîchement généré sont contrôlés dans la sortie finale de Hermes. Le témoin secret de la pièce n’était pas dans le premier appel. La recette vérifie que l’outil temporaire est retiré, y compris après le contre-exemple et sans autre outil activé dans le banc. [Reçu du programme, sans document ni témoin](evidence/native-document-agent-mock-local.json).

### Rejouer

Depuis le checkout M04, dans un processus DEV, avec l’interpréteur Python 3.14.9 de Hermes et ses dépendances gelées déjà disponibles, et un checkout propre et de confiance du code [Hermes épinglé](https://github.com/NousResearch/hermes-agent/tree/750c82d8c6ea29fe0d431cd71d4baef86692eb64) :

```sh
essai=$(mktemp -d) || exit 1
"$PYTHON_HERMES_DEV" -B -m dev.m04.native_document_agent_rehearsal \
  --hermes-src "$HERMES_CHECKOUT_DEV" --private-work-dir "$essai"
```

Le nouveau profil est jetable : streaming désactivé et `tool_search` désactivé **uniquement** pour que le banc puisse exiger un seul outil, la lecture de la pièce fictive. Le transport des appels au fournisseur est en mémoire ; un crochet d’audit Python refuse les connexions réseau. Aucun accès aux sept pièces réelles, aucun terminal distant et aucun besoin de compte Oracle. Le témoin vérifie les valeurs dans ce processus ; il ne signe pas une attestation indépendante de provenance.

**Ce que ce résultat change :** sur le cloud, les couches Hermes → outil JARVIS → message outil → réponse finale fonctionnent **ensemble** pour un document fictif quand le fournisseur est simulé. Il reste à observer le même enchaînement dans **une seule tentative avec un vrai modèle**, puis sur une mission autorisée du service. Ni la réception texte de Qwen sur Oracle, ni le test de registre isolé, ni les présents scénarios ne démontrent ces deux étapes.
