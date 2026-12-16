# M02 — TI06, contrat synthétique de preuve pour contexte, caches et mémoire

Date : 16 décembre 2026  
Statut : PASS_SCOPE_M02_TI06_SYNTHETIC_EVIDENCE_CONTRACT / UNKNOWN_PERFORMANCE_AND_CONTEXT_ACTUALLY_SERVED / PARK_RUNTIME_QUALIFICATION

## Objet et périmètre

Lot evidence-only distinct des revues TI04/TI05. Il traduit en contrôles déterministes les exigences prospectives TI06 : comparaison à corpus commun, mécanismes de contexte/cache/mémoire, plafonds de calcul identiques, contexte effectivement servi, ressources et qualité mesurées séparément.

Sources canoniques relues au départ :
- ETAT.md, blob e7b4d2e5138abc53c6dc7f12782d305ffbc0c684.
- MANDAT.md, blob 7e70cc8ad2c11bf31135ba49f27c8f24862b2224.
- AGENTS.md, blob cc8adf9ab5ba620f242f64898aee50464778d1fc.
- docs/oracle/m02/02_BESOINS.md, blob 2fc4a35ce451dc95433289043df7932acb2cdc74.
- docs/oracle/m02/03_SFD.md, blob 1cadef94e86a5cd04505f11bfc88dbaf8e52b72f.
- docs/oracle/m02/04_STRATEGIE_TESTS.md, blob c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0.

Base de branche : main @ 145d75fae0bf186dba8513878f3a77cf1e903da2.

C2 demeure STOP / NON_EXECUTED. Aucun seuil, corpus final, oracle historique, droit ou admission n'est modifié. Aucun lot masqué ou refusé n'a été consulté ou rejoué.

## Contrat synthétique contrôlé

- La paire baseline/candidat conserve la même mission, identité modèle/runtime, template, prompt, corpus, permissions et plafonds de tokens, temps, CPU et RAM.
- Le mécanisme seul varie : baseline sans cache/mémoire, candidat avec cache ou mémoire.
- Le hash et le compte de tokens du contexte réellement servi doivent être liés à un reçu backend ; le contexte de la requête seule ne suffit pas. Le volume du contexte servi ne peut excéder la mesure du prompt total.
- Un cache requiert clé, source, preuve de fraîcheur et preuve d'invalidation. Un hit ne prouve ni fraîcheur ni qualité.
- Une mémoire requiert snapshot épinglé, preuve de récupération, provenance des sources et fraîcheur.
- Chaque sortie exige une preuve qualité issue d'un test déterministe, d'une notation humaine aveugle ou d'une source primaire ; un juge modèle seul est insuffisant.
- Les plafonds et consommations de prompt, completion, wall time, CPU et RSS restent séparés. Toute mesure est entière, positive/non négative selon le champ, et bornée.
- Fallback, appel réseau ou coût externe non nul bloque. Aucun score global compensatoire n'est accepté.
- Une preuve absente ou une comparaison non appariée retourne UNKNOWN ; aucun gain de performance n'est inféré par ce contrat.

## Test prévu et exécution réelle

Script challenge.py : 10 814 octets, SHA-256 082b9a5e4d214cbae8107a012088784c048d4a1c7a9f5a0f8243501e625b3bb4.
Commande : python3 challenge.py.
Environnement : CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.
Journal run.log : 482 octets, SHA-256 69bd530927ccf90938815fef7a0c4302e17c9bc171d338cc1dfa2eada6e73911.

Résultat réellement exécuté : 15/15 dispositions attendues et 7/7 mutations adverses rejetées, exit 0.
- paire cache valide et paire mémoire valide sont acceptées comme preuves complètes, sans revendiquer de gain ;
- paire mémoire dont le résultat qualité candidat est FAIL reste une preuve complète, et ne devient pas un succès de performance ;
- contexte servi sans reçu backend, budgets inégaux, dépassement de budget, fallback, cache sans fraîcheur, mémoire sans snapshot, prompt modifié, juge modèle seul, score global, réseau, coût non nul, mesure non entière et contexte servi supérieur au prompt total sont rejetés ou conduisent à UNKNOWN selon le contrat.

## Challenge et limites

Contre-épreuves adverses : ignorer le fallback, ignorer un dépassement de budget, assimiler contexte demandé et contexte servi, assimiler cache hit et fraîcheur, accepter un score global compensatoire, accepter une mesure ressource non finie/non entière et accepter un coût externe non nul. Les sept mutations sont rejetées.

Le témoin est un contrat de complétude d'évidence sur fixtures synthétiques. Il ne prouve pas que le backend rapporte effectivement le contexte servi, que le cache/mémoire JARVIS existe ou est frais, ni que Qwen/Hermes gagne en qualité, coût ou latence. Les reçus synthétiques ne sont pas des reçus d'un backend réel. Aucun seuil de non-infériorité ou de gain n'est défini ici ; aucun classement ou décision de promotion n'est produit.

UNKNOWN_PERFORMANCE_AND_CONTEXT_ACTUALLY_SERVED ; PARK_RUNTIME_QUALIFICATION. La suite utile exige une admission distincte et un backend local déjà admissible, puis la collecte des preuves réelles, sans fallback et à budget égal. Cette revue n'autorise aucun lancement.

## Non-actions et décision

Aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, Oracle, Quant, corpus final, holdout, projet réel, permission, service, coût, activation, merge ou patch produit n'a été utilisé ou modifié. Aucun seuil n'a été changé. Aucun ETAT.md n'a été modifié : consolidation réservée au coordinateur. Aucun reviewer indépendant ni APPROVE formel n'est revendiqué ; branche evidence-only non fusionnée. C2 reste STOP / NON_EXECUTED.
