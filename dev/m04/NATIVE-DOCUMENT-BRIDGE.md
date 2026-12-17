# M04 DEV — le registre natif Hermes sait appeler le lecteur documentaire

**Résultat observé sur le cloud Linux x86-64, Python 3.14.9.** Le vrai registre `tools.registry` de [Hermes au commit épinglé](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/tools/registry.py) a bien exposé dans ses définitions et appelé l’outil existant `jarvis_document_page`, enregistré par `jarvis.hermes_document.bind_document_tool`. La recette ne substitue pas un registre, ne change pas la politique de l’hôte et ne modifie pas le bridge. C’est la compatibilité du **raccord au registre en développement**, pas une preuve d’inférence ou de service métier.

Quatre scénarios réellement exécutés : lecture de page avec 3 puis 8 vérifications observées, recherche dans le document avec 3 puis 8. Chaque pièce fictive prévoit **6**, différent du résultat observé. En recherche, « prévu » et « vérifié » se trouvaient aux lignes 2 et 3 ; la recherche d’un marqueur d’activation n’a rien trouvé. L’outil a lu la pièce une fois par scénario, a renvoyé le contenu ou l’extrait avec la bonne identité, et l’inscription temporaire a disparu en sortie. Un consommateur déterministe a extrait 3 ou 8 de la valeur renvoyée ; **ce n’est pas Qwen**. [Reçu expurgé produit par le programme](evidence/native-document-bridge-local.json).

## Rejeu volontaire, hors service

Préparer un environnement DEV privé avec Git, Python 3.14.9 et un checkout **propre et de confiance**, à la révision Hermes ci-dessus. Les seules dépendances Python tierces ajoutées à l’interpréteur neuf pour ce parcours étaient les deux paquets déclarés par cette révision : `ruamel.yaml==0.18.16` et `ruamel.yaml.clib==0.2.15`. Exécuter le programme M04 depuis son propre checkout, dans un processus neuf, avec HOME, HERMES_HOME et TMPDIR réservés aux essais. Exemple avec l’interpréteur DEV déjà prêt (aucune installation dans cette commande) :

```sh
essai=$(mktemp -d) || exit 1
HOME="$essai" HERMES_HOME="$essai/profil" TMPDIR="$essai" PYTHONNOUSERSITE=1 \
  "$PYTHON_314_DEV" -B -m dev.m04.native_document_bridge_rehearsal --hermes-src "$HERMES_CHECKOUT_DEV"
```

Le programme vérifie la révision Git, l’absence de modifications et les empreintes des modules de registre critiques. Il refuse un environnement non reconnu plutôt que de valider un substitut. Seules des fiches fabriquées en mémoire sont lues ; les valeurs aléatoires et les extraits ne sont pas inclus dans le reçu.

**Différence avec les jalons précédents.** [Canari aller-retour texte réel sur Oracle](https://github.com/fahimahmedb/JARVIS/blob/6d2a08df3c0e3a35c9cb7cff09901c79462a8520/dev/hermes-user-kit/oracle-arm-text-canary-20261217.json) : vrai modèle, aucun outil. [Témoin M01 du processus Hermes sur Oracle](https://github.com/fahimahmedb/JARVIS/blob/97d164fc230c6fa9ef0f07862bb9dcb2286329b4/dev/hermes-user-kit/native-tool-mock-oracle-arm-20261217.json) : deux vrais tours du processus Hermes avec outil de test et fournisseur simulé. **Ici :** véritable registre et bridge **documentaire**, sur cloud, documents fictifs ; aucun AIAgent, aucun appel de modèle, aucun service, aucune preuve sur Oracle ou sur dossier réel. Ces résultats ne s’additionnent pas pour constituer la preuve du parcours combiné. Il reste à observer une requête du moteur, son appel au lecteur et une réponse qui utilise effectivement la lecture dans la même tentative autorisée.
