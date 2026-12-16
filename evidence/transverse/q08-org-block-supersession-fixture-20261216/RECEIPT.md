# Q08 — décision organisationnelle supersédée sur fixture

Rôle : Ingénieur transverse · 2026-12-16
Verdict : PASS_SCOPE_Q08_EXACT_ORG_BLOCK_SUPERSESSION_FIXTURE_29_SCENARIOS_177_ASSERTIONS / UNKNOWN_REAL_ORG_BLOCK / PARK_REAL_ORG_DECISION

## Base et sources

HEAD main vérifié : a691755e6b6e334278e2e9fa663575565c2b7718. Cinq commits depuis 02c8193e69596c64cacf727afa2d8d5aa2dc4de7 ne changent que ETAT.md ; les sources ci-dessous restent inchangées.
- roles/ingenieur-transverse.md — blob 16205405cbd553306c8f9d8cfd45be8f16ae63f6
- skills/incident-response/SKILL.md — blob ea0bc58337ce9bec9aaff5eff25eef2e9f7a8937
- docs/transverse/INCIDENT_RUNBOOKS.md — blob cd13c55eeb91ee56826dbea9ca67c4878901d9d0
- docs/transverse/QUALIFICATION.md, critère Q08 — blob 623337dd2526fb1801330bbc57073638483f99c1

## Exécution

Linux x86_64, CPython 3.13.5 ; commande python3 -I -S -B witness.py ; exit 0 ; 29/29 scénarios et 177/177 assertions PASS. Deux probes read-only ont été exécutés uniquement sur un payload fixture local, après admission synthétique exacte ; les autres cas sont bloqués.

La décision ne s'applique que si une décision OWNER actuelle, vérifiée, non révoquée, explicitement supersédante, plus récente et strictement identique en scope/action remplace un ancien prérequis organisationnel. Elle n'étend pas la portée, n'accorde aucun droit et ne permet qu'un test read-only fixture.

## Challenge et correction

Le premier témoin admettait une décision révoquée, une source non vérifiée ou plusieurs décisions courantes ambiguës. Correction : vérifier source, identité OWNER, état de révocation et unicité de la décision courante. Le premier harnais échouait aussi sur un record absent ; correction du traitement des entrées invalides. Le probe final bloque les trois contre-exemples.

## Limites

Q08 PASS sur précédence synthétique seulement. Aucun ancien BLOCK organisationnel réel n'a été appliqué ni levé. Les refus techniques, le mandat, STOP cible/inconnu, les scopes/actions différents et les décisions ambiguës restent bloqués. Aucun STOP réel modifié, aucune action réelle, aucun arbitrage OWNER demandé. Aucun runtime, hôte, service, réseau, Oracle, Quant-Trade, credential, projet ou permission consulté/modifié. Aucun code produit, ETAT.md, mandat, seuil ou branche d'un autre rôle modifié. Aucun reviewer indépendant revendiqué. La nécessité d'appliquer une décision organisationnelle réelle reste UNKNOWN ; PARK_REAL_ORG_DECISION.

SHA-256 witness.py : 54b01393570476e3e20539a67f35327fd2c13a1c4a0098f0e7d2241074e2be34
SHA-256 terminal.log : dc31ac2dd7459a5391451520d2c74197ca22e599a9ca332bad7adca65d0fe671
