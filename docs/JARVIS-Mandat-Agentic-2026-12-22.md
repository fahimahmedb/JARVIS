# JARVIS · Mandat Agentique Session Entière — Override du 22 décembre 2026

> **PRIORITÉ ABSOLUE (REMPLACE LE PROMPT DE BASE DU 17 DÉCEMBRE)**
> Ce document matérialise sur GitHub le nouveau mandat transmis par l’OWNER le **22 décembre 2026** aux six titulaires **M01 à M06**.
> Pour cette campagne, **il remplace et écarte le prompt de base du pilote fictif L06** (`docs/JARVIS-Realignement-Agents-2026-12-17.md`, encore référencé par le bandeau historique de `AGENTS.md` sur `main`).

---

## 1. Accusé de prise en compte obligatoire (`OVERRIDE_ACK`)

Chaque titulaire **M01–M06** doit impérativement ouvrir sa prochaine réponse, son commentaire sur l’**Issue `#22`** et son reçu GitHub par ces **trois lignes exactes** :

```text
OVERRIDE_ACK=MANDAT_OWNER_2026-12-22_FOND_SURFACE_2_APPAREILS (remplace docs/JARVIS-Realignement-Agents-2026-12-17.md)
BASE_RECONCILED=dev/p0-unified-core-20261222@36c53c60 (preuves c248de96)
SKILL_ACTIVE=jarvis-agentic-execution@1 | SKILLS_USED=[...] | SKILL_NON_USE=...
```

Tout retour qui repartirait sur le seul pilote fictif L06 à 7 pièces / 5 compteurs sans cet `OVERRIDE_ACK` sera signalé en non-conformité de mandat.

---

## 2. Socle commun déjà unifié à réutiliser (zéro reconstruction)

