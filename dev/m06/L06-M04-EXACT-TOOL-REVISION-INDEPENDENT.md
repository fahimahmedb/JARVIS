# M06 – lecture Git de contenu avant refus d'une révision périmée

**PASS indépendant DEV du candidat [M04 #143 `21271964`](https://github.com/fahimahmedb/JARVIS/pull/143)**, référence `9f200a97bd3ec0813edf5fa119296fa4509384fb`. Dix trajectoires sur deux outils, avec le vrai enfant Git et la fixture de boîte blanche habituelle. Pas d'interception de `GitMemory._blob` : la recette compte les commandes réellement exécutées `git cat-file blob` (corps), distinctes de `rev-parse`, `ls-tree` et `cat-file -s` (métadonnées). Vingt vérifications de blobs source Git (dix par bras), Git 2.47.3 / Python 3.12.16 ; exit 0. [Sortie brute expurgée](evidence/exact-tool-revision-independent.synthetic.json).

| Cas, pour chacun des deux outils | Référence | Candidat |
| --- | --- | --- |
| Commit périmé, **même arbre Git** que le courant | même refus, 3 corps + 8 métadonnées | même refus, **0 corps + 1 métadonnée** |
| Commit compatible | résultat, 3 corps + 8 métadonnées | même résultat, 3 corps + 8 métadonnées |
| Déplacement réel de HEAD **après** la première lecture, vers un autre arbre | non rejoué | 3 corps du commit initial seulement, aucune restitution, `CANONICAL_HEAD_DRIFT` |

La troisième ligne force un changement de référence sur le vrai Git de la fixture, sans mock de `head`. Le nouveau commit a également changé le corps d'une source et du manifeste ; les trois consultations d’arbre et les trois OID lus sont ceux de la révision initialement autorisée, pas ceux du successeur. La SQLite de la fixture reste byte-identique dans les deux bras. Cela ne promet ni arrêt instantané des lectures du commit déjà choisi, ni absence de métadonnée Git, ni atomicité avec un effet externe à la remise. Un résultat livré après dérive, un corps du nouveau commit lu sous l'ancienne portée, ou un seul corps lu avant le refus périmé réfuterait le verdict. Destinataires : M04 pour le broker, M03 pour ne pas assimiler vieux manifeste et droit courant. Aucun fichier réel, canal, nouveau droit, outil Hermes ni gain mission/R09.

```sh
python3 -IBS dev/m06/verify_m04_exact_tool_revision.py --baseline CHECKOUT_MAIN_9F200A97 --candidate CHECKOUT_M04_21271964
```
Deux checkouts **de sources uniquement** ; la recette vérifie les empreintes exactes avant usage, et les écritures Git/SQLite restent dans ses fixtures temporaires.
