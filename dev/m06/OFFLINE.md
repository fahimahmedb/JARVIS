# M06 · Vérifier localement la comparaison sans assembler les branches à la main

Depuis la racine d’un clone **privé, complet et de confiance**, sur la présente version M06 :

```sh
python3 -I -S -B dev/m06/verify_offline.py
```

[Le lanceur](verify_offline.py) utilise uniquement les 32 objets Git locaux des deux sélections [copie](quarantine-pins.json) et [projets](projects-pins.json). Il n’essaie pas les fichiers de `main` à la place des objets absents. Aucune installation, récupération distante, clé, bascule de branche ou modification du code d’origine. L’arborescence d’exécution et les dépôts de test sont temporaires. Un ZIP de cette branche seule ne contient pas les objets des autres branches.

Version testée : Git local et Python 3.12.16 standard, SQLite 3.55.0, environnement Linux isolé. Outre cette version M06, le clone doit déjà avoir les objets des candidats [M03 parcours](https://github.com/fahimahmedb/JARVIS/tree/372bf191360f171703d4cae08b22d6dcaf26e5cf), [M03 lot](https://github.com/fahimahmedb/JARVIS/tree/a52236482b2e79ab9a423cbcebd28e3cd0aa0b01) et [M04 scénario](https://github.com/fahimahmedb/JARVIS/tree/7d61d83674a4fb024dfad9c9a982ab0bec31f079). Le lanceur vérifie les empreintes des deux inventaires, puis chaque objet, avant et après l’exercice.

**Résultat lisible :** dans sept documents fictifs, les libellés `L06=ADMIS`, `L06=REFUSÉ`, `L06=REPORTÉ` et `L06` apparaissent respectivement dans **4, 3, 0 et 7** contenus. Le dépôt et le cache d’origine de la démonstration sont déjà absents au moment du contrôle ; la sauvegarde et les pièces conservées séparément concordent. Retirer une pièce fait refuser la comparaison. L’outil ne prend aucune décision entre les libellés contradictoires. [Ce qui a été sauvegardé et comparé](QUARANTINE.md).

Pour ajouter les 18 contrôles de copie et les [7 contrôles de séparation de projets](PROJECTS.md) :

```sh
python3 -I -S -B dev/m06/verify_offline.py --check
```

[Terminal des deux commandes](offline.log). La recette du lanceur a utilisé un dépôt Git local éphémère alimenté des objets épinglés, pas un clone utilisateur. Son arbre et ses objets sont restés identiques. Les trois refus ont aussi été observés : absence de dépôt, objet manquant, inventaire modifié. Les tests de copie et de lot de cette commande sont **les mêmes**, pas 25 résultats supplémentaires.

**Limite :** démonstration autonome DEV, sans entrée réelle ni reprise de service, pas d’autorité de confiance fournie par le programme. Une copie de base et un journal ne suffisent pas à rétablir les droits ou à exclure un effet postérieur. Pas d’accès Oracle, d’inférence ou de modification d’un service partagé. Pour revenir en arrière, ne pas utiliser ce lanceur.
