# M02 — TI02, contrat synthétique de comptabilité du coût complet

Date : 16 décembre 2026  
Statut : PASS_SCOPE_M02_TI02_SYNTHETIC_FULL_COST_LEDGER / UNKNOWN_REAL_METHOD_VALUE / PARK_RUNTIME_QUALIFICATION

## Objet et périmètre

Lot evidence-only distinct des réexécutions statistiques antérieures. Il formalise la comptabilité complète des méthodes adaptatives : coût du routage, estimation de difficulté et vérificateurs inclus, sans confondre CPU, temps mur, temps humain, tokens et mémoire.

Sources canoniques relues :
- ETAT.md, blob 0d623700e2e41e6c0e614b9c7da96c9fe708ac11.
- MANDAT.md, blob 7e70cc8ad2c11bf31135ba49f27c8f24862b2224.
- AGENTS.md, blob cc8adf9ab5ba620f242f64898aee50464778d1fc.
- docs/oracle/m02/02_BESOINS.md, blob 2fc4a35ce451dc95433289043df7932acb2cdc74.
- docs/oracle/m02/03_SFD.md, blob 1cadef94e86a5cd04505f11bfc88dbaf8e52b72f.
- docs/oracle/m02/04_STRATEGIE_TESTS.md, blob c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0.
- Réexécution antérieure TI CPU/valeur métier, reçu blob 2c179b8a17e9f37735fc6cb0d16c72b401ac6d61, consommé sans rejeu.

Base de branche : main @ f0c27834ae63bc7f685e2bde8942ed03d61c0b6e.

C2 demeure STOP / NON_EXECUTED. Aucun estimand, seuil, poids, corpus final, oracle historique, droit ou admission n'est modifié. Aucun lot masqué ou refusé n'a été consulté ou rejoué.

## Contrat synthétique contrôlé

- Chaque run consigne explicitement dix postes : estimation de difficulté, routage, planification, génération, appels outils, vérification, retries, I/O mémoire, supervision humaine et rework.
- Chaque poste doit avoir un reçu, y compris lorsqu'il n'a pas été exécuté ; un poste omis ne peut pas être traité comme un coût nul.
- Tokens entrée/sortie, CPU, temps humain actif, appels outils et coût externe sont additionnés à partir des postes et rapprochés du total.
- Temps mur end-to-end et RSS peak sont mesurés séparément ; ils ne sont pas obtenus par addition naïve des durées ou des pics des composants.
- La comparaison direct/adaptatif est appariée sur mission, modèle, runtime, template, prompt, corpus, permissions et plafonds identiques.
- Les plafonds portent sur les totaux, non sur la seule génération. Tout dépassement bloque.
- Qualité et coût restent séparés ; CPU inférieur avec temps humain supérieur ne devient pas automatiquement un gain net.
- Fallback, réseau, coût externe non nul et score global compensatoire sont refusés.
- Aucun estimand primaire, poids, marge ou seuil de performance n'est sélectionné par ce lot.

## Test prévu et exécution réelle

Script challenge.py : 12 100 octets, SHA-256 e09f14e01e63cd687562aa407d64761c75113bd07b79012e1d8cf080df4d29b1.
Commande : python3 challenge.py.
Environnement : CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.
Journal run.log : 453 octets, SHA-256 d71f2005fba8402cc60b5458ce54fe9b243fc70ceb517d0f6ef017309c133651.

Résultat réellement exécuté : 20/20 dispositions attendues et 7/7 mutations adverses rejetées, exit 0.
Les cas couvrent postes manquants, désaccords arithmétiques, budgets CPU/wall/RSS, coût externe, fallback/réseau, juge modèle seul, plafonds inégaux, identité ou stratégie modifiée, score global et CPU inférieur avec davantage de temps humain.

## Relation aux résultats antérieurs

Le reçu primaire antérieur TI CPU/valeur métier a été relu, non rejoué. Il établit déjà que moyenne des réductions relatives et ratio des sommes répondent à deux estimands différents ; un gain CPU peut coexister avec 44 heures humaines supplémentaires ; un gain agrégé peut masquer une régression familiale. Le présent lot n'altère ni ces calculs ni leurs conclusions. Il ajoute seulement un contrat de comptabilité des coûts de routage, estimation, vérification, outils, mémoire, reprises et supervision.

## Challenge et limites

Les sept mutations adverses rejettent : omission du routage, omission des vérificateurs, total CPU limité à la génération, omission du temps humain, dépassement CPU masqué, fallback accepté et score compensatoire accepté.

Le témoin est une validation d'algorithme de comptabilité sur données synthétiques. Il ne prouve aucun coût réel d'Hermes/Qwen, aucune économie CPU ou humaine, aucun gain métier ni aucune efficacité de routage. Les reçus des composants sont synthétiques. Les valeurs d'exemple ne sont pas des budgets ou seuils approuvés.

UNKNOWN_REAL_METHOD_VALUE ; PARK_RUNTIME_QUALIFICATION. Une comparaison réelle requiert une admission, un corpus commun et des traces backend fiables par composant, puis l'application du protocole et des estimands préenregistrés. Ce lot n'autorise aucun lancement.

## Non-actions et décision

Aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, Oracle, Quant, corpus final, holdout, projet réel, permission, service, coût, activation, merge ou patch produit n'a été utilisé ou modifié. Aucun seuil ou estimand n'a été changé. Aucun ETAT.md n'a été modifié : consolidation réservée au coordinateur. Aucun reviewer indépendant ni APPROVE formel n'est revendiqué ; branche evidence-only non fusionnée. C2 reste STOP / NON_EXECUTED.
