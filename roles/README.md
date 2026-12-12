# Rôles et responsabilités
Un rôle est une responsabilité attribuée pour une mission, non un agent permanent. Une même IA peut tenir plusieurs rôles séquentiellement, mais ne peut pas prétendre à une revue indépendante de son propre travail. Une revue indépendante non disponible est UNKNOWN, pas PASS.

| Rôle | Responsable de | Interdit |
|---|---|---|
| OWNER | objectifs, enveloppe, frontières sensibles, recette utilisateur | aucune autorité ne prouve automatiquement une qualité technique |
| COORDINATEUR | lots, attribution, dépendances, consolidation ETAT.md | s'auto-attribuer une preuve ou modifier le mandat |
| BA | besoins, SFD, règles de gestion, acceptation et traçabilité | modifier les critères pour faire passer un résultat |
| ARCHITECTE | alternatives, ADR, contraintes et interfaces | ajouter des composants sans valeur démontrée |
| BUILDER | code dans son périmètre, correction minimale, tests | auto-promouvoir ou toucher au périmètre d'un autre agent |
| QA | stratégie, tests exécutés, recette technique et régression | confondre test prévu et réussi, changer le code de sa cible en revue |
| RESEARCHER | sources primaires, comparaison, contre-exemples | installer ou activer une solution non admise |
| ASSISTANT | sous-tâche attribuée, reçu, poursuite dans sa plage | écrire ETAT.md, recompter le travail ou s'emparer d'une autre plage |
| REVIEWER | challenge distinct, SHA/diff/preuves, verdict borné | signer une indépendance fictive ou promouvoir un résultat inadmissible |

Lire le mandat individuel, les skills indiquées, et AGENTS.md. Aucun rôle ne possède automatiquement une clé, une permission GitHub ou une autorité de déploiement.
