# Astra II · Préconstruction appliquée à JARVIS

Reprise autonome du 14 décembre après [la sauvegarde 75b3a16](https://github.com/fahimahmedb/JARVIS/tree/75b3a1651086fe208aac710ac18ebce354fee9ee/research/astra-intelligence/phase2). Les résultats de recherche sont limités au DEV. Le [tableau des pistes](INVENTAIRE.md) renvoie aux sources, coûts et contre-exemples. Voir la [passation](HANDOFF.md) et les [têtes Git et PR de la reprise](evidence/restart.json).

## Raccord de la première requête

L’appui [b7b653a](https://github.com/fahimahmedb/JARVIS/commit/b7b653a0f6adad0d94d9d70b5968dc8c0ba0f5a4) a prolongé le contrôle de requête de la sauvegarde. Réemploi à l’octet près du module `b3270c0dd1f0bff9774deaa837e0c74cf6bcf1bf`, du test `ac8f43ef5fae9b8130d7dd5b5f1f0698bf1bed51` et du [journal du contributeur](evidence/support-f29-wire-none-terminal.log). Le [terminal de référence](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7685084010) distingue le champ `reasoning_effort` observé à `none` sur transport et `medium` sur diagnostic. Accepter une valeur documentée ne permet pas de la changer entre bras. Le comparateur examine également les chaînes décodées et deux échappements JSON du contenu F29 résiduel. Cette vérification ne démontre ni l'absence de toute paraphrase ni un usage par le modèle.

Astra a exécuté `python3 -I -B bundle.py test` sur la composition. Les [six sorties](evidence/patches-wire.log) passent application, import et retrait. Seuls M02, M06 et all ont changé depuis [la série précédente](evidence/patches.log). Les journaux d’appui et d'Astra se rapportent à des opérations distinctes.

## Limites constantes

Aucune activation, aucun nouveau droit, aucun achat, aucune mission de qualification. Ne transmettre ni référence, ni contenu caché, ni décisions du vérificateur au modèle. Aucune conclusion de niveau N4/N5. Les titulaires restent seuls responsables des effets de leurs jalons.

## C01–C05 · Raccord M03 au Kanban

Le [lecteur M03 consolidé](https://github.com/fahimahmedb/JARVIS/tree/7d3e09d0cc6d55dd708ded8905c5054dcb63013d/evidence/oracle/reuse/m03-native-restore-20261213/support-strategic-projection) fournit les liens filtrés par projet et locataire, les états, les claims et les exécutions incohérentes. Il ne contient pas les utilités ni de preuve de réussite. [board.review](astra2/board.py) consomme ce lecteur et les preuves détenues séparément par M03. Le [constat initial](evidence/m03-gap.log) se reproduit sur e4c8bd1 avec [ce témoin](evidence/m03-gap.py.txt). Les identifiants natifs ne sont pas tous représentables par la grammaire de M02 et un avis à l’origine du temps propose encore A alors que son échéance est déjà impossible.

- À l’entrée du contrôleur S01/S02, préparer un `Frame` gelé depuis les preuves externes. Le digest inclut projet, locataire, identité de photographie, objectif versionné avec unités et priorités, graphe, états attendus, coûts payés et immobilisés, réserve, horloge, décisions obligatoires et exclusions. `completed` doit provenir d’un reçu indépendant, jamais du seul statut. Chaque preuve de valeur conjointe lie son ID à `(fingerprint(frame), groupe, delta, reçu primaire)`. Le montant est signé et les doubles comptes sont refusés.
- Sur une connexion dédiée, déjà ouverte en lecture seule et `query_only`, fournir la fonction `project_graph` exacte, la référence gelée et `attest` du contrôleur. Elle doit confirmer l’empreinte au début et à la fin sur preuves actuelles ou renvoyer False si STOP, None si inconnu. Ne jamais utiliser le double des tests en production. Le contrôle `data_version` compare la même connexion avant et après la transaction et après le calcul. Un changement annule le résultat, même s’il vient d’une autre tâche. L’égalité ne prouve aucune fraîcheur ni exclusion ultérieure. Le lecteur fermé historique ne satisfait pas ce contrat.
- Comparer graphe et états avant toute traduction. Le codage T00… est local au calcul, la réponse restitue les identifiants d’origine. Conserver les acquis vérifiés, isoler les tâches incertaines et leurs descendants. L’indépendance doit être attestée et le budget des claims incertains déjà retenu. Un parent invisible, une obligation incertaine ou un couplage bloqué empêchent la sélection. Marges de dépendances sous capacité parallèle illimitée, portefeuille exact en série jusqu’à 14 cartes. Au-delà, diagnostic de graphe seul. L’avis ne réserve ni ne lance rien. Repli par suppression du raccord, sans modification de la base.
- Lancer `python3 -I -B board_trial.py` en clone complet pour le nouveau raccord. [Neuf résultats](evidence/board.log) et [sorties détaillées](evidence/board.json) sur le DDL c76b9e8 et le lecteur 1c0370c complets, SQLite WAL sur fichiers jetables, données, périmètres et attestations synthétiques. T2 ajoute le prérequis, T5 conserve B, T7 immobilise deux unités et ne rejoue pas le travail sans reçu, T11 ramène la valeur réalisable de 12 à 4. Une écriture concurrente donne UNKNOWN. Aucune intervention sur un board réel.
- [Coûts de la composition initiale](evidence/board-before.json) par `python3 -I -B measure_board.py`. Le même calcul de référence est effectué deux fois pour lier l’avis à la preuve. Ce coût justifie une correction ciblée. Les lectures échauffées excluent l’ouverture de connexion et le prix des attestations réelles.

### Coût évité

La [mesure après correction](evidence/board-after.json) montrait une régression possible sur trois cartes, de 334 à 503 µs. Pour contrôler le bruit, [compare_board.py](compare_board.py) alterne douze passages AB/BA sur la même connexion et compare la réponse complète à celle du commit df47642. [Résultats appariés](evidence/board-paired.json), médianes de temps écoulé en µs.

| Cartes | Ancien | Réemploi du calcul | Passages plus rapides sur 12 |
|---:|---:|---:|---:|
| 3 | 511,33 | 446,76 | 10 |
| 10 | 5 698,75 | 3 125,38 | 12 |
| 14 | 93 704,66 | 48 085,80 | 12 |

Sur le même appel, réutiliser seulement la référence calculée localement. Aucun cache intermission. Les neuf [scénarios de raccord](evidence/board-after.log) rendent le même JSON à l’octet près. [77 tests en composition](evidence/unit-board.log), incluant les neuf tests F29 désormais importés depuis le paquet entier. Les [diffs avec raccord de graphe](evidence/patches-board.log) sont amovibles. Le lecteur M03 reste fourni par son titulaire. Ces micro-mesures sur trois tailles ne démontrent ni gain de durée d’une mission, ni qualité du jugement d’un modèle.
