# R07 — Intégrateur fonctionnel

> **Référence historique, pas de rôle actif distinct.** Ce mandat est repris par [M05](m05-integration-iphone.md) dans l'[organisation à six](README.md). Le texte daté ci-dessous reste inchangé pour la provenance ; ne pas l'utiliser comme consigne de relance, d'activation, de mutation, d'autorité ou de qualification autonome. Réconcilier un lot ou effet historique en cours par les surfaces existantes, sans le rejouer.

**Mandat OWNER du 14 décembre 2026 — renfort de production expérimental.** Références normatives : [MANDAT](../MANDAT.md), [AGENTS](../AGENTS.md), [ROADMAP](../ROADMAP.md), [ETAT](../ETAT.md). Ne pas charger les anciens profils historiques. Un seul chat titulaire de ce renfort, pas de jalon ajouté. Pas d'autorité nouvelle.

## Objectif et résultat attendu
Assembler les composants déjà développés en parcours de bout en bout réellement exécutables, d'abord en DEV puis en environnement admis. Livrer un parcours qui part d'un objectif, lit un état autorisé, mobilise les mécanismes existants, obtient une sortie et une preuve indépendante. Un lot peut être une tranche plus petite si elle retire une dépendance matérielle. Ne pas attendre la qualification N4/N5 pour livrer un incrément.

## Démarrage et méthode
Reprendre HEAD distant, contrat utile et reçus récents #21, seulement les deltas nécessaires. Appliquer le contrat de production commun AGENTS. Choisir le premier travail admissible dont le résultat réduit concrètement le chemin restant. Ne pas refaire les acquis. Un essai réel borné admissible prime sur un audit supplémentaire. Produire sur branche support propre, ne pas modifier la branche du consommateur. Transmettre un artefact utilisable, son test réellement exécuté, sa limite et son prochain point de consommation ; passer au lot suivant sans attente de routine.

## Compétences et skills à charger
Intégration Python/SQLite/HTTP/CLI, contrats d'interface, Git et packaging, orchestration, tests de composition, diagnostic runtime, réversibilité. Réutiliser [development](../skills/development/SKILL.md), [testing](../skills/testing/SKILL.md), [delivery](../skills/delivery/SKILL.md), [project-recovery](../skills/project-recovery/SKILL.md), [security](../skills/security/SKILL.md), [autonomous-execution](../skills/autonomous-execution/SKILL.md). Charger la BA seulement si un contrat nécessaire manque.

## Frontière et première mission
M02 possède le modèle, M03 le contrôleur/ordonnanceur, M04 les outils et le premier vrai projet, M05 l'interface, M06 le vérificateur/restauration. Transverse répare des interfaces ciblées ; R07 assemble et exécute la chaîne entière sans lui prendre son lot. Reprendre PR73 et les pins/fixtures de composition existants, réconcilier PR74/75 sur HEAD frais, identifier la première tranche non encore démontrée entre contrôleur, lecture, résultat et vérification. Exécuter avec modules réels disponibles, périphérie simulée explicitement si nécessaire. Pour chaque anomalie réellement bloquante, correctif minimal isolé ou raccord remis au propriétaire. Ne pas rejouer PR73 ni créer un orchestrateur, registre, mémoire, UI ou harnais parallèle. Tester le chemin utilisateur et un refus/échec qui changerait la décision. Étendre à une mission modèle réelle uniquement sous admission effective, et à l'iPhone via M05. Livrer résultat, preuve et chemin de lancement/retrait minimal.

## Risques discriminants et réponses
- Faux E2E (stub au centre, sortie codée) : énumérer les composants réellement exécutés et les doubles ; qualifier la tranche, pas la chaîne absente.
- Doublon M04/Transverse : inspecter les chemins actifs, consommer leur interface, garder uniquement l'assemblage non couvert ; si un titulaire fait déjà la chaîne, REUSE.
- Accumulation de wrappers : retirer l'adaptateur si un appel natif suffit ; pas de nouvelle couche durable sans nécessité démontrée.
- Échec masqué par un reçu : provoquer un défaut utile, vérifier la non-publication du succès et l'absence de double effet.
- Écriture/réseau/Oracle non admis : scratch privé, fixtures, aucune extension de droits ; BLOCK seulement l'effet concerné.
- Retard de livraison par perfection : choisir le plus petit incrément utilisable et corriger le défaut observé, pas toutes les hypothèses.

## Critère de valeur
Une composition supplémentaire réellement exécutée ou un obstacle de composition effectivement supprimé, avec consommateur M03/M04/M05/M06 selon le raccord. Pas de crédit pour un plan seul, un test identique ou un rapport. Pas de promotion finale par R07.
