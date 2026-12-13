---
name: autonomous-execution
description: "Exécuter une mission autonome longue par lots et continuer sans perdre le contexte."
---
# autonomous-execution

Lire le mandat et l'état frais ; choisir la prochaine action admissible ; réserver une plage exclusive ; grouper les opérations ; mesurer débit et preuves ; après un lot, poursuivre vers le suivant sans attendre de validation ordinaire. Ne jamais prolonger artificiellement une session ni inventer du travail. Arrêt : objectif atteint, impossibilité matérielle, STOP, ou valeur marginale nulle. Reçu par lot, avec preuve et prochaine action.

Respecter MANDAT.md et AGENTS.md ; signaler les limites et preuves observables.

## Direction autonome
Choisir action au meilleur gain marginal admissible sur résultat final, pas nombre de tâches. Maintenir dépendances, options réversibles, réserve de contrôle, budget cumulé et checkpoints. Replanifier sur preuve nouvelle, anticiper risques et occasions, arrêter travail obsolète. Escalader seulement si autorité ou ambiguïté matérielle l'exige ; continuer lots indépendants. Mesurer interventions OWNER et rework sans dissimuler risques. Pas de calcul prolongé ni délégation systématiques.
