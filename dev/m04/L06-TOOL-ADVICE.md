# L06 — avis par outil, pas seulement un comptage

**Avis :** le dossier décrit cinq outils et leur recette historique. Il ne prouve pas qu’ils fonctionnent aujourd’hui dans le service. Ne pas annoncer leur mise en service. D’abord, faire vérifier `git.source` sur une demande admise, au commit exact, avec un reçu distinct.

| Outil | Exigence | Livraison | Test consigné dans le journal historique | Usage réel / actuel |
|---|---|---|---|---|
| git.manifest | Lire le manifeste au commit exact | Déclarée pour le lot | Manifeste/source exacts | Non établi / non vérifié |
| git.source | Source déclarée au commit exact | Déclarée pour le lot | Source exacte, refus de source inconnue et de commit obsolète | Non établi / non vérifié |
| python.syntax | Vérifier sans exécuter | Déclarée pour le lot | Syntaxe sans exécution | Non établi / non vérifié |
| task.verify | Relire la preuve sans écriture | Déclarée pour le lot | Vérification et état sans écriture | Non établi / non vérifié |
| project.status | État d’un seul projet | Déclarée pour le lot | Vérification et état sans écriture | Non établi / non vérifié |

Les cinq lignes sont des **annotations d’un seul journal**, pas cinq exécutions. Origines : [R01 et R02 et R03, note métier relue, lignes 7–9](https://github.com/fahimahmedb/JARVIS/blob/6cacc5a2b7dee914cb9aca1b2e46edb518f4d417/dev/m04/plans/L06-lecture-sourcee.md#L7-L9) ; [cartes M04](https://github.com/fahimahmedb/JARVIS/blob/b707378804efada0a170d887d1b0de97afe707f9/dev/m04/EVIDENCE-CARDS.md) ; [contre-factuel Atlas](https://github.com/fahimahmedb/JARVIS/blob/3d870c02525af828349b4a08469468515058e240/dev/m04/ATLAS-NATIVE-DECISION.md). Aucune de ces références ne donne le droit de rouvrir le dossier.

**Exécuté :** [sortie JSON de l’avis et de la contre-épreuve](evidence/l06-tool-advice.json), 4/4. Une preuve fictive distincte contredit le refus d’un commit obsolète : l’avis devient une abstention sur `git.source`, la priorité devient la réconciliation. Les autres lignes ne changent pas, et l’usage reste non établi. Présenter cinq compteurs ou une note modifiée à la place du texte exact ne donne aucun avis. La CLI ne délivre que l’historique ; la contre-épreuve a son mode distinct et ne doit pas être publiée comme résultat du lot réel.

**Minimum à valider avec M03 / M05 avant de rattacher un avis à une vraie remise :** un ticket d’avis distinct du comptage, relié côté serveur au grant, au bail et au reçu de la même tentative ; une source de justification admise indépendamment ; par outil, étape/statut, constat court, alias public résoluble sous autorité du destinataire, groupe de preuve et indication de portée (historique, test ou usage daté dans l’environnement visé). Ne rendre à l’iPhone ni pin de demande, ni identifiant interne, ni chemin, texte source ou créance d’exécution. Pour une preuve manquante ou contradictoire, rendre « non établi » ou une abstention et une prochaine action. Aucun changement de format M03 signé par ce travail.

Rejeu : `M04_L06_REVIEW=l06-derived-note.md python3 -B -m unittest -v dev.m04.test_l06_tool_advice`. Pas d’Oracle, Qwen, corpus réel ni certification de gain Astra.
