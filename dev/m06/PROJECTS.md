# M06 · Conserver une preuve par tâche avant de fermer un lot

Le [pilote de lot M03](https://github.com/fahimahmedb/JARVIS/blob/a52236482b2e79ab9a423cbcebd28e3cd0aa0b01/tools/m03_autonomy_dev.py) rend des résultats compacts. Il retire le texte, les expressions et les vues avant de passer au projet suivant. Il ne rend pas non plus les dix champs nécessaires à [la comparaison M06 d’une copie](QUARANTINE.md). **Une fois le contrôleur d’origine fermé, la copie ne doit pas produire sa propre preuve.**

[Le raccord M06](batch_anchors.py) est donc appelé **sur le contrôleur initial**, après la réponse du lot et avant la sauvegarde. Il ne nécessite aucune modification du moteur M03. Il confronte trois éléments : l’accusé reçu séparément pour une tâche, sa commande encore approuvée et le reçu du contrôleur d’origine. Il retrouve ainsi le profil, le responsable, la génération, la version de l’objectif et l’empreinte de requête sans conserver la vue ni le rapport du lot. L’accusé et le droit de lecture sont contrôlés de nouveau avant remise. Une base rouverte ou restaurée ne peut pas produire cette référence.

## Utilisation par le contrôleur DEV

```python
from dev.m06.batch_anchors import retain_batch_anchor
from jarvis.core import canonical

anchor = retain_batch_anchor(original_store, order=selected_order, current=read_current_ack)
serialized = canonical(anchor)
```

`read_current_ack(project, task_id)` n’expose que les champs de **cette** étape listés dans `STEP_FIELDS`, plus `stop` et `authority_current` constatés à chaque invocation. Une étape incomplète ou bloquée ne doit jamais être complétée par supposition. Le contrôle réinterroge aussi le résolveur de la commande et rapproche la présentation, pas seulement la tâche. Aucune entrée utilisateur ou commande issue d’un document.

Le résultat sérialisable est destiné à la garde **séparée, dans la portée du projet et de la tâche**, par l’appelant habilité. Ce code n’écrit pas de coffre, ne signe rien et n’accorde aucune permission. Après fermeture, l’appelant doit encore établir le droit actuel, la portée, la quarantaine, l’invalidation du bail et l’état des effets avant la comparaison. Le raccord de lot vise uniquement les **métadonnées** de la preuve. Il ne reconstitue pas les documents et n’active pas la voie `retained=` décrite dans [l’exercice des sept pièces](QUARANTINE.md).

## Exercice sur les trois projets

Dans une copie isolée du [candidat a5223648](https://github.com/fahimahmedb/JARVIS/tree/a52236482b2e79ab9a423cbcebd28e3cd0aa0b01), conserver les fichiers M03 intacts. Ajouter aux mêmes chemins :

| Fichier M06 | Blob Git |
| --- | --- |
| [jarvis/m06_archive.py](../../jarvis/m06_archive.py) | `a599eca74326088705c2e25a1519b79654e74b45` |
| [dev/m06/batch_anchors.py](batch_anchors.py) | `dc1f4dcb022e722124acd61fbe8eba2bbf13d349` |
| [dev/m06/check_projects.py](check_projects.py) | `c29b7d7fc87e1bb69c0a7d485f850de90e048cf1` |

```sh
python3 -B -S -m unittest -v dev.m06.check_projects
```

**Résultat :** [sept contrôles réussis](projects.log) sur une seule passe initiale Git/SQLite, cinq tâches et trois projets synthétiques. Le contrôleur d’origine reste disponible pour vérifier sa non-modification ; les contrôles de copies utilisent uniquement les références sérialisées, jamais une consultation de l’original. Le nombre de prises de bail reste cinq. Le raccord a retenu et rapproché exactement quatre références, sans en créer pour le blocage de la cinquième. La demande bloquée ne peut pas emprunter celle de l’autre demande réussie du même projet. Une commande modifiée, une confirmation perdue ou le remplacement de l’accusé par celui d’une autre tâche est refusé.

Sur une copie de test, STOP suivi de RESUME pour le projet `analysis` interdit le rapprochement de ses deux preuves ; les deux références autorisées d’`integration` et `operations` restent vérifiables. Aucune sortie n’accorde de reprise ou de rejeu. Les projets sont fictifs : le test prouve la séparation logique des contrôles, pas une isolation en production de journaux, fichiers ou utilisateurs.

[Les 29 empreintes](projects-pins.json) ont été vérifiées avant et après l’exercice. La branche M06 seule ne possède pas le moteur de lot de la branche M03. Pour revenir en arrière, ne pas adopter les fichiers supplémentaires. Pas de modification de schéma, aucun modèle, aucun service partagé, aucun accès Oracle. Le premier prérequis extérieur reste une autorité de conservation et de rapprochement effectivement indépendante et admise. R09 PARK, C2 STOP, N4/N5 BLOCK.
