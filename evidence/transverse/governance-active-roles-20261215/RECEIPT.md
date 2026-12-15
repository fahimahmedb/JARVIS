# Reçu — contrôle des rôles actifs du checker de gouvernance

Date : 2026-12-15
Statut : PASS_SCOPE_GOVERNANCE_ACTIVE_ROLE_REGISTRY_FIXTURE / DEV_ONLY / UNMERGED

## Identités et périmètre

- Dépôt : `fahimahmedb/JARVIS`
- Base commune du lot : `ecb3bd1cc48744cbd4b854c50d21cdda0e9eeae8`
- HEAD main au dernier contrôle : `465362b2400bf7df81ba9cc9cbe9094c3d44e0b7`
- Source avant correction : `tools/check_governance.py`, blob `4109f96ef19e0f3656ebfede8527d49f12b963d3`
- Registre de référence : `roles/README.md`, blob `49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0`
- Branche isolée : `support/transverse-governance-active-roles-20261215`
- HEAD de branche avant cette actualisation du reçu : `9132f33f08ed834a3f44f79178038ffe2eecfdd5`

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
- Exécution de `checker.main()` sur un miroir scratch de ses entrées : exit 0, sortie `PASS governance: 6 jalons, 3 renforts, rotation exacte 10 rôles, 10 skills, 13 lot IDs, 3 evidence SHA256, relative links`.
- Miroir : tableau/rotation actifs, métadonnées des dix skills, IDs L00–L12, liens relatifs parcourus et trois logs exacts ; seuls les fichiers que le checker vérifie par existence/taille ont été remplacés par des placeholders non vides. Ce n'est pas un checkout complet.
- Première exécution du miroir : exit 1 uniquement sur le SHA de `corrected-26.log`, dû à une transcription locale de 9 octets incorrecte. Après correction de cette fixture (aucun changement de code), le SHA exact `50563e6f47a08f6bbe22ca8b9175dd06c49c5794b58a48ed048e0dc7e33d5b71` a été retrouvé et `checker.main()` a réussi.
- Les trois SHA256 exacts des logs sont : `initial-24.log` ee47cb97f62350c99e02e0f37ef1ea14c1c3e208be54c11e89d71688c3ab26fd ; `challenge-red.log` a257ec01e27a28158245bcac590f3bd986f6bee40991dcf00b3be4fb1ccf01dd ; `corrected-26.log` 50563e6f47a08f6bbe22ca8b9175dd06c49c5794b58a48ed048e0dc7e33d5b71.
- Blobs GitHub relus après écriture : checker `eabe534ec8ec12f50ed01cde569f4ad44652ad7d`, test `bc7b63b9a1fdf2516d8731a1882d3a22ee9c10de`, registre `49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0`.
- Limite : `python3 -m unittest discover -s tests -v` n'a pas été exécuté sur un checkout complet ; aucune qualification complète de dépôt n'est revendiquée.

## Réconciliation main et collision

- Comparaison base commune → main : 11 commits ; seul `ETAT.md` modifié (16 ajouts, 2 suppressions).
- Comparaison main → branche avant cette actualisation du reçu : branche 19 commits en avance et 11 en retard ; le diff de contenu conserve exactement trois chemins : ce reçu, le test, le checker.
- Aucun chevauchement de chemin avec les changements main observés ; aucun rebase ou merge effectué. Les incréments main restent dans ETAT.

## Revue et promotion

- PR [#97](https://github.com/fahimahmedb/JARVIS/pull/97) ouverte en brouillon, cible `main`, HEAD au dernier contrôle `9132f33f08ed834a3f44f79178038ffe2eecfdd5`.
- PR ouverte, non fusionnée ; aucune revue indépendante ni thread de revue enregistré.
- Le SHA de base exposé par le résumé PR était `8e116f53d2c149acfb7e384b2e7a4f5afac99a83`, alors que main a avancé à `465362b2400bf7df81ba9cc9cbe9094c3d44e0b7`. Le champ mergeable est actuellement faux et le SHA de base est périmé ; aucun rebase automatique n'a été tenté.
- Pas de reviewer demandé ; aucune auto-approbation.
- Branche non fusionnée. L'intégration reste PARK jusqu'à revue indépendante et exécution de la suite sur checkout complet.

## Limites et suite

- Ce résultat qualifie le validateur et la fonction principale du checker sur miroir de ses entrées ; il ne constitue pas un PASS du dépôt complet.
- La revue indépendante reste à faire par un autre reviewer.
- Avant intégration, exécuter `python3 tools/check_governance.py` et `python3 -m unittest discover -s tests -v` sur un checkout complet, puis traiter uniquement les défauts réellement observés.
