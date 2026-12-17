# M06 · Retrouver la preuve d’une comparaison après perte du cache de test

**Ce que sait faire le lecteur DEV.** Sur une copie SQLite isolée, relire la preuve d’une tentative et vérifier les résultats conservés séparément, sans rouvrir le dépôt source, consulter le modèle ni reprendre la tâche. Dans [l’exemple](recover_example.py), le dépôt Git, la base d’origine et le cache **synthétiques** ont déjà disparu quand on contrôle la copie. Le journal de test retrouve les quatre bornes exactes : **4 admis, 3 refusés, 0 reportés et 7 mentions de L06** dans sept contenus distincts. Il conserve donc aussi l’avis minoritaire. Il refuse le même dossier quand la pièce centrale manque. Les nombres sont des observations de libellés, pas une décision métier.

Ce qui a survécu : une sauvegarde SQLite dans une cible temporaire distincte, l’identité et les empreintes de contrôle hors de cette copie, les octets de sept sources fictives, les deux rendus et le bilan de la tentative, **déjà conservés en mémoire par le pilote**. Il ne s’agit pas de récupérer un document perdu à partir d’un hash ni de prouver qu’un stockage externe durable existe.

## Reproduire sur des données jetables

Partir d’une copie privée et isolée du [candidat M03 au commit 372bf191](https://github.com/fahimahmedb/JARVIS/tree/372bf191360f171703d4cae08b22d6dcaf26e5cf), qui contient déjà les composants M04, M05 et [M06 de la revue](../../jarvis/m06_review.py). Ajouter ces fichiers aux mêmes chemins, sans modifier la branche de leurs auteurs :

| Origine | Chemin | Blob Git vérifié |
| --- | --- | --- |
| M06 ici | [jarvis/m06_archive.py](../../jarvis/m06_archive.py) | `a599eca74326088705c2e25a1519b79654e74b45` |
| M06 ici | [dev/m06/check_archive.py](check_archive.py) | `8ac660425c244e502dbdd1b11c1ac2d523482f96` |
| M06 ici | [dev/m06/recover_example.py](recover_example.py) | `a88a57509d3bdf1e00e2da6bac57a42b444ef90a` |
| M04 à 7d61d836 | [dev/m04/owner_scenario.py](https://github.com/fahimahmedb/JARVIS/blob/7d61d83674a4fb024dfad9c9a982ab0bec31f079/dev/m04/owner_scenario.py) | `e3b357eef8d361cc05aeb782828be13de5767cc0` |

Depuis la racine de **cette composition**, avec Git local et Python standard :

```sh
python3 -B -S -m dev.m06.recover_example
python3 -B -S -m unittest -v dev.m06.check_archive
```

La première commande n’accepte aucun chemin à lire ; elle crée uniquement le jeu synthétique. La seconde n’a pas besoin du générateur M04 à sept sources. La branche M06 seule ne contient ni le contrôleur candidat M03 ni la fixture à sept pièces. [Empreintes des 28 fichiers](quarantine-pins.json) et [terminal](quarantine.log) : exécution dans une arborescence temporaire, Python 3.12.16 isolé, SQLite 3.55.0, Git local sans opération réseau. Contrôle des blobs avant et après. Les tests emploient des bases sur disque, la prise de bail M03, le producteur M04, l’avis M06 et le rendu M05, pas des remplaçants de ces modules.

**18 tests réussis, en plus de l’exemple à sept sources.** Notamment : deux tentatives distinctes sur le même profil, copie complète mais antérieure à la prise de bail, preuve incomplète malgré l’intégrité SQLite, source retirée pendant la dernière observation, STOP puis RESUME, changement de copie depuis une seconde connexion. Le contrôle `line_count` est également relu sans son cache. Aucun résultat n’accorde de reprise. Les contrôles de [la première consultation](ACCEPTANCE.md) portaient sur une autre composition, sans cette copie disque.

## Contrat côté appelant

Conserver hors de la copie, à la remise M03, les propriétés listées dans `ARCHIVE_FIELDS` de `jarvis.m06_archive`. Un simple deuxième fichier dans la sauvegarde ne serait pas indépendant. À la réouverture, l’appelant propriétaire du droit de lecture fournit une fonction de relecture, pas un paquet présenté par le lecteur de l’archive.

```python
from jarvis.m06_archive import compare_quarantined_copy

match = compare_quarantined_copy(
    quarantined_store, project=project, task_id=task_id, current=read_separate_anchor
)
```

À chaque appel, `read_separate_anchor(project, task_id)` vérifie la portée et renvoie les champs d’identité de la preuve accompagnés des **constats actuels** : copie effectivement hors dispatch (`quarantined`), maintien du STOP le plus restrictif (`stop`), autorité de lecture actuelle (`authority_current`), ancien bail invalidé (`lease_invalidated`) et effets postérieurs rapprochés (`post_snapshot_effects`, état `RECONCILED`). Ne jamais attribuer ces valeurs par défaut. Sans observation indépendante, ne pas procéder. Le composant contrôle ces réponses, mais ne peut pas les authentifier à la place du contrôleur.

Le contrôle s’arrête si la copie porte un STOP applicable, si elle a conservé un bail, si une intervention STOP du projet ou globale après la preuve est suivie d’une simple réouverture, si la copie change pendant la lecture, ou si les pièces ne correspondent plus. Le contrôle cible la tâche choisie et ne restitue pas de données de projets tiers. L’ouverture du Store par le contrôleur reste une opération de confiance qui valide la base entière ; elle exige donc une cible et des permissions appropriées. Un refus ne relance rien. Même une correspondance portant sur les seules métadonnées renvoie uniquement `DEV_ARCHIVE_MATCH_ONLY`, avec `resume_allowed`, `replay_allowed` et `authority_granted` à faux.

Pour exiger la disponibilité des octets, fournir en plus `retained=` avec **exactement** quatre entrées : `sources` (chemin → octets d’origine), `consultation` (HTML UTF-8), `brief` (JSON canonique UTF-8), `brief_html` (HTML UTF-8). La lecture doit être autorisée pour ces pièces aussi. Dans cette voie, la comparaison doit avoir été demandée. Le lecteur rapproche les deux vues et le JSON de l’événement de rendu scellé par M03, vérifie les blobs Git et SHA-256 de chaque pièce puis recompte directement sur les octets les lignes et les bornes par contenu. Une requête omise reste une inconnue. Le seul champ supplémentaire en cas de succès est `retained: DEV_SOURCE_RENDER_AND_COUNTS_MATCH`. Les documents, vues et comptes ne sont pas restitués par le lecteur. La démo affiche les bornes retenues par son propre appel initial après contrôle. Une pièce manquante ou différente est un refus, jamais un retour silencieux au contrôle des seules métadonnées.

## Contrôle distinct des traces publiées par M03

Les [deux vues et le terminal](https://github.com/fahimahmedb/JARVIS/tree/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217) ont été relus aux blobs du [journal](quarantine.log). L’archive citée commence par `b769080f`, la tentative par `07f81ccf`. Les empreintes des HTML et du bilan correspondent au même enregistrement. Le recomptage, directement à partir des octets et du plan synthétiques de `tools/m03_document_cycle_dev.py --compare`, confirme les intervalles 2–2, 1–2, 1–1 et 0–0. Ce contrôle n’a pas disposé de la base historique de cette tentative. Les vérifications SQLite ci-dessus utilisent des tentatives neuves, séparées.

## Limite et retour arrière

Seuil suivant : obtenir, hors de la copie et auprès d’une autorité réellement admise, une identité de tentative et un état de réconciliation actuels. Ici ce contrat est simulé en mémoire. La résistance à un arrêt de la machine, une sauvegarde durable, l’exclusivité réelle du contrôleur et la remise en service ne sont pas établies. La conservation des pièces, l’isolement effectif et la quiescence appartiennent à l’appelant habilité. Une incertitude sur un effet maintient le blocage, sans rejeu. Ce lecteur ne qualifie pas ses propres changements pour la production.

Axe M06, pas R09. Aucun déploiement, droit ajouté, changement de registre, activation de modèle, accès à Oracle ou à un projet réel. F24 réel et R09 PARK, C2 STOP, N4/N5 BLOCK. Retour arrière : ne pas adopter les fichiers supplémentaires. Pas de migration ni de modification de la base d’origine par le lecteur.

## Annexes : octets de présentation conservés

Le [témoin de consultation](check_consultation.py) a aussi été adapté **en mémoire** aux deux identités déterministes des démonstrations de M05. Il s’agit d’une comparaison de captures synthétiques, pas d’une preuve d’unicité d’un bail. Les captures n'ont pas été republiées.

- [Lecture de brief.txt](https://github.com/fahimahmedb/JARVIS/blob/174a34e4e12ae4278cba6bc4f57b3cca4a0647ce/dev/m05/consultation.html) : les 4 496 octets sont identiques avec l’identité calculée selon le test M05 (`synthetic-M05-in-process-attempt:` suivi des octets de la requête). Lorsque seule la tentative de la fixture change, le seul changement de cette page est la référence de l’avis M06. Une preuve ancienne du même fichier ne vaut donc pas preuve de la même tentative.
- [Comparaison](https://github.com/fahimahmedb/JARVIS/blob/eeb2f2d6882a06a02379d0cf827e4a735880fcd3/dev/m05/comparison.html) : mêmes 4 138 octets avec l’identité du [témoin M05](https://github.com/fahimahmedb/JARVIS/blob/eeb2f2d6882a06a02379d0cf827e4a735880fcd3/dev/m05/test_m05_comparison.py) (`synthetic-M05-comparison:` puis requête), son jeu de termes et le [rendu](https://github.com/fahimahmedb/JARVIS/blob/eeb2f2d6882a06a02379d0cf827e4a735880fcd3/dev/m05/render_brief.py) `2812bb6143ff55e98d010a3103dddf90d4af2619`. Quatre résultats observés au seuil 2 : « proof » atteint 2 contenus, « alpha » reste indéterminé entre 1 et 2, « gamma » n’en atteint qu’un et « delta » aucun. Remplacer la tentative, substituer l’ancre d’avis, donner un booléen comme seuil ou arrêter le projet empêche la remise. Le nombre d’observations M04 reste huit. Aucun essai navigateur ou appareil.

