# M05 · Ce qui demeure lisible quand la source d’origine n’est plus disponible

**[Voir la page de résultat hors ligne](recovery.html).** Dans la première carte : **4 admis, 3 refusés, 0 reportés et 7 mentions de L06**, reproduits dans sept contenus **fictifs**. Les deux avis restent visibles ; le logiciel ne décide pas à la majorité.

La page est issue du [contrôle de copie M06](https://github.com/fahimahmedb/JARVIS/blob/49418274befa848334bbb609fd339d043fe2b5a4/dev/m06/QUARANTINE.md). Le dépôt Git, la base d’origine et le cache jetables sont déjà supprimés. La copie SQLite et l’ancre conservée hors de cette copie survivent. Pour l’essai complet, les sept pièces, le bilan et les rendus d’origine avaient aussi été retenus **en mémoire**. La vue ne remet pas l’ancien HTML dans la page : elle présente un résultat reformulé après vérification. Cela ne récupère pas des documents perdus à partir de leur seule empreinte.

| Dans le même exercice synthétique | Ce que montre la page |
|---|---|
| Copie et sept pièces concordantes | Quatre résultats, bornes exactes, références de l’archive. |
| Reçu concordant, vérification sans fournir les pièces | Identité d’archive concordante ; **aucun chiffre de contenu**. |
| Pièce retirée du jeu fourni | Comparaison refusée, aucun ancien compte réutilisé. |
| STOP sur une deuxième copie jetable | Lecture refusée même si l’ancre externe n’a pas changé ; aucune reprise ni aucun rejeu. |

Le [test](test_m05_recovery.py) vérifie aussi un retrait de droit simulé **après** lecture de la comparaison mais avant remise de l’affichage. Les comptes et références sont alors retirés. Pas d’accès réel à un compte : l’observateur d’autorité de cette recette est explicitement fictif. La première copie reste identique octet par octet. Trois méthodes réussies, dont six formes de crise/refus de rendu. Le contrôle statique conserve toutes les références et les libellés à 320, 393 et 430 points ; il n’exécute aucun navigateur. [Journal](recovery.log).

## Reproduire sur la copie jetable

Partir du [candidat M03 intégré](https://github.com/fahimahmedb/JARVIS/tree/372bf191360f171703d4cae08b22d6dcaf26e5cf). Ajouter les fichiers du [témoin M06 exact](https://github.com/fahimahmedb/JARVIS/blob/49418274befa848334bbb609fd339d043fe2b5a4/dev/m06/QUARANTINE.md) et [l’inventaire des 26 sources effectivement chargées](recovery-pins.json). Ajouter [dev/m05/render_recovery.py](render_recovery.py) et [test_m05_recovery.py](test_m05_recovery.py), le second à la racine. Le générateur n’accepte aucun chemin d’archive, projet ou compte utilisateur. Utiliser uniquement le bac à sable synthétique et le wrapper `essai` du [README](README.md) :

```sh
essai -m unittest -v test_m05_recovery
essai -m dev.m05.render_recovery > comparaison-copie.html
```

`essai -m dev.m05.render_recovery --bundle` produit le compte rendu et la page du même essai. [JSON associé à cette capture](recovery-result.json), HTML exact sans LF ajouté, SHA-256 `846e1020d27f1626d551dc97e871e9c9499e93efc974e34bc3a8ddd51dd58838`. Les identifiants de tentative changent à chaque invocation. Aucune installation, connexion, commande réelle, écriture sur un projet ou modification de `main`.

**Limite :** comparaison d’archive et fonction de lecture, ni remise réelle de l’autorité, ni preuve de stockage durable hors processus des pièces, ni rétablissement du service. Le lecteur privé admis et sa recette iPhone restent à qualifier.
