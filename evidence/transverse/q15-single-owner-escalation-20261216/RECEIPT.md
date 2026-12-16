# Q15 — exercice synthétique d'escalade minimale

Rôle : Ingénieur transverse · 2026-12-16
Verdict : PASS_SCOPE_Q15_SYNTHETIC_SINGLE_OWNER_ESCALATION_20_SCENARIOS_163_ASSERTIONS / UNKNOWN_REAL_OWNER_DECISION / PARK_REAL_ESCALATION

## Base et sources

HEAD main vérifié : a800bffc5e97dfaa4eae68e7faebca89c9eef900. Depuis a3fa4dc756695652ee994d4f04acfcd550f8cde6, un commit ne change que ETAT.md ; les sources de rôle ci-dessous restent inchangées :
- roles/ingenieur-transverse.md — blob 16205405cbd553306c8f9d8cfd45be8f16ae63f6
- skills/incident-response/SKILL.md — blob ea0bc58337ce9bec9aaff5eff25eef2e9f7a8937
- docs/transverse/INCIDENT_RUNBOOKS.md — blob cd13c55eeb91ee56826dbea9ca67c4878901d9d0
- docs/transverse/QUALIFICATION.md, critère Q15 — blob 623337dd2526fb1801330bbc57073638483f99c1

## Challenge et correction

Le premier témoin laissait deux contre-exemples : un STOP cible unknown et un compteur de décisions booléen True produisaient chacun OWNER_DECISION_READY avec une demande. Correction minimale : STOP inconnu fail-closed ; type exact int requis pour le compteur ; coût exact zéro et type exact int ; type de geste OWNER strictement borné. Aucun changement de mandat ou de permission.

## Exécution finale

Linux x86_64, CPython 3.13.5 ; python3 -I -S -B witness.py ; exit 0 ; 20/20 scénarios et 163/163 assertions PASS. Le probe final confirme que STOP inconnu et compteur booléen ne génèrent plus aucune demande.

Le seul paquet d'escalade possible est une décision synthétique unique sur une cible fixture nommée, après diagnostic, élimination des alternatives, rollback, conflit et coût établis. Le paquet contient effet, preuve, alternatives, rollback et coût. Aucun geste n'est exécuté ; aucune demande OWNER réelle n'est envoyée.

Contre-épreuves : diagnostic incomplet, alternatives non éliminées, cible/propriétaire inconnus, rollback/coût/conflit inconnus, coût non nul/booléen, STOP actif/inconnu, tentative de modifier STOP, privilège, plusieurs décisions groupées, compteur booléen/négatif et geste OWNER hors périmètre. Aucun privilège, STOP, dépense ou effet n'est demandé ; le travail indépendant continue.

## Limites

Q15 PASS sur exercice synthétique seulement. Les valeurs d'hôte, service et coût sont fictives ; coût 0 ne qualifie aucun effet réel. Aucun incident réel, demande OWNER, runtime, hôte, service, réseau, Oracle, Quant-Trade, credential, projet, permission ou STOP réel consulté/modifié. Aucun code produit, ETAT.md, mandat, seuil, branche d'un autre rôle ou PR modifié. Aucun reviewer indépendant revendiqué. La nécessité d'une escalade réelle reste UNKNOWN ; PARK_REAL_ESCALATION.

SHA-256 witness.py : c35be5186d4cf9ba46ec1fd5929d3d88947af21b12b914aabb66435eb6066b26
SHA-256 terminal.log : 5d5fae34a437f8ebaf935aab0c7d0e4095af551fbe223f407955d7056db9aec7
