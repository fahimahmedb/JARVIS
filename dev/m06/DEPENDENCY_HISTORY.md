# M06 · Vérifier les prérequis d’une mission sur une copie isolée

**Ce que livre ce contrôle DEV.** Le [contrôleur M03](https://github.com/fahimahmedb/JARVIS/blob/5f03821b2587c248bbd070a771729c05287cbd6f/evidence/dot/m03-dependencies-20261217/README.md) peut attendre qu’un autre dossier établisse un résultat textuel avant d’en admettre un nouveau. [Le lecteur M06](dependency_history.py) vérifie que le dossier clôturé correspond encore aux preuves de tous ses prérequis, dans le bon ordre, ou qu’un résultat insuffisant est resté sans admission. Il ne traite pas la file, ne restaure aucun fichier et ne lance pas d’essai.

## Résultat de la recette

[12 contrôles réussis](dependency-history.log) sur la composition exacte. Les tests emploient Git et SQLite réels dans des répertoires jetables. Une copie reçoit les documents et rendus **déjà conservés séparément**, avec les empreintes et événements observés avant fermeture du contrôleur. Le dépôt, le cache et la base d’origine de chaque scénario ont déjà disparu lors du rapprochement. On garde le rendu original reçu par M03, sans remplacer ses décisions.

| Situation synthétique | Résultat observé |
| --- | --- |
| Deux prérequis en chaîne satisfaits | Deux règles et l’ordre des trois tâches concordent. |
| Le dossier source est terminé, mais son résultat est sous le seuil | La tâche cible n’a ni admission, ni événement, ni reçu. Le projet indépendant avance. |
| Il manque une recherche pour conclure | Même refus d’admission, sans transformer l’inconnu en absence. |
| Les archives et résultats sont valides, mais le lot a exécuté sans tenir compte de la règle | Refus : la tâche cible n’attend pas la fin de son prérequis dans cet historique. |

Perte d’une pièce d’un prérequis indirect, changement de tentative, politique réécrite, événement déplacé, autorité révoquée pendant lecture et effet non rapproché sont également refusés. Le rapprochement ne modifie pas la copie, sauf les modifications volontaires effectuées **avant** les essais négatifs, sur leur propre copie de test.

## Contrat et limite

L’appelant fige avant lancement le [plan canonique](check_dependency_history.py), hors de la copie : projet et tâche cible, les seules tâches nécessaires avec empreintes de requête, versions et seuils, puis les expressions requises et les deux extrémités de chaque dépendance. Le graphe est borné et sans cycle. Le digest attendu ne doit jamais être repris d’un plan auto-présenté avec la sauvegarde.

Après exécution, un contrôleur admis retient séparément les références scoped (`ARCHIVE_FIELDS` et les quatre événements), les octets, les deux rendus et la synthèse de **chaque** tâche effectivement observée. Le callback `current(project, target)` fournit l’état de la politique, les références et des constats actuels de droit, STOP, quarantaine, invalidation des baux et réconciliation des effets. Le code demande cette observation avant et pendant les comparaisons. Ne pas reconstituer ces faits à partir de la copie. Si la tâche cible est restée en attente, l’autorité doit couvrir ce constat d’absence ; aucune preuve de la tâche cible n’est fabriquée. Les autres cas d’absence non expliquée ou de chaîne incomplète restent des refus.

Un résultat positif constate une **cohérence historique**, pas la preuve que la règle a été causalement appliquée dans un système réel. Le scénario M03 de prise de bail vérifie séparément son application en DEV. Le lecteur ne confond pas seuil textuel avec décision métier et **ne donne aucun droit d’admission, reprise ou rejeu**. Les deux états de sortie ne doivent pas être consommés comme un feu vert de service.

## Reproduire

Dans une copie isolée du [candidat M03 au commit 5f03821](https://github.com/fahimahmedb/JARVIS/tree/5f03821b2587c248bbd070a771729c05287cbd6f), ajouter ces fichiers M06 aux mêmes chemins :

- [`jarvis/m06_archive.py`](../../jarvis/m06_archive.py) ;
- [`dev/m06/dependency_history.py`](dependency_history.py) et [`dev/m06/check_dependency_history.py`](check_dependency_history.py).

```sh
python3 -B -S -m unittest -v dev.m06.check_dependency_history
```

[29 objets épinglés](dependency-history-pins.json), vérifiés avant et après. Python 3.12.16 standard, SQLite 3.55.0, Git local. Site, iPhone, Oracle, modèle et service partagé non utilisés. Le [lanceur précédent](OFFLINE.md) reste épinglé à la comparaison documentaire, il ne lance pas cette recette de dépendance.

**Porte suivante en réel :** conservation et autorité indépendantes de la copie, admission exacte du runtime et des projets, preuve d’effet avant une action autorisée. Un reçu local ne remplace aucun de ces prérequis. R09 PARK, C2 STOP, N4/N5 BLOCK. Retour arrière : ne pas adopter les fichiers supplémentaires, aucun changement de schéma.