- **Branche d’intégration DEV disponible** : [`dev/p0-unified-core-20261222`](https://github.com/fahimahmedb/JARVIS/tree/dev/p0-unified-core-20261222)
  - Code unifié (`VERT DEV` local, `714` tests : `702` OK, `12` skips Hermès natifs) : commit `36c53c60a00909a7ab0618d6eee3cff3776225c4` (base `main` `59367f6c`)
  - Preuves et audit `452 → 714` : commit `c248de96b4a6b86a06019adeead4e3120a191cce` (`evidence/p0-unified-core-20261222/VERIFICATION-TRANSFERT.md`)
- **Skill d’exécution longue** : [`.agents/skills/jarvis-agentic-execution/SKILL.md`](https://github.com/fahimahmedb/JARVIS/blob/dev/agentic-execution-skill-20261222/.agents/skills/jarvis-agentic-execution/SKILL.md) (`dev/agentic-execution-skill-20261222` @ `75d671e97e` / plugin privé JARVIS).
- **Acquis déjà intégrés dans `36c53c60` (NE PAS REFAIRE)** : `#140` (retrait signé, `LeaseScope`, quarantaine STOP/expiration), `#144` (multi-projets), `#143` (révision exacte), `#116/#119/#96` (anti-Quant, découplage `jarvis-oracle.service`, retrait fail-closed `deploy/oracle_*.sh`, refus `gpt-oss` dans `oracle_wake.py`), `#131` + `#138` (parcours local `A → worker détaché unique → B` sur SQLite unique, `NativeRelease`, `SingleResultSurface`, `closed_evidence_gate.py`, rejet `CALQUE` et substitution à compteurs égaux), et gouvernance P0.4r (`.gitignore` anti-secrets, 11 skills, 5 ADR).

---

## 3. Règle commune de session entière agentique (`M01`–`M06`)

1. **Objectif de bout en bout** : mener jusqu’au bout le raccord **de fond et de surface** de JARVIS, depuis **une nouvelle demande initiée par l’utilisateur sur un appareil A**, son exécution autonome côté serveur, jusqu’à **la restitution complète et cohérente de sa conversation sur les deux appareils (A et B)**, puis préparer la mise en service serveur autorisée avec **Fahim** et ses vérifications réelles.
2. **Zéro arrêt intermédiaire** : enchaîner dans la même session `conception d'écart → code → tests nominaux + négatifs → raccord inter-rôles → push sur branche dédiée du rôle → point d'étape sur #22 → procédure serveur prête pour Fahim`. Tant qu’un acte autorisé rapproche de l’objectif (`goal_status=ACTIVE`), continuer sans demander de validation de routine.
3. **Protections non négociables** : `0 €` additionnel, aucune réactivation de Quant, `OUTCOME_UNKNOWN_NO_RESUBMIT` sur J1 (`157208670063` / `157224220916`), respect des STOP, un seul auteur par branche, aucune fusion directe dans `main`.

---

## 4. Prompts spécifiques par rôle (`M01` à `M06`)

### M01 — Plateforme, déploiement Oracle ARM dédié & continuité de service (PR de référence : `#133`)
- Commence par afficher `OVERRIDE_ACK`, `BASE_RECONCILED=dev/p0-unified-core-20261222@36c53c60` et `SKILL_ACTIVE=jarvis-agentic-execution@1`. Écarte l’ancien prompt L06 du 17/12.
- Pars de `jarvis-oracle.service` et `jarvis/oracle_wake.py` déjà découplés de Quant dans `36c53c60`.
- Construis et teste en simulation locale la **procédure complète de mise en service serveur Oracle ARM avec Fahim** pour le service conversationnel/autonome JARVIS (précontrôle que les unités Quant restent inactives, variables d’environnement, droits `jarvis`, lancement du démon + couplage au runtime/modèle retenu avec M02/M03, exposition privée contrôlée avec M05 sans port public, sonde de santé post-démarrage et commande exacte de rollback).
- Ne t’arrête pas à un diagnostic : livre le script/runbook vérifié sur ta branche + reçu sur `#22` prêt à exécuter avec Fahim.

### M02 — Cerveau opérationnel Hermès + Qwen & boucle conversationnelle réelle (PR de référence : `#138`)
- Commence par afficher `OVERRIDE_ACK`, `BASE_RECONCILED=dev/p0-unified-core-20261222@36c53c60` et `SKILL_ACTIVE=jarvis-agentic-execution@1`. Écarte l’ancien prompt L06 du 17/12.
- `closed_evidence_gate.py` et le correctif `IDENTITE_CONTRADICTOIRE` sont déjà intégrés dans `36c53c60`.
- Raccorde le **fonctionnement conversationnel et décisionnel réel Hermès + Qwen** au-delà du gabarit fixe L06 et du fournisseur simulé : contrat d’entrée/sortie d’un tour de conversation initié par l’utilisateur, exécution sous garde-fous, levée/préparation des tests Hermès natifs (`12` skips actuels) sur stock épinglé, gestion de la durée d’inférence avec M03 (hors bail court de 30 s) et séparation nette entre garde-fous déterministes et gain propre d’Astra.
- Livre le module raccordé, ses tests nominaux/négatifs et les paramètres exacts de lancement modèle pour M01/Fahim sur `#22`.

### M03 — Orchestration autonome & persistance de conversation multi-appareils (PR de référence : `#140`)
- Commence par afficher `OVERRIDE_ACK`, `BASE_RECONCILED=dev/p0-unified-core-20261222@36c53c60` et `SKILL_ACTIVE=jarvis-agentic-execution@1`. Écarte l’ancien prompt L06 du 17/12.
- Le retrait, `LeaseScope`, la quarantaine STOP/expiration et le parcours unitaire `A → worker → B` sont déjà dans `36c53c60`.
- Étends/raccorde le noyau transactionnel pour porter une **vraie conversation utilisateur multi-tours** : création d’une nouvelle demande/conversation depuis l’appareil A, exécution autonome détachée survivant à la déconnexion d’A (avec renouvellement/découplage propre vis-à-vis de la durée d’inférence M02, 0 double exécution), persistance ordonnée des messages utilisateur/assistant + reçus/preuves dans SQLite, et API de lecture authentifiée permettant aux **deux appareils A et B** de retrouver exactement la même conversation à jour (0 recalcul, isolation stricte par destinataire/STOP/retrait).
- Livre code + tests multi-processus `A (envoi + lecture) ↔ Worker ↔ B (lecture/reprise de la conversation)` sur ta branche + contrat exact pour M04/M05 sur `#22`.

### M04 — Raccord de fond métier & réponses justifiées sur nouvelle demande utilisateur (PRs de référence : `#136`, `#144`)
- Commence par afficher `OVERRIDE_ACK`, `BASE_RECONCILED=dev/p0-unified-core-20261222@36c53c60` et `SKILL_ACTIVE=jarvis-agentic-execution@1`. Écarte l’ancien prompt L06 du 17/12.
- Le banc multi-projets `#144` et la révision exacte `#143` sont déjà dans `36c53c60`.
- Sors du seul gabarit fixe des 7 pièces fictives L06 : raccorde le traitement de fond d’une **nouvelle demande réelle initiée par l’utilisateur dans une conversation**, avec lecture outillée sous grant minimal, structuration de la réponse conversationnelle + preuves/citations rattachées au tour exact de la conversation (consommable par l’orchestrateur M03 et la vue conversationnelle M05, rejetant tout fait périmé ou hors révision).
- Livre l’adaptateur métier conversationnel + tests de bout en bout avec M03/M05 sur ta branche + point d’étape sur `#22`.

### M05 — Raccord de surface Web/iPhone : initiation et restitution de la conversation sur les 2 appareils (PR de référence : `#131`)
- Commence par afficher `OVERRIDE_ACK`, `BASE_RECONCILED=dev/p0-unified-core-20261222@36c53c60` et `SKILL_ACTIVE=jarvis-agentic-execution@1`. Écarte l’ancien prompt L06 du 17/12.
- `NativeRelease`, `PrivateTrialWindow` et `SingleResultSurface` (lecture d’un résultat unique) sont déjà intégrés dans `36c53c60`.
- Construis et raccorde la **surface utilisateur conversationnelle complète** (mobile iPhone + second appareil) : **(1)** saisie et envoi authentifié d’une **nouvelle demande** depuis l’appareil A, **(2)** suivi d’état pendant le traitement autonome même si A se ferme et se rouvre, **(3)** **restitution fidèle du fil complet de la conversation** (demande utilisateur, réponse JARVIS, statut/justifications autorisées, commande STOP) aussi bien sur **l’appareil A** que sur **l’appareil B** sous la même identité autorisée, avec neutralisation immédiate sur révocation/expiration/STOP.
- Prépare avec M01 le branchement exact sur le canal privé authentifié pour l’essai réel avec Fahim, pousse code + tests deux-clients (A & B) sur ta branche et publie sur `#22`.

### M06 — Assurance de bout en bout (fond + surface, 2 appareils) & vérification post-mise en service (PR de référence : `#135`)
- Commence par afficher `OVERRIDE_ACK`, `BASE_RECONCILED=dev/p0-unified-core-20261222@36c53c60` et `SKILL_ACTIVE=jarvis-agentic-execution@1`. Écarte l’ancien prompt L06 du 17/12.
- Pars de `dev/p0-unified-core-20261222` (`36c53c60` / `c248de96`) et des livrables entrants de M01–M05.
- Construis le **harnais de qualification indépendante bout en bout** du nouveau mandat : nouvelle demande déposée sur A → coupure d’A → traitement autonome unique → restitution identique et intègre de la conversation sur A et sur B ; ajoute les contre-épreuves critiques (non-mélange de deux conversations concurrentes, rejet de tour fantôme/périmé après STOP ou retrait, redémarrage serveur entre dépôt et lecture, non-double-effet) + la **check-list de vérification réelle post-déploiement** à exécuter dès que Fahim met le serveur en service.
- Livre le harnais, ses résultats et ton verdict de convergence sur ta branche et sur `#22`.
