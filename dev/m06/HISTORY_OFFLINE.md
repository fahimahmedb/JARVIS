# M06 · Vérifier en une commande les décisions retrouvées après interruption

Dans un clone **privé, complet et de confiance**, sur la présente version M06 :

```sh
python3 -I -S -B dev/m06/verify_history_offline.py
```

[Le lanceur](verify_history_offline.py) éprouve deux parcours **synthétiques**. Le premier vérifie le passage d’un dossier à l’autre sous des [prérequis fixes](DEPENDENCY_ROUNDTRIP.md), après la fin du processus d’origine. Le second examine une [auxiliaire conditionnelle](CONDITIONAL_HISTORY.md) : pourquoi elle a été exécutée, vraiment écartée, ou reste non vérifiable. Les constats sont lisibles dans le terminal, sans assembler manuellement les fichiers. Un reçu intact ne transforme jamais l’issue du détecteur en droit de continuer.

Deux modules M03 précis doivent déjà être présents dans les **objets locaux** du clone : [5f03821 · prérequis](https://github.com/fahimahmedb/JARVIS/tree/5f03821b2587c248bbd070a771729c05287cbd6f) et [4e44df90 · auxiliaire conditionnelle](https://github.com/fahimahmedb/JARVIS/tree/4e44df90a7c1677e8041229c675e3b838d419070). Un ZIP seul ou un clone incomplet ne suffit pas. Le lanceur n’effectue aucune récupération ni changement de branche. Il vérifie et réunit les [30 objets du parcours fixe](dependency-roundtrip-pins.json) et les [32 du parcours conditionnel](conditional-history-pins.json) dans **deux arborescences jetables distinctes**. Il ne mélange pas deux versions du contrôleur. Les feuilles des deux inventaires représentent 36 objets Git uniques dans l’essai de la commande.

### Résultats réellement exercés

- Archives des deux prérequis retrouvées dans le bon ordre ; cible non admise lorsque le seuil reste sous la barre ou inconnu.
- Pièce auxiliaire prise en compte après un résultat positif ; absence légitime si la recherche est négative. Une preuve inconnue ne donne lieu à aucun des deux nouveaux baux.
- Plafond ou ordre incohérent : ne pas déduire une permission, un résultat négatif ni un rejeu.

```sh
python3 -I -S -B dev/m06/verify_history_offline.py --check
```

[Terminal](history-offline.log) : les mêmes **12 + 8** méthodes de test documentées ont réussi. L’essai des deux entrées a utilisé un dépôt Git temporaire côté cloud, pas un clone utilisateur. Son arbre et ses 36 objets sont restés identiques. Sans dépôt, objet local absent ou inventaire modifié, le lanceur refuse, sans aller sur le réseau. Python 3.12 standard, SQLite et Git local suffisent. Aucun modèle et aucune installation.

**Ce n’est pas une restauration de production.** Le programme ne fournit ni preuve d’identité ou d’autorisation réelle, ni conservation durable hors copie. Les constats et les droits des fixtures servent à exercer les refus ; le seuil restant est une autorité de conservation et de rapprochement effectivement indépendante. Le [lanceur de comparaison documentaire](OFFLINE.md) reste disponible pour la démo précédente. Aucune modification hors branche privée M06. Ne pas adopter ce fichier pour revenir en arrière.
