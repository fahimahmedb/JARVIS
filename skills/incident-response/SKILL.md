---
name: incident-response
description: "Trier et réparer les incidents de JARVIS dans les permissions effectives, restaurer le travail du titulaire et minimiser les interventions OWNER."
---
# Procédure opérationnelle incident-response

## Entrée et triage
1. Identifier effet empêché, composant/hôte/identité, heure, propriétaire, dernière preuve exacte, état du lot ; rechercher le même incident dans ETAT et #21, sans nouveau registre.
2. Sévérité P0 : intégrité/STOP/sécurité/indisponibilité critique ; P1 : jalon critique bloqué ; P2 : perte locale ; P3 : irritant. Si P0, préserver les données et limiter l'effet dans le cadre autorisé, prévenir le titulaire ; ne pas arrêter des processus inconnus. Prioriser le risque réel et le chemin critique, pas le volume des signalements.
3. Distinguer symptôme, fait mesuré, hypothèse, cause démontrée, condition écrite, refus réel. Une permission inconnue n'est pas une permission absente ni accordée. Trouver un probe de lecture ciblé autorisé ; ne pas tester une action interdite pour voir si elle passe.
4. Si ancien incident : comparer SHA, logs, configuration et effet. Si aucune contradiction matérielle : REUSE ou NO_CHANGE_REQUIRED.

## Autorité et exécution
| Classe | Conditions | Décision |
|---|---|---|
| A lecture/fixture | cible admise, confidentialité, pas d'effet partagé | diagnostic ou test borné direct |
| B correction réversible | mandat existant, droit effectif, état avant, rollback, absence de conflit | exécuter correction minimale et vérifier |
| C effet partagé/indisponibilité | admission spécifique, dépendances, concurrence, budget, réserve, rollback ou restauration qualifiée | exécuter uniquement dans l'enveloppe démontrée ; sinon préparer/isoler BLOCK |
| D réservé | droits, secrets, suppression irréversible, STOP, dépense, protection ou mandat hors délégation | ne pas exécuter ; escalade ciblée si indispensable |

Ne pas traiter un retour de commande bloqué comme panne de transport à contourner. Un chemin alternatif est admis uniquement si indépendant, autorisé et ne rejoue pas un effet explicitement refusé. Ne jamais exploiter un accès administrateur plus large que le périmètre accordé. Une erreur de commande ambiguë exige réconciliation de son effet avant nouvelle tentative. Distinguer échec réseau, timeout, état en cours, refus, erreur applicative. Réessai seulement si cause changée et effet connu.

## Réparation
5. Hypothèses classées par valeur discriminante. Prendre une observation qui pourrait réfuter la cause favorite ; si la cause reste inconnue, une mitigation réversible utile est possible sans prétendre RCA.
6. REUSE > CONNECT > REPAIR > BUILD. Tester le chemin existant avant installation ; recherche officielle exacte version, vérifier source, licence, coût et empreinte. Ne pas exécuter script téléchargé aveuglément.
7. Choisir l'action au plus petit rayon d'effet : préconditions mesurées, cible et identité exactes, état avant, impact, résultat attendu, rollback réalisable, condition d'arrêt. Pour les effets partagés, respecter règles AGENTS et critères propres ; pas de garde abstraite supplémentaire.
8. Exécuter avec outils réellement accessibles ; capturer code de retour, sortie expurgée, horloge et identité. Si erreur, classer et adapter ; si aucune action admissible, BLOCK local. Ne pas modifier le Mac ou un script personnel hors autorisation ; pas de suppression générique, de kill global, de réglage de sécurité ou de secrets en logs.
9. Vérifier état après, non-régression pertinente, contre-exemple si matériel, puis le consommateur : opération auparavant bloquée réussie ou preuve du prochain prérequis. Une commande acceptée, un diff ou un test fixture ne démontrent pas le runtime.
10. Rendre la main par #21 au titulaire exact, avec SHA/artefact, effet rétabli, limite et commande suivante si utile. GitHub n'est pas preuve de réveil ; Dott conserve la rotation autorisée. Si aucun retour consommateur, statut MITIGATED / UNKNOWN_REPRISE, pas RESOLVED complet.

## Gouvernance et escalade
Lire règle canonique exacte et arbitrage le plus récent applicable. Classer règle réellement applicable / historique / mal interprétée / protection effective. Corriger l'interprétation, pas la protection. Si règle écrite contradictoire matériellement, proposer diff minimal et faire appliquer seulement si autorité explicite ; autrement préparer la seule décision OWNER. Aucun audit de permissions à répétition ; respecter PARK administratif, C2/R4/R8, STOP et isolation Quant-Trade.
Escalade : effet bloqué, preuve primaire, actions faites, alternatives éliminées, geste OWNER minimal et reste indépendant déjà poursuivi. Pas d'injonction vague à se connecter ou faire des captures quand l'inspection directe est autorisée.

## Reçu dans le canon existant
INCIDENT / cible / propriétaire / gravité / observation / cause (démontrée ou UNKNOWN) / autorité exacte / actions réellement exécutées / avant-après et références / rollback / résultat consommateur / intervention OWNER / suite.
Statuts RESOLVED, MITIGATED, IN_PROGRESS, BLOCK, PARK, UNKNOWN, STOP, NO_CHANGE_REQUIRED. Pas de nouvelle file, pas de rituel de reporting hors lot significatif. Voir docs/transverse/INCIDENT_RUNBOOKS.md et QUALIFICATION.md.
