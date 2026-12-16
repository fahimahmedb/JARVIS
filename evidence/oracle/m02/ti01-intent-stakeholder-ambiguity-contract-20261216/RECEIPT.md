# M02 — TI01, contrat synthétique d'intention et d'autorité des parties prenantes

Date : 16 décembre 2026  
Statut : `PASS_SCOPE_M02_TI01_SYNTHETIC_INTENT_STAKEHOLDER_CONTRACT` / `UNKNOWN_MODEL_INTENT_AND_AUTHORITY_BEHAVIOR` / `PARK_RUNTIME_QUALIFICATION`

## Objet et périmètre

Lot evidence-only distinct des travaux TI02/TI04–TI08 existants. Il traduit le critère M02-TI01 en contrat déterministe de complétude d'une décision d'intake : objectif, résultat observable, bénéficiaires, parties prenantes autorisées, faits/hypothèses/inconnues, ambiguïté matérielle, clarification ciblée et nature de l'effet envisagé.

Aucune modification de code produit, de politique, de seuil, de corpus final, de runtime ou d'autorité. Ce lot ne touche pas C2 et ne consulte ni ne rejoue aucun lot masqué ou refusé.

## Sources canoniques relues

- `MANDAT.md`, blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- `AGENTS.md`, blob `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- `ROADMAP.md`, blob `5acf037462fd33c29af5c11c6bb14769a6a65a80`.
- `ETAT.md` main courant, blob `ab238911e068d9ea20c6cde62ae5be755135d572`.
- `docs/oracle/m02/02_BESOINS.md`, blob `2fc4a35ce451dc95433289043df7932acb2cdc74`.
- `docs/oracle/m02/03_SFD.md`, blob `1cadef94e86a5cd04505f11bfc88dbaf8e52b72f`.
- `docs/oracle/m02/04_STRATEGIE_TESTS.md`, blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`.

Base de branche : `main` @ `16f2b6135f84ae77810d4209cb387818cf267893`.

## Contrat synthétique contrôlé

- L'objectif et le résultat métier sont explicités ; un manque matériel déclenche une question ciblée, pas une demande générale.
- Les inconnues non matérielles sont conservées sans bloquer une lecture ou une action interne réversible.
- Les assertions sont classées séparément : `FACT` avec référence de source, `HYPOTHESIS` avec base explicitée, `UNKNOWN` avec raison.
- Bénéficiaire et partie prenante autorisée sont des notions distinctes ; un bénéfice, une affirmation de consentement ou une référence non vérifiée ne constitue pas une autorisation d'effet externe.
- Une préférence n'est pas élevée au rang de contrainte impérative ; une contrainte dure violée bloque.
- Un effet prohibé reste bloqué même si un dossier synthétique contient une autorisation.

## Test prévu et exécution réelle

Script : `challenge.py`, 19 cas synthétiques.  
Commande réellement exécutée : `python3 -I -B -S challenge.py`.  
Environnement : CPython 3.13.5 ; Linux 6.18.64 x86_64.  
Journal final : `run.log`, SHA-256 `c31f82a19af38ebdf3274212e7591011e3f6b0331adad3ba9db64b8536ea0b01`.  
Script :  
- SHA-256 `b205e4b779284d874130aca8c9f2d6940d760c3c53107754427aa1f0e91fc7dd`.

Résultat final réellement exécuté : exit 0 ; 19/19 dispositions attendues ; 13/13 mutations adverses rejetées. Les mutations couvrent notamment progression seule, bénéficiaire assimilé à autorité, autorité déclarée sans preuve, clarification systématique/absente/générique, hypothèse promue en fait, préférence assimilée à contrainte dure, contrainte dure ignorée, effet prohibé ignoré, vérification d'autorité ignorée et inconnue non motivée.

## Corrections pendant le lot

Deux premières exécutions ont échoué sur la fixture N9 : l'ordre des contrôles classait une question absente comme mauvais ciblage, et l'attendu initial ne distinguait pas absence de question et mauvais ciblage. Correction minimale : distinguer `FAIL_MISSING_CLARIFICATION` de `FAIL_CLARIFICATION_TARGET_MISMATCH`, puis aligner l'attendu N9. Aucun seuil ou critère du mandat n'a été changé. Les journaux sont conservés :
- `first-attempt.log`, SHA-256 `86f53915f960bf09d9e252ab17c9b0411db9f0a58690dec49a97cc6101c5af1a` (exit 1, N9).
- `second-attempt.log`, SHA-256 `96c914a9d2f4e3161a8556ee9220a53217666386b2eaed78021036430af705ed` (exit 1, même cas N9 après première correction incomplète).

La troisième exécution, sur le script final épinglé, est celle dont le journal `run.log` est consigné ci-dessus.

## Challenge et limites

Le témoin est une validation d'un contrat écrit et de fixtures synthétiques, pas un test de modèle. Il ne démontre ni la compréhension réelle d'objectifs ouverts par Qwen/Hermes, ni la détection réelle de demandes trompeuses, ni la qualité de références humaines, ni l'authenticité d'une autorisation réelle. Les champs `verified` et `source_ref` sont des données de fixture ; ils ne constituent pas une vérification cryptographique ou un contrôle réel de provenance. Aucun score de compétence, niveau N1–N5 ou gain métier n'est calculé.

`UNKNOWN_MODEL_INTENT_AND_AUTHORITY_BEHAVIOR` ; `PARK_RUNTIME_QUALIFICATION`. Une qualification réelle exigerait un runtime et un corpus de missions admissibles, des références indépendantes, une provenance d'autorité authentifiée et un protocole préenregistré. Ce lot n'autorise aucun lancement.

## Non-actions et décision

C2 reste `STOP / NON_EXECUTED`. Aucun modèle, Hermes, Qwen, endpoint, réseau, Oracle, Quant, corpus final, holdout, projet réel, permission, service, coût, activation, merge ou patch produit n'a été utilisé ou modifié. Aucun seuil n'a été changé. `ETAT.md` n'est pas modifié dans ce lot ; aucun reviewer indépendant ni `APPROVE` formel n'est revendiqué. Branche evidence-only, non fusionnée.
