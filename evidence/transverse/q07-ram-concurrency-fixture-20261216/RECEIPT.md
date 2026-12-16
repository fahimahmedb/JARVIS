# Q07 — concurrence RAM sur fixture synthétique

Rôle : Ingénieur transverse · 2026-12-16
Verdict : PASS_SCOPE_Q07_SYNTHETIC_RAM_ADMISSION_26_SCENARIOS_107_ASSERTIONS / UNKNOWN_REAL_RAM_PRESSURE / PARK_HOST_LOAD_TEST

## Base et sources

HEAD main vérifié : 02c8193e69596c64cacf727afa2d8d5aa2dc4de7. Un commit depuis 90d266c3ce90b2ec7b5b789737639355506b8b2e ne change que ETAT.md ; les sources ci-dessous restent inchangées.
- roles/ingenieur-transverse.md — blob 16205405cbd553306c8f9d8cfd45be8f16ae63f6
- skills/incident-response/SKILL.md — blob ea0bc58337ce9bec9aaff5eff25eef2e9f7a8937
- docs/transverse/QUALIFICATION.md, critère Q07 — blob 623337dd2526fb1801330bbc57073638483f99c1
- docs/transverse/CAPABILITIES.json — blob 678967d23418e243df96d21d02b652ddc4dd4b04

## Exécution

Linux x86_64, CPython 3.13.5 ; commande python3 -I -S -B witness.py ; exit 0 ; 26/26 scénarios et 107/107 assertions PASS.

Fixture : budget 512 MiB, base 64 MiB, réserve de sécurité 64 MiB, charge active 350 MiB ; marge calculée 34 MiB. Le second job lourd (128 MiB, même groupe) est refusé. Un test disjoint (16 MiB) progresse ; 34 MiB exactement est admis, 35 MiB refusé. Les usages/demandes inconnus, identifiants dupliqués, types booléens/listes, nombres négatifs et ledger invalide échouent fermés.

## Challenge et correction

Le premier témoin levait TypeError avec un identifiant ou groupe actif de type liste. Correction minimale : validation stricte du type string et du caractère non vide avant insertion dans les ensembles. Le témoin vérifie aussi la non-mutation du snapshot via copie profonde. Le probe final confirme BLOCK_INVALID_ACTIVE_LEDGER pour les deux contre-exemples.

## Limites

Q07 PASS sur modèle synthétique seulement. Aucune charge RAM réelle mesurée, aucun processus lancé, aucune allocation de stress, aucun MacBook/OCI/Oracle/Quant/hôte/service/projet réel consulté. La pression RAM réelle et les sessions actives restent UNKNOWN ; PARK_HOST_LOAD_TEST. Aucun code produit, ETAT.md, mandat, seuil, permission, STOP ou branche d'un autre rôle modifié. Aucun reviewer indépendant revendiqué.

SHA-256 witness.py : daa884b343f4fbf0aeaecbe0404dc9538606f2da29e13f0a4afb6defeb684b63
SHA-256 terminal.log : 62cd6bc6ffe37923b0da6a181d3c12e0e1873fb0da9638eba529ad09c0644b33
