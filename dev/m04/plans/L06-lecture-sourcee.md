# Lot 06 — ce qui est livré, ce qui ne l’est pas

**Réponse courte :** le dossier **documente la livraison de cinq outils locaux en lecture seule et consigne cinq tests ciblés réussis à l’époque**. Il n’atteste **ni un terminal général, ni le web, ni le navigateur, ni des accès réels activés**. La livraison maintient ces capacités hors du lot testé et soumises à L11.

| Question | Ce que les pièces permettent de répondre | Preuve |
| --- | --- | --- |
| Quels outils sont prévus dans L06A ? | Lire le manifeste Git et une source au commit exact, vérifier la syntaxe Python sans exécuter le code, relire la preuve d’une tâche, consulter l’état d’un seul projet. Le périmètre est celui d’une autorisation applicative, pas celui d’une identité d’exécution authentifiée ni d’un bac à sable OS. | [SFD, contrat et critères](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/docs/lot-06/03_SFD.md#L2-L3) |
| Qu’est-ce qui a effectivement été vérifié ? | Cinq tests ciblés figurent comme réussis dans le journal : manifeste/source exacts, schéma et droits applicatifs, état et vérification sans écriture, syntaxe sans exécution, refus de source non déclarée ou de commit obsolète. La livraison cite exactement le SHA-256 de ce journal : c’est **une même preuve**, et non deux exécutions indépendantes. Cette lecture ne rejoue pas les tests. | [livraison et empreinte](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/evidence/lot-06/DELIVERY.md#L2), [journal archivé](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/evidence/lot-06/tests-focused.log#L1-L10) |
| Le terminal général, le web, le navigateur, l’exécution et les accès réels sont-ils validés ? | Non dans ces pièces : L06B est annoncé comme bloqué jusqu’à qualification L11. Un outil prévu dans la roadmap n’est pas un outil activé. Ces documents ne disent pas, à eux seuls, ce qui tourne aujourd’hui ni si la boucle Hermes–Qwen est actuellement qualifiée. | [limites de la livraison](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/evidence/lot-06/DELIVERY.md#L2), [condition L11 dans la roadmap](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/ROADMAP.md#L12) |

## Règle de lecture à conserver

1. **Exigence → contrôle → usage** : une spécification permet de dire « prévu », un résultat de test daté permet de dire « testé dans ce périmètre », et une preuve d’exécution du service est nécessaire pour dire « lancé et opérationnel ». Un type de preuve ne remplace jamais le suivant.
2. **Recouper, pas compter les mentions** : rattacher le journal à la livraison par son empreinte. Les deux pièces qui le mentionnent ne rendent pas le test indépendant. Des mentions de `L06A` ou `L06B` non recherchées dans les autres pièces restent inconnues, jamais « absentes ».
3. **Ne pas confondre portée et actualité** : les termes retenus éclairent ce lot et ce commit. Une conclusion d’activation exige une preuve plus récente et d’une autre nature, pas davantage d’occurrences de « qualification ».

**Contrôle M04 et relecture indépendante M06 :** les références LF ont été comparées aux octets au commit `f4c015a33d55eaba33e0dae5d721d2738740f29a`. Le SHA-256 du journal correspond à celui cité par la livraison. Cinq lignes de tests distinctes et un bilan `OK` ont été relevés. Ce brief est une lecture de préparation DEV à partir des documents épinglés, distincte du [plan de capture](L06-capture-f4c015a.json). Il n’est ni un reçu du service, ni une revue sémantique indépendante, ni une preuve de fraîcheur distante ou de production. Aucun accès opérationnel, bail ou modèle n’a été utilisé.

Pour refaire un contrôle littéral sur une capture de confiance déjà autorisée, voir [la commande unique M03–M04–M06 et ses limites](https://github.com/fahimahmedb/JARVIS/blob/07dad8420873d9a1ba7ab33021e3a6adf5ac9e3e/dev/m03/MANUAL_REVIEW_HANDOFF.md).

Les mêmes niveaux de preuve sont proposés comme [cartes reproductibles M04, sur la chaîne M03–M04–M06](https://github.com/fahimahmedb/JARVIS/blob/b707378804efada0a170d887d1b0de97afe707f9/dev/m04/EVIDENCE-CARDS.md).
