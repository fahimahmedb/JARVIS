# M05 · Une commande locale pour générer les vues DEV

Plus besoin de recomposer les branches fichier par fichier. Depuis un **clone Git privé et complet** qui possède déjà les objets épinglés, exécuter :

```sh
python3 -I -S -B dev/m05/preview_offline.py
```

La commande écrit uniquement le HTML sur la sortie standard. Remplacer ou rediriger la sortie vers **un nouveau fichier** de test pour ouvrir la page hors ligne. Les exemples déjà produits restent disponibles ci-dessous : aucune commande n’est nécessaire pour les lire.

| Option `--vue` | Résultat exact du banc synthétique | Exemple ouvrable hors ligne |
|---|---|---|
| `tournee` (par défaut) | Cinq demandes, trois projets, quatre résultats locaux relus et un blocage présenté à sa place dans l’ordre réel | [Passage autonome](autonomy.html) |
| `mission` | Une projection de la comparaison, limitée à un document et à ses preuves | [Consultation d’une source](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/consultation.html) |
| `comparaison` | Quatre intervalles comparant des contenus distincts, sans compter deux fois une copie | [Comparaison](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/comparaison.html) |
| `copie` | Résultats relus après perte du dépôt et du cache de test ; aucun chiffre sur les cartes sans preuve ou sous STOP | [Lecture de copie](recovery.html) |

**Ce que fait le lanceur.** Il lit seulement les objets Git locaux identifiés dans le [manifeste](preview-pins.json), contrôle leurs empreintes, s’isole dans un répertoire temporaire, exécute la vue choisie et relit les objets avant de restituer un fichier complet. Suivant la vue, 21, 24 ou 25 fichiers sur 28 possibles. Aucun checkout, fetch, clé, npm, modèle, service, changement dans le clone d’origine ou lecture de documents réels. Un objet absent fait arrêter sans téléchargement, un manifeste modifié sans génération de page. Un ZIP sans objets Git ne suffit pas.

**[Recette effective](preview.log) :** les quatre commandes ont été exécutées dans un clone temporaire éphémère ne contenant que les 28 objets épinglés. HTML attendu pour chaque vue. Quatre refus vérifiés : pas de clone, objet local absent, manifeste altéré, lancement sans isolation. Les 49 fichiers et 28 objets du clone synthétique n’ont pas changé. Le [script de contrôle](check_preview_offline.py) utilise uniquement les mêmes exercices, sans manipuler la branche d’origine. CPython 3.12.16, SQLite 3.55.0, Git local. Les nouvelles invocations créent de nouvelles tentatives ; leurs SHA-256 de sortie ne sont pas ceux des captures figées.

**Limite.** Ce lanceur rend vérifiables les fonctions DEV déjà livrées. Il ne rend pas la lecture authentifiée sur iPhone opérationnelle. Le renderer exact et la preuve du canal privé restent nécessaires ; [composition prête, build non lancé](R3-SOURCE.md).
