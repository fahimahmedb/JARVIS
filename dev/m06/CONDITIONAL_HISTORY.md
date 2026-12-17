# M06 · Retrouver la branche conditionnelle après fermeture du contrôleur

Le [contrôleur M03](https://github.com/fahimahmedb/JARVIS/blob/4e44df90a7c1677e8041229c675e3b838d419070/evidence/dot/m03-adaptive-20261217/README.md) n’exécute une demande auxiliaire déjà prévue que si le détecteur trouve une preuve suffisante. [Le lecteur M06](conditional_history.py) vérifie sur une copie SQLite isolée le résultat qui a déterminé la branche et l’état réellement observé de la cible. Il ne planifie rien.

## Six variantes d’un même cas fictif

| Résultats retenus | Constat sur la copie |
| --- | --- |
| Détecteur puis auxiliaire atteignent leur seuil | Trois preuves valides, une trace ordonnée : détecteur → auxiliaire → cible. |
| Le détecteur reste sous son seuil | Auxiliaire légitimement absente ; deux preuves distinctes : détecteur, puis cible. |
| Le résultat du détecteur reste indéterminé | Seul le détecteur a un reçu. Ni auxiliaire ni cible n’a été admise. |
| Détecteur positif, résultat auxiliaire sous le seuil | Les deux premiers reçus existent mais pas celui de la cible : elle n’a pas été admise. |
| Détecteur positif, demande auxiliaire retenue par le plafond local M03 | Refus de certifier la branche : absence d’une preuve auxiliaire, **pas** un résultat négatif. |
| Les trois tâches ont tourné à contresens de la règle | Refus malgré trois reçus valides. |

[Huit méthodes](conditional-history.log) ont exercé les six cas et leurs contre-exemples, y compris un droit retiré, une fausse absence, un changement de la politique ou une référence empruntée à une autre tâche. La part d’un autre projet avance dans ces fixtures indépendantes. Les résultats d’origine ne sont pas remplacés ; l’adaptateur de test retient les sorties exactes de M03. Le dépôt Git, la base d’origine et le cache ne sont plus présents pendant la lecture de la copie.

## Entrées de confiance

Plan canonique figé avant toute admission : une seule portée, une cible, les trois identités de tâche et d’objectif, les seuils et les deux littéraux de décision. Leur empreinte reste hors copie. Comme [dans le cas statique](DEPENDENCY_HISTORY.md), le callback reçoit seulement le projet et la cible. Il doit attester séparément le droit actuel d’inspecter chaque rôle, y compris pour constater une absence. Il livre les références et les quatre événements pour les seules tâches déjà observées. Les pièces et les rendus complets doivent être disponibles à part pour chacune de ces tâches.

Le lecteur recompte les résultats en repartant des octets conservés, compare l’ordre des événements de la copie et refuse dès que ces entrées divergent. Il ne réutilise ni crédit d’observations, ni bail, ni droit. Il constate une cohérence historique, pas la causalité du contrôle réel, et ne distingue pas toutes les autres causes d’un arrêt. Le cas budget n’atteste aucune mesure R09.

## Reproduire sur la composition

Partir du [candidat M03 au commit 4e44df90](https://github.com/fahimahmedb/JARVIS/tree/4e44df90a7c1677e8041229c675e3b838d419070). Ajouter les fichiers du [contrôle statique](DEPENDENCY_HISTORY.md) et les deux fichiers M06 de ce cas : `dev/m06/conditional_history.py` et `dev/m06/check_conditional_history.py`. [32 objets vérifiés](conditional-history-pins.json), Python standard, Git et SQLite, exclusivement en local.

```sh
python3 -B -S -m unittest -v dev.m06.check_conditional_history
```

Pas de restauration ni de projet réel, pas de qualification automatique : seuls des droits simulés sont disponibles. R09 PARK, C2 STOP, aucune production ou modification de registre. Retour arrière : ne pas adopter les fichiers supplémentaires.
