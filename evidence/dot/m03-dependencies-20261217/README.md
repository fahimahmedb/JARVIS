# M03 · Une demande attend un résultat, pas seulement la fin d'une tâche

**DEV seulement.** Le [passage précédent](https://github.com/fahimahmedb/JARVIS/blob/a52236482b2e79ab9a423cbcebd28e3cd0aa0b01/evidence/dot/m03-autonomy-20261217/README.md) traitait cinq demandes indépendantes. Cette extension met une condition réelle à l’entrée du dossier de priorité 90 : le dossier de priorité 80 doit d’abord atteindre sur ses propres sources le seuil de deux contenus distincts pour une expression choisie **avant** observation. Un dossier indépendant peut continuer quand cette condition manque.

```sh
python3 -S -B -m tools.m03_dependency_dev
PYTHONPATH="$PWD/tests:$PWD" python3 -S -B -m unittest -v test_document_batch_dependency
```

[Deux passages](terminal.json), mêmes octets Git et règles de sélection, seule l'expression exigée est différente :

| Condition du dossier 90 | Ordre effectif par priorités | Dossier 90 | Autres dossiers |
|---|---|---|---|
| Deux contenus distincts contiennent la chaîne choisie | 80, 50, 20, 90, 10 | admis une fois **après** la preuve, un bail | 50 reste bloqué ; 20 et 10 avancent |
| Un seul contenu au maximum la contient | 80, 50, 20, 10 | ni admission ni bail | même refus pour 50 ; 20 et 10 avancent |

Le dossier 80 obtient le même état local `DONE_VERIFIED` dans les deux cas. Un reçu de tâche ne suffit donc pas. Le [contrôleur](../../../jarvis/document_batch_fixture.py) compare le dossier, la demande, la version, le bail, l’avis M06 et le condensat du résumé réellement rendu avant de garder le verdict requis. Le [contrat des prérequis](../../../jarvis/document_findings_policy.py) est figé et disjoint au niveau des sources ; un prérequis ne transmet ni extraits ni droit d’un projet à l’autre. C’est une condition textuelle de fixture, pas une preuve d’une assertion du monde réel.

Le [sélecteur existant](../../../jarvis/supervisor.py) garde son équité entre projets et ses priorités, mais ne reçoit que des candidatures éligibles dans ce chemin DEV. L’écriture du bail et son contrôle transactionnel restent dans le Store existant. Avant les usages du lecteur et la validation locale, la voie documentaire relit la chaîne des prérequis avec ses gardes existantes ; elle ne demande ni second bail ni lecture de documents supplémentaires. La priorité seule ne peut pas forcer une candidature invalide.

**Refus exercés :** source sans citation, résultat négatif, résultat inconnu faute de couverture, termes multiples dont un n'est pas satisfait, ancien objectif de même contenu, transitivité perdue, STOP puis reprise explicite, cycle entre prérequis, autre projet, comparaison renommée, et perte d’autorisation après rendu mais avant remise. Voir les [tests](../../../tests/test_document_batch_dependency.py). Si une demande est bloquée avant admission, aucun événement de tâche n’est créé. Si une preuve devient caduque pendant une tentative, la tentative est bloquée sans sortie présentée comme valable et n’est pas rejouée.

**Recette :** [307 tests ciblés réussis](GREEN.log) sur 35 modules, dont quatorze nouveaux cas de prérequis. Les essais antérieurs et les deux exemples ne sont pas ajoutés au nombre de tests. [72 objets épinglés](pins.json), Python 3.12.16, SQLite 3.55.0, Git 2.56.1, Linux x86_64. Réutilise les vues, le contrôle d’archives et le chemin historique sans filtre. Le passage est ordonnancé à l’intérieur d’un processus DEV ; il ne configure pas de second scheduler, d’accès partagé, de nouveau runtime ou de permission.

**Suite avant réel :** autorité authentifiée permettant de figer et réviser un prérequis, vérification de sa preuve lors du changement de lignée, budget et réconciliation indépendants avant reprise. Ce résultat ne qualifie ni la recommandation M03 globale, ni T2 au complet (découverte dynamique), ni T5 au complet (changement d'objectif réel). Sans fusion, Oracle ou activation ; qualification M01/M02 et STOP C2 inchangés.
