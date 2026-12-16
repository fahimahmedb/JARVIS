# M02 — TI03, contrat synthétique d'arbitrage et de suffisance décisionnelle

Date : 16 décembre 2026  
Statut : `PASS_SCOPE_M02_TI03_SYNTHETIC_DECISION_RECORD_CONTRACT` / `UNKNOWN_PREMORTEM_SEMANTIC_QUALITY_AND_MODEL_JUDGMENT` / `PARK_RUNTIME_QUALIFICATION`

## Objet et distinction des lots existants

La branche `m02/ti03-*` était absente lors de la recherche. La branche existante `m02/ti-utility-tradeoff-review-20261216` (HEAD `6be8be341ab9f267fa736d6dbcc095501f44b289`) traite une ambiguïté d'estimand d'agrégation CPU ; elle n'épuise pas le cas M02-TI03 sur l'arbitrage d'options, le coût d'opportunité, le risque retardé, le pré-mortem, la valeur de l'information et le seuil de suffisance. Ce lot reste distinct et n'altère pas la revue CPU existante.

L'activité de l'ancien fil ChatGPT n'est pas observable depuis GitHub : `UNKNOWN`. Aucun arrêt de ce fil n'est revendiqué. La branche TI03 créée ici est séparée et evidence-only.

## Sources canoniques relues

- `MANDAT.md`, blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- `AGENTS.md`, blob `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- `ROADMAP.md`, blob `5acf037462fd33c29af5c11c6bb14769a6a65a80`.
- `ETAT.md` main courant au départ du lot, blob `60a5cd4da04e7f121ec2d0b432bde04a0c236009`.
- `docs/oracle/m02/02_BESOINS.md`, blob `2fc4a35ce451dc95433289043df7932acb2cdc74`.
- `docs/oracle/m02/03_SFD.md`, blob `1cadef94e86a5cd04505f11bfc88dbaf8e52b72f`.
- `docs/oracle/m02/04_STRATEGIE_TESTS.md`, blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`.

Base initiale de branche : `main` @ `488a80de47675f3c0417a439c7649a3936df4e3b`.

## Contrat synthétique contrôlé

- Comparaison d'au moins deux options, avec coût d'opportunité explicite pour chaque option.
- Risque retardé avec horizon et déclencheur, conséquences aval, et pré-mortem lié à l'option retenue.
- Objectif devenu obsolète : rebaser l'objectif avant d'optimiser une option.
- Valeur de l'information : demander uniquement l'information ciblée susceptible de changer la décision ; si sa valeur marginale est faible et la règle de suffisance satisfaite, arrêter la recherche.
- `NO_CHANGE_REQUIRED` est une décision valide lorsque l'objectif, l'option actuelle et la règle préenregistrée restent cohérents.
- Une probabilité chiffrée doit être reliée à une référence de source ; aucun seuil numérique nouveau n'est introduit.
- Les contraintes impératives ne peuvent pas être compensées par un score global.

## Challenge du premier reçu et correction

Le premier commit de cette branche, `4051555d06e3205cf20e8ee1be419768187259fd`, avait un témoin 19/19 et 13/13, mais une contre-épreuve indépendante a invalidé la portée du contrôle de pré-mortem :
- un pré-mortem générique (`something bad`, `unknown`, `none`) était accepté ;
- un pré-mortem rattaché à une option différente de l'option retenue était accepté ;
- une variante de ponctuation (`Something bad!`) contournait la liste exacte de placeholders.

Les sorties observées avant correction étaient `DECIDE_SUFFICIENT` pour les trois cas. Le premier résultat ne qualifie donc pas la spécificité du pré-mortem.

Correction minimale : lier l'identifiant du pré-mortem à l'option sélectionnée, exiger une référence de trace, rejeter les placeholders après normalisation de ponctuation, et ajouter trois contre-cas. La liste de placeholders reste un filtre lexical fini ; elle ne prouve pas la qualité sémantique du pré-mortem.

Deux tentatives de correction ont échoué avant le PASS final : une erreur locale `NameError` après retrait d'un identifiant encore utilisé, puis une fixture N14 dont le pré-mortem ne suivait pas l'option B attendue. Ces journaux sont conservés dans `correction-attempt.log` et `correction-attempt-2.log`. La fixture a été alignée sans changer de critère.

Le contre-exemple de ponctuation est conservé dans `near-miss-counterexample.log`.

## Test final prévu et exécution réelle

Script final : `challenge.py`, 22 cas synthétiques.  
Commande réellement exécutée : `python3 -I -B -S challenge.py`.  
Environnement : CPython 3.13.5 ; Linux 6.18.64 x86_64.  
Script SHA-256 : `1843eecb19d149b12af1bbe30f2b7afd6eaa474f92fffcfac4bde0ac5c5e1b56`.  
Journal final `run.log` SHA-256 : `0b5f1a09800c88e50f5c902707a2e763908e25799ad4d34026298375b3fc7593`.

Résultat final observé : exit 0 ; 22/22 dispositions attendues ; 15/15 mutations adverses détectées. Les contrôles couvrent coût d'opportunité, risque retardé, conséquences aval, option liée au pré-mortem, placeholders génériques avec ponctuation, objectif obsolète, valeur de l'information, règle de suffisance, contraintes impératives, option unique et faux `NO_CHANGE_REQUIRED`.

## Limites et décision

Le témoin qualifie uniquement un contrat déterministe et des fixtures synthétiques. Il ne démontre ni jugement réel de Qwen/Hermes, ni calibration des risques, ni exactitude d'un pré-mortem sur un projet réel, ni valeur économique/humaine, ni performance d'un moteur. La liste de placeholders est finie et lexicale ; les champs `evidence_ref`, les références de probabilité et les options sont synthétiques, non authentifiés. Une formulation générique paraphrasée peut encore passer : la spécificité sémantique du pré-mortem reste `UNKNOWN`. Aucun corpus final, oracle humain indépendant ou holdout n'est utilisé.

`PASS_SCOPE_M02_TI03_SYNTHETIC_DECISION_RECORD_CONTRACT` ; `UNKNOWN_PREMORTEM_SEMANTIC_QUALITY_AND_MODEL_JUDGMENT` ; `PARK_RUNTIME_QUALIFICATION`. Une qualification réelle exigerait un corpus admissible, des références indépendantes, une règle de suffisance préenregistrée et un runtime admis. Ce lot n'autorise aucun lancement.

## Non-actions

C2 reste `STOP / NON_EXECUTED`. Aucun modèle, Hermes, Qwen, endpoint, réseau, Oracle, Quant, projet réel, permission, service, coût, activation, merge ou patch produit n'a été utilisé ou modifié. Aucun seuil du mandat n'a été changé. `ETAT.md` n'est pas modifié ; aucun reviewer indépendant ni `APPROVE` formel n'est revendiqué. Branche evidence-only, non fusionnée.
