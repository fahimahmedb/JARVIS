# M05 · Voir le résultat du passage autonome

**[Ouvrir ou télécharger la page de résultat](autonomy.html)** : un seul passage synthétique, trois projets, **quatre résultats locaux relus et une demande bloquée**. Le blocage ne fait pas disparaître les trois tours suivants. L’affichage n’a ni bouton d’action ni redirection, et peut être ouvert sans réseau.

La page expose l’ordre réellement suivi par le [candidat exécutable M03](https://github.com/fahimahmedb/JARVIS/blob/a52236482b2e79ab9a423cbcebd28e3cd0aa0b01/evidence/dot/m03-autonomy-20261217/README.md), et non un programme de travaux. Le troisième tour, Opérations (priorité 20), précède le second tour Analyse (priorité 80). La première demande Intégration reste bloquée à la relecture M06 ; la seconde, indépendante, produit un résultat. Le second appel dans le même processus ne relance aucun dossier. Un contrôle local relu n’équivaut ni à une validation métier, ni à une mission réelle clôturée.

## Ce qui a tourné

- **[Générateur](render_autonomy.py)** : appelle le passage DEV existant une fois. Le rendu seul ne déclenche ni lecture de source, ni ordonnanceur supplémentaire, ni commande. Il ne présente ni extraits, ni termes de requête, ni traces qui changent de projet. Le format a été fermé à ce cas de test. Un résultat manquant, incohérent, revendiquant un service réel ou provenant d’un passage partiel est refusé avec `AUTONOMY_VIEW_UNAVAILABLE`.
- **[Recette](autonomy.log)** : quatre méthodes Python réussies avec Git/SQLite, dont le passage original, la comparaison contre un montage où l’annexe de test est complète (5/5), et 15 modifications refusées. La commande a ensuite été exécutée dans un nouveau processus : cinq baux, quatre reçus relus, 33 événements, aucun nouveau travail au second appel. Ni ce rapport ni celui du montage sans blocage ne prouve une capacité à reprendre après remplacement du runtime.
- **[Rapport JSON](autonomy-result.json)** et HTML du **même appel CLI**, pas de la même tentative que l’ancien journal M03. Dix-huit références vérifiées dans cinq cartes et lecture du texte à 320, 393 et 430 points dans PyMuPDF ; pas de Safari, téléphone, test tactile ou moteur natif. Aucun fichier source ni route d’exécution dans la page.

| Pièce figée | Empreinte |
|---|---|
| HTML, 7283 octets UTF-8 | `9c2d8ddd404ce83579bcaae3d769fbb1c65cd8a60d0c8c3dd134a8f5b532c523` |
| Rapport canonique, JSON UTF-8 normalisé sans LF | `20626c1b614bbbb745525c1be9097aaaba6c13d10b51b83e3531e6a195dffb17` |

## Reproduire sans serveur, dans une copie DEV

Mettre `dev/m05/render_autonomy.py` dans une copie isolée de [la branche M03 au commit exact](https://github.com/fahimahmedb/JARVIS/tree/a52236482b2e79ab9a423cbcebd28e3cd0aa0b01). Ajouter [test_m05_autonomy.py](test_m05_autonomy.py) à la racine pour la recette ; [25 fichiers épinglés par identifiant de blob](autonomy-pins.json). Aucun npm, modèle ou compte externe. Depuis cette copie, avec l’environnement Git de test du [README](README.md) :

```sh
essai -m unittest -v test_m05_autonomy
essai -m dev.m05.render_autonomy > autonomie.html
```

Utiliser `essai -m dev.m05.render_autonomy --bundle` pour obtenir dans le **même appel** le HTML, le compte rendu et leurs deux empreintes. Ne pas rapprocher deux invocations à partir d’un identifiant de document réutilisé : elles génèrent des tentatives différentes. [Vérifier la capture](check_autonomy_capture.py) : lxml pour la structure et les références, `--static` facultatif pour le moteur PyMuPDF. Aucun test de rendu WebKit.

**Frontière.** Cela donne une lecture explicite d’un vrai passage **dans le banc synthétique**. Aucun accès aux projets réels, amélioration des droits, accès partagé ou déploiement. La remise privée d’une demande réellement authentifiée et la recette du renderer sur iPhone restent à établir.
