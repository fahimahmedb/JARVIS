# M06 · Même demande dans deux projets : deux preuves

**T15 DEV, pas de qualification T15 réelle.** Le [cas](same_request.py) donne aux deux projets synthétiques les mêmes noms de pièces, les mêmes octets, la même étiquette, la même question et la même requête documentaire. Seule l’identité de projet change dans la déclaration de mission. La version d’objectif est identique. Les deux projets doivent conserver des identités de tâche distinctes même si le contenu demandé est le même.

Critères fixés avant essai :

- Deux traitements, deux baux, deux résultats de contrôle local. Une nouvelle interrogation du même lot ne déclenche aucun nouveau traitement.
- L’accesseur du contrôleur M03 et le [raccord sur l’accusé M06](batch_anchors.py) renvoient le même enregistrement de dix champs pour **chaque** tâche. Pas de modification de la réponse du lot pour obtenir ces éléments.
- Les deux références relues sur la copie doivent être différentes par tâche, profil du bail, tentative, avis et archive. La substitution de l’empreinte d’un projet à l’autre doit être refusée dans les deux sens.
- La lecture ne doit pas écrire sur la copie. Ensuite, un STOP explicitement appliqué sur cette seule copie pour le premier projet doit empêcher la vérification de sa preuve ; la preuve du second doit rester vérifiable, sans rejeu.

Un second cas repart sur deux projets synthétiques neufs. Le nom, les octets et le hash du document racine restent identiques. Seule l’annexe de `beta` passe de « yes other line » à « no other line ». Deux termes sont suivis : `yes`, `other`. Le seuil fixé est deux contenus distincts. Dans le premier cas chaque projet doit atteindre le seuil pour un terme sur deux. Dans le second, seul `alpha` atteint encore ce seuil pour un terme ; `beta` n’y parvient pour aucun. Les deux pièces restent citées dans chaque projet. L’objectif est de distinguer deux résultats de comparaison quand les racines locales sont interchangeables en apparence.

**Détail important :** l’identité d’une tâche inclut le projet ; le nom de cache du candidat est calculé d’après le nom et le hash du fichier seulement. Ce témoin concerne donc l’identité logique des preuves et leur non-interchangeabilité, pas l’isolation physique de deux caches, l’indépendance d’identités système ou le droit d’ouvrir un projet réel.

## Résultat observé

Les deux exercices aboutissent aux bornes prévues. L’accesseur natif M03 et la relecture M06 du même reçu, par deux chemins de code distincts, rendent des identités égales pour la même tentative et différentes pour les deux projets. Dans les deux exercices les substitutions sont refusées dans les deux sens et un STOP de l’un ne supprime pas le constat de l’autre. Ce sont deux contrôles dans une composition DEV, pas des signataires indépendants. Le [pilote M03](https://github.com/fahimahmedb/JARVIS/blob/df845be1ddab82722e860edc93aa5c2174f45a64/tools/m03_archive_roundtrip_dev.py) couvre séparément une relecture dans un second processus.

## Reproduction

Dans une copie isolée du [candidat M03 au commit df845be1](https://github.com/fahimahmedb/JARVIS/tree/df845be1ddab82722e860edc93aa5c2174f45a64), ajouter les trois fichiers M06 de cette version sans modifier les sources M03 :

| Fichier | Blob Git |
| --- | --- |
| [jarvis/m06_archive.py](../../jarvis/m06_archive.py) | `a599eca74326088705c2e25a1519b79654e74b45` |
| [dev/m06/batch_anchors.py](batch_anchors.py) | `dc1f4dcb022e722124acd61fbe8eba2bbf13d349` |
| [dev/m06/same_request.py](same_request.py) | `27d1c00e6c8d9616369b17004980f681f3db5bb9` |

```sh
python3 -B -S -m dev.m06.same_request
```

Le lot M03 avec accesseur est le blob `6d5d3cff534696d16abb36eb8bc9c98d3e39ec76` de `jarvis/document_batch_fixture.py`. Les 24 autres dépendances M03 gardent les empreintes [m03_files](quarantine-pins.json). Le [lanceur précédent](OFFLINE.md) reste épinglé à la version sans cet accesseur ; il ne joue pas ces deux nouveaux cas. Le scénario refuse une version sans accesseur avant toute création de fixture.

[Terminal des deux cas](same-request.log) : les 28 fichiers contrôlés étaient inchangés après l’essai. Il s’agit d’un environnement jetable avec Git, SQLite et Python standard. Les permissions courantes sont simulées, pas authentifiées. Pas de preuve d’isolation physique, de droit de restauration, d’accès à un dossier réel ni d’éligibilité à un verdict produit. Aucun effet hors DEV, aucun changement de schéma ; ne pas adopter les fichiers supplémentaires pour revenir en arrière.
