# Reçu — contrôle des rôles actifs du checker de gouvernance

Date : 2026-12-15
Statut : PASS_SCOPE_GOVERNANCE_ACTIVE_ROLE_REGISTRY_FIXTURE / DEV_ONLY / UNMERGED

## Identités et périmètre

- Dépôt : `fahimahmedb/JARVIS`
- Base commune du lot : `ecb3bd1cc48744cbd4b854c50d21cdda0e9eeae8`
- HEAD main au dernier contrôle : `3ea21ae88d79e9684848f80ed01ec0a0e2515660`
- Source avant correction : `tools/check_governance.py`, blob `4109f96ef19e0f3656ebfede8527d49f12b963d3`
- Registre de référence : `roles/README.md`, blob `49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0`
- Branche isolée : `support/transverse-governance-active-roles-20261215`
- HEAD de branche avant cette actualisation du reçu : `889c6ca15a7c77d267bf9056d142751efc4fa93a`

## Constat et challenge

Le checker exigeait neuf fichiers de rôles historiques (`owner`, `coordinateur`, `ba`, `architecte`, `builder`, `qa`, `researcher`, `assistant`, `reviewer`) puis affichait `PASS governance: 9 roles`.

Le registre actif indique six jalons M01–M06, trois renforts R07–R09 et l'Ingénieur transverse dans la rotation. Les anciens profils sont explicitement historiques.

Le premier correctif vérifiait seulement que le texte « Ingénieur transverse » apparaissait dans la rotation. Deux contre-exemples le faisaient encore passer : rotation amputée d'un jalon et déclaration de rotation dupliquée. Un troisième contre-exemple conservait les neuf IDs mais vidait la responsabilité d'un rôle.

## Correction minimale

- Validation ordonnée et complète des neuf lignes actives M01–M06 et R07–R09.
- Rejet d'une ligne de rôle sans responsabilité renseignée.
- Validation exacte des dix membres de la rotation : six jalons, Ingénieur transverse, R07, R08, R09.
- Rejet des rotations incomplètes, dupliquées, réordonnées, absentes ou déclarées plusieurs fois.
- Conservation des anciens profils historiques, sans suppression.
- Les autres contrôles existants (skills, lots L00–L12, SHA256 historiques, liens relatifs) restent inchangés.
- Aucun changement à MANDAT, AGENTS, ETAT, permissions, STOP ou runtime.

## Vérification exécutée

Python 3.13.5, scratch isolé, sans réseau ni service :
- 11/11 tests ciblés PASS sur la logique du validateur et les fixtures du registre : état courant, jalon absent, ID dupliqué, responsabilité vide, anciens rôles seuls, transverse absent, rotation amputée, membre dupliqué, ordre modifié, en-tête absent, en-tête dupliqué.
- Compilation syntaxique du validateur et du test : PASS.
- Blobs GitHub relus après écriture : checker `eabe534ec8ec12f50ed01cde569f4ad44652ad7d`, test `bc7b63b9a1fdf2516d8731a1882d3a22ee9c10de`, registre `49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0`.
- Limite : `tools/check_governance.py` complet n'a pas été exécuté sur un checkout complet ; la qualification porte sur son validateur de rôles et les 11 tests ciblés, pas sur tous ses contrôles de dépôt.

## Réconciliation main et collision

- Comparaison base commune → main : 8 commits ; seul `ETAT.md` modifié (14 ajouts, 1 suppression).
- Comparaison main → branche avant cette actualisation du reçu : branche 17 commits en avance et 8 en retard ; le diff de contenu conserve exactement trois chemins : ce reçu, le test, le checker.
- Aucun chevauchement de chemin avec les changements main observés ; aucun rebase ou merge effectué. Les incréments main restent dans ETAT.

## Revue et promotion

- PR [#97](https://github.com/fahimahmedb/JARVIS/pull/97) ouverte en brouillon, cible `main`, HEAD au dernier contrôle `889c6ca15a7c77d267bf9056d142751efc4fa93a`.
- PR ouverte, non fusionnée ; aucune revue indépendante ni thread de revue enregistré.
- Le SHA de base exposé par le résumé PR était `8e116f53d2c149acfb7e384b2e7a4f5afac99a83`, alors que main a avancé à `3ea21ae88d79e9684848f80ed01ec0a0e2515660`. Le champ mergeable a varié entre deux lectures ; statut de mergeabilité UNKNOWN jusqu'au recalcul GitHub sur le dernier base SHA.
- Pas de reviewer demandé ; aucune auto-approbation.
- Branche non fusionnée. L'intégration reste PARK jusqu'à revue indépendante et exécution sur checkout complet.

## Limites et suite

- Ce résultat qualifie le validateur de rôles sur fixtures ; il ne constitue pas un PASS du checker complet sur un checkout intégral.
- La revue indépendante reste à faire par un autre reviewer.
- Avant intégration, exécuter `python3 tools/check_governance.py` et `python3 -m unittest discover -s tests -v` sur un checkout complet, puis traiter uniquement les défauts réellement observés.
