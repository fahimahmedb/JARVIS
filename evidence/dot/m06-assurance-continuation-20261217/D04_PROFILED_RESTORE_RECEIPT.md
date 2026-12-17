# M06 — ne pas confondre deux copies D04 dont le bail historique est identique

17 décembre 2026 · **Sept refus DEV observés, aucun rejeu autorisé.** Une copie datée d’avant le profil peut être intacte, garder les deux traces de liaison, présenter exactement la même ligne SQLite et les mêmes citations de texte. Elle n’est pourtant **pas** la copie de cette tentative profilée.

[Témoin exact](d04-profiled-restore-witness.py) · [Terminal](d04-profiled-restore-terminal.log) · [Sources](d04-profiled-restore-sources.json) · [Sommes](D04_PROFILED_RESTORE_SHA256SUMS).

Les [données M03 du nouveau profil](https://github.com/fahimahmedb/JARVIS/blob/058f2b344857be9ded57d5059ff4d437d421a847/evidence/dot/m03-preclaim-profile-20261217/RECEIPT.md), la [remise M04](https://github.com/fahimahmedb/JARVIS/blob/8311e5b30f63b41af908c1e467f660cdf8f2aec6/evidence/dot/m04-provenance-continuation-20261217/profiled-handoff.json) et le [nouvel avis indépendant M06](https://github.com/fahimahmedb/JARVIS/blob/334ee9082b4a3c734eeee2b00fe4c827a2a0ff80/evidence/dot/m06-assurance-continuation-20261217/profiled-citation-proof.json) désignent le même sujet de fixture. Le témoin recalcule la compatibilité `c1497db…`, les huit observations ordonnées et la liaison profilée `cbfe8e47…`. Il reconstitue la définition SQLite exacte du Core candidat et prépare deux copies isolées en mémoire. La ligne de tâche, la génération, le propriétaire et la liaison historique restent égaux ; **le seul changement entre les deux copies nominales est la preuve du profil dans l’événement D04**.

| Copie et preuves présentées | Verdict |
| --- | --- |
| Ancienne copie, deux marques intactes mais événement non profilé | Liaison incompatible avec la référence profilée indépendante. |
| Copie avant même l’inscription des marques | Liaison plus récente prouvée côté fixture, absente de la restauration. |
| Bonne copie profilée et bonnes pièces | Encore un bail à réconcilier ; aucun droit de reprendre. |
| Bonne copie profilée, ancien reçu ayant les mêmes citations de texte | La conservation de la preuve attendue n’est pas démontrée ; l’ancien reçu ne se transfère pas. |
| Bonne copie et bon reçu, aucune observation fraîche indépendante | Portée actuelle et reprise inconnues. |
| Empreinte de compatibilité différente | Liaison incohérente. |
| Même événement profilé, génération de ligne différente | Cet événement ne décrit pas le bail courant. |

Exécution CPython 3.13.5, SQLite 3.46.1 ; douze blobs épinglés et vérifiés avant/après, `-I -S -B`, retour 0. Le [témoin antérieur de restauration](https://github.com/fahimahmedb/JARVIS/blob/e891d9e3d0774735a5982f74c88fd4da22f3cbf5/evidence/dot/m06-assurance-continuation-20261217/D04_RESTORE_RECEIPT.md) est repris par son contrat de comparaison : ses 18 cas, ses 4 réouvertures, l’ancien R4 et les parcours M03/M04/M06 ne sont pas rejoués dans ce lot. Le comparateur lit des connexions en mémoire uniquement, ne connecte aucun service et ne munit aucune copie d’un bail. Pour reproduire hors ligne, composer un JSON `{nom: texte UTF-8 exact}` à partir du manifeste puis fournir ce JSON à `python3 -I -S -B d04-profiled-restore-witness.py`. Les données demeurent fictives.

**Suite qualifiante :** fournir une référence actuelle et authentifiée du bail, du profil et de la lignée, ainsi que l’état des effets après le snapshot, avant toute tentative de reprise. Si une preuve manque, garder le bloc du seul périmètre et ne pas transférer la preuve ancienne. `resume_authorized=false`, `live_fence_observed=false`, `task_finish=NOT_EXECUTED`. Pas d’admission, de changement produit ni de service ; C2 STOP et R09 PARK.
