# M03 · Relire un résultat après séparation du processus, sans le relancer

Le [passage autonome](https://github.com/fahimahmedb/JARVIS/blob/a52236482b2e79ab9a423cbcebd28e3cd0aa0b01/evidence/dot/m03-autonomy-20261217/README.md) consomme quatre résultats sur cinq demandes synthétiques. Avant cette extension, le résultat agrégé n’exposait pas toutes les métadonnées nécessaires pour comparer une copie en quarantaine. Il ne les expose toujours pas. Le [contrôleur d’origine](../../../jarvis/document_batch_fixture.py) retient maintenant ces métadonnées **dans le périmètre d’un résultat acquitté**, puis les restitue au seul appelant de ce contrôleur sur le même thread. L’appel exige le projet, la tâche et l’empreinte d’archive établis avant transfert. Aucune valeur n’est reconstruite à partir de la seule copie.

```sh
python3 -S -B -m tools.m03_archive_roundtrip_dev
PYTHONPATH="$PWD/tests:$PWD" python3 -S -B -m unittest -v test_document_batch_anchor test_document_batch_fixture
```

[Commande exercée](../../../tools/m03_archive_roundtrip_dev.py) : à l’issue du passage, l’appelant conserve l’ancre pour une seule tâche du projet synthétique operations, sauvegarde puis clôt la base d’origine, écarte les dépôts et le cache d’origine et passe cette ancre au processus de lecture par un canal séparé de SQLite. Le processus ouvre la copie temporaire, avec cache vide, et emploie le lecteur M06 exact, [5628e5a1](https://github.com/fahimahmedb/JARVIS/blob/5628e5a191f87c62e1f0fa4accf992eaf667e97e/jarvis/m06_archive.py), objet Git `a599eca74326088705c2e25a1519b79654e74b45`. Il ne peut ni rendre cette copie courante ni exécuter une tâche.

| Essai | [Résultat](terminal.json) |
|---|---|
| Ancre exacte, bonne portée, autorité **de la fixture** | archive correspondante, aucun droit |
| Autorité de lecture retirée | refus |
| Identifiant d’une autre tentative | refus |
| Une tâche d’un autre projet pourtant présente dans la même sauvegarde | refus |

Tous gardent le même SHA-256 de SQLite et exactement cinq baux historiques, zéro écriture et zéro rejeu dans le lecteur. Le constat `DEV_ARCHIVE_MATCH_ONLY` ne confère pas d’accès, de clôture réelle ou d’autorisation de reprendre. Les preuves peuvent être comparées sans rouvrir le service. Aucun véritable droit n’a été démontré ni élargi ; les faits `quarantined` et `RECONCILED` sont observés sur ce banc local avec un processus de lecture séparé qui ne contrôle pas les ordres. La restauration d’un système partagé exige un témoin indépendant et une décision explicite.

[26 tests ciblés](GREEN.log) : sept sur ce raccord (résultat croisé, perte de confirmation, arrêt même après reprise explicite, mauvaise portée, ordre remplacé, fil non autorisé, commande effective) et les 19 du passage autonome. Ils ne s’additionnent pas avec un précédent décompte de régression. L'[échec rouge](RED.log) montre la limite initiale du transport : le JSON transformait la portée en liste, que le lecteur local comparait à un couple. Correction dans le pilote, sans changer l’API M06 et sans assouplir les refus. [Objets Git de 69 fichiers](pins.json) contrôlés ; Python 3.12.16 et SQLite 3.55.0.

**Ce qui reste :** l’admission authentifiée, la réconciliation d’un système réel lorsqu’on ne possède plus l’autorité d’origine et l’activation d’un runtime qualifié restent séparées. Pas d’Oracle, de modèle, d’élargissement de droit, de C2, d’activation de boucle ni de modification de main.
