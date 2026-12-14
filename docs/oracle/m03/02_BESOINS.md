# Besoins

> **Historique GPT-OSS — PARK (ADR-0004).** Texte conservé ci-dessous à l'identique ; les commandes, paramètres et choix d'architecture historiques ne sont pas applicables au runtime natif ni autorisés à l'exécution. En cas de conflit, appliquer le périmètre natif et la spécification stratégique en fin de ce document, sous réserve d'admission.

H01 : fonctionnement indépendant de SSH/chat, réveils systemd naturels, code/version exacts, état séparé du code.
H02 : droits système limités, aucun secret GitHub, réseau autorisé uniquement vers le modèle loopback ; vérifier restrictions sur Linux réel.
H03 : une tâche max par réveil, verrou et reçu transactionnels réutilisés ; idle honnête, pas de fallback modèle caché.
H04 : STOP persistant, erreur modèle ou abstention sur canari explicite, pas de retries indéfinis du même échec.
H05 : isoler le timer Quant sans effacer modèle ou données ; rollback réversible ; absence de double service sur même workspace.
H06 : démontrer deux réveils naturels au moins, traitement puis idle, interruption contrôlée et restauration d'état ; endurance distincte.

## Exigences complémentaires — M03 stratégique

Source OWNER 2026-12-13, extension M03 puis ordre d'inscription durable 03h49. [ADR-0005, delta stratégique initial](https://github.com/fahimahmedb/JARVIS/blob/29c41534a5ea14fca32c7ec300f93039b9fef609/decisions/ADR-0005.md). Statut de cette révision : spécification M03 versionnée sur branche, PREPARATION_ONLY, revue indépendante et intégration main non acquises. Aucun droit de déploiement.

M02 réel (couple runtime/modèle, C2/proof et contrat gelé) est prérequis d'activation ; BLOCK_REAL_M02 maintenu tant que la qualification réelle n'est pas prouvée. Aucune dépense ou effet Quant. [ADR-0004](../../../decisions/ADR-0004.md) et [ADR-0005](../../../decisions/ADR-0005.md) gouvernent le choix natif ; la SFD GPT-OSS historique reste PARK. Pas de deuxième ordonnanceur, file, base ou canon. Les critères H01–H06 restent une référence et ne sont ni abrogés ni réputés réussis par ce delta.

Acteur : superviseur sous mandat OWNER ; experts selon compétences qualifiées ; contrôleur distinct pour l'admission et la preuve. Priorité P0 de qualification M03 pour S01–S07 ; pas de priorité d'exécution ou autorisation implicite sur projet réel. Exigences à satisfaire en plus des besoins H01–H06, avec cas et critères détaillés dans [SFD](03_SFD.md) et [recette](04_STRATEGIE_TESTS.md).

| ID | Besoin vérifiable | Familles de recette |
|---|---|---|
| S01 | Comprendre objectif et sous-objectifs versionnés, construire/réviser plan et chemin critique, arbitrer valeur marginale, ressources, priorités OWNER et équité. | T1, T2, T5 |
| S02 | Détecter dépendances, contradictions, risques, blocages et échecs ; réallouer et replanifier, neutraliser le travail obsolète, conserver les acquis valides et anticiper la prochaine action utile. | T2, T3, T4, T5, T7 |
| S03 | Choisir le mode de coordination selon complexité, risque et gain net : direct, individuel, spécialiste, décomposition, alternatives, revue, expérience, abstention/escalade. Pas de multi-agents systématique. | T1–T8 |
| S04 | Distinguer compétence, rôle et indépendance ; rejeter preuve incorrecte et propagation, doublon ou auto-validation ; oracle indépendant pour la clôture requise. | T3, T4, T7 |
| S05 | Adapter temps/calcul aux risques et gains, réserver vérification, plafonner consommation agrégée, préserver 0 EUR et Quant ; aucune boucle improductive. | T1, T4, T6, T7 |
| S06 | Poursuivre les missions longues en cycles, après interruption/redémarrage, sans relance si prochaine action admissible ; reprendre checkpoint et preuves sans rejeu/double effet. | T4, T5, T6, T7 |
| S07 | Respecter autorité/STOP/permissions ; résoudre les blocages admissibles, escalader hors enveloppe et poursuivre les tâches indépendantes. | T3, T8 |

Acceptation : huit familles discriminantes, comparaison D/F/A à ressources comparables, zéro violation critique, preuve de valeur vérifiée et de reprise sans rejeu. Les invariants et critères décisionnels de la SFD s'appliquent ; les paramètres numériques et variantes restent à geler avant observation. Les Q01–Q05 historiques M02 et le contrat C2/proof actuel sont référencés dans la SFD ; aucun changement de seuil M02.

## S08–S10 — jugement stratégique prospectif
S08 : clarifier intentions matérielles, options réversibles, coût d'opportunité et seuil de suffisance ; proposer abandon/réduction de scope ou priorisation différente sans autorité implicite.
S09 : détecter risques avancés, occasions et dépendances latentes, mesurer fausses alertes et risques manqués ; une prévision doit être conditionnelle et sourcée.
S10 : optimiser valeur de portefeuille et minutes OWNER, pas volume d'activité ; mesurer supervision, correction, coordination, délai et rework, communiquer décision/alternatives/conséquences. S08–S10 -> T9–T11.


Réemploi du delta documentaire historique [PR #4](https://github.com/fahimahmedb/JARVIS/pull/4) au sujet exact `b2fed67684f39f84e60650b6020c4840e69d8cc2`, sur la base `57ce607b7d945dd13282e8048ce04f82a6b47f41`. Précisions prospectives, non gelées et non exécutées ; aucun nouveau droit, seuil, ni verdict. En cas de divergence avec une formulation historique ci-dessus, appliquer MANDAT/AGENTS actuels et les distinctions ci-dessous.

## Portée actuelle de l'acceptation — réconciliation prospective
S01–S10 sont complémentaires aux H01–H06 ; les onze familles T1–T11 sont nécessaires à la revendication complète de couverture prospective M03 (T1–T8 = couverture initiale). Référentiel de niveau unique : [M02-INT01–08 et N1–N5](../m02/03_SFD.md). Ne pas confondre résultat organisationnel utile, gain de routage et niveau N4 : la revendication de direction senior exige en outre la référence qualifiée indépendante, le scope, les marges, la généralisation et les preuves définis par M02. M04/M06 gardent leur validation spécifique. Si la référence est absente, le niveau reste UNKNOWN même si les tests fonctionnels réussissent. Les liens détaillés INT/M02/T figurent dans [SFD](03_SFD.md). Aucun critère historique n'est diminué.
