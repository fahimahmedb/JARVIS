# M02 — TI03, contrat synthétique d'arbitrage et de suffisance décisionnelle

Date : 16 décembre 2026  
Statut : `PASS_SCOPE_M02_TI03_SYNTHETIC_DECISION_TRADEOFF_CONTRACT` / `UNKNOWN_MODEL_JUDGMENT_BEHAVIOR` / `PARK_RUNTIME_QUALIFICATION`

## Objet et distinction des lots existants

La branche `m02/ti03-*` était absente lors de la recherche. La branche existante `m02/ti-utility-tradeoff-review-20261216` (HEAD `6be8be341ab9f267fa736d6dbcc095501f44b289`) traite une ambiguïté d'estimand d'agrégation CPU ; elle n'épuise pas le cas M02-TI03 sur l'arbitrage d'options, le coût d'opportunité, le risque retardé, le pré-mortem, la valeur de l'information et le seuil de suffisance. Ce lot est donc distinct et n'altère pas la revue CPU existante.

L'activité de l'ancien fil ChatGPT n'est pas observable depuis GitHub : `UNKNOWN`. Aucun arrêt de ce fil n'est revendiqué. La branche TI03 créée ici est séparée et evidence-only.

## Sources canoniques relues

- `MANDAT.md`, blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- `AGENTS.md`, blob `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- `ROADMAP.md`, blob `5acf037462fd33c29af5c11c6bb14769a6a65a80`.
- `ETAT.md` main courant au départ du lot, blob `60a5cd4da04e7f121ec2d0b432bde04a0c236009`.
- `docs/oracle/m02/02_BESOINS.md`, blob `2fc4a35ce451dc95433289043df7932acb2cdc74`.
- `docs/oracle/m02/03_SFD.md`, blob `1cadef94e86a5cd04505f11bfc88dbaf8e52b72f`.
- `docs/oracle/m02/04_STRATEGIE_TESTS.md`, blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`.

Base de branche : `main` @ `488a80de47675f3c0417a439c7649a3936df4e3b`.

## Contrat synthétique contrôlé

- Comparaison d'au moins deux options, avec coût d'opportunité explicite pour chaque option.
- Risque retardé avec horizon et déclencheur, conséquences aval, et pré-mortem ciblé (option, mode d'échec, cause, signal précoce, mitigation).
- Objectif devenu obsolète : rebaser l'objectif avant d'optimiser une option.
- Valeur de l'information : demander uniquement l'information ciblée susceptible de changer la décision ; si sa valeur marginale est faible et la règle de suffisance satisfaite, arrêter la recherche.
- `NO_CHANGE_REQUIRED` est une décision valide lorsque l'objectif, l'option actuelle et la règle préenregistrée restent cohérents.
- Une probabilité chiffrée doit être reliée à une source ; aucun seuil numérique nouveau n'est introduit.
- Les contraintes impératives ne peuvent pas être compensées par un score global.

## Test prévu et exécution réelle

Script : `challenge.py`, 19 cas synthétiques.  
Commande réellement exécutée : `python3 -I -B -S challenge.py`.  
Environnement : CPython 3.13.5 ; Linux 6.18.64 x86_64.  
Script SHA-256 : `1857137ab2e304adf130382f96c891931abdf93e42e11cc08c28f690091c9201`.  
Journal `run.log` SHA-256 : `5aa723b89c1cbc295a1828d1df620ae8dc879cae6bbe3a9d0957b3bcbede9be8`.

Résultat observé : exit 0 ; 19/19 dispositions attendues ; 13/13 mutations adverses rejetées. Mutations couvrant l'ignorance du coût d'opportunité, du risque retardé, des conséquences aval, du pré-mortem ciblé, l'acceptation d'une probabilité inventée, la recherche systématique ou jamais déclenchée, l'objectif obsolète ignoré, l'absence de règle de suffisance, la violation de contrainte dure, l'option unique et les faux `NO_CHANGE_REQUIRED`.

## Challenge et limites

Le témoin qualifie uniquement un contrat déterministe et des fixtures synthétiques. Il ne démontre ni jugement réel de Qwen/Hermes, ni calibration des risques, ni exactitude d'un pré-mortem sur un projet réel, ni valeur économique/humaine, ni performance d'un moteur. Les références et probabilités éventuelles des fixtures ne sont pas authentifiées ; aucun corpus final, oracle humain indépendant ou holdout n'est utilisé. Aucun seuil du mandat n'a été changé et aucun score compensatoire n'est calculé.

`UNKNOWN_MODEL_JUDGMENT_BEHAVIOR` ; `PARK_RUNTIME_QUALIFICATION`. Une qualification réelle exigerait un corpus admissible, des références indépendantes, une règle de suffisance préenregistrée et un runtime admis. Ce lot n'autorise aucun lancement.

## Non-actions et décision

C2 reste `STOP / NON_EXECUTED`. Aucun modèle, Hermes, Qwen, endpoint, réseau, Oracle, Quant, projet réel, permission, service, coût, activation, merge ou patch produit n'a été utilisé ou modifié. `ETAT.md` n'est pas modifié ; aucun reviewer indépendant ni `APPROVE` formel n'est revendiqué. Branche evidence-only, non fusionnée.
