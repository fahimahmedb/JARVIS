# Reçu — contrôle des rôles actifs du checker de gouvernance

Date : 2026-12-15
Statut : PASS_SCOPE_GOVERNANCE_ACTIVE_ROLE_REGISTRY_FIXTURE / DEV_ONLY / UNMERGED

## Identités et périmètre

- Dépôt : `fahimahmedb/JARVIS`
- Base main vérifiée au démarrage du lot : `ecb3bd1cc48744cbd4b854c50d21cdda0e9eeae8`
- Source avant correction : `tools/check_governance.py`, blob `4109f96ef19e0f3656ebfede8527d49f12b963d3`
- Registre de référence : `roles/README.md`, blob `49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0`
- Branche isolée : `support/transverse-governance-active-roles-20261215`

## Constat

Le checker exigeait neuf fichiers de rôles historiques (`owner`, `coordinateur`, `ba`, `architecte`, `builder`, `qa`, `researcher`, `assistant`, `reviewer`) puis affichait `PASS governance: 9 roles`.

Le registre actif indique au contraire six jalons M01–M06, trois renforts R07–R09 et l'Ingénieur transverse dans la rotation. Les anciens profils sont explicitement historiques. Le checker ne contrôlait donc pas la liste active.

## Correction

- Validation explicite et ordonnée de M01–M06 et R07–R09 dans `roles/README.md`.
- Vérification de la présence de l'Ingénieur transverse dans la ligne `Rotation exacte`.
- Suppression de l'obligation de présence des neuf anciens fichiers ; ils sont conservés sans suppression.
- Conservation des autres contrôles existants (skills, lots L00–L12, SHA256 historiques, liens relatifs).
- Aucun changement à MANDAT, AGENTS, ETAT, permissions, STOP ou runtime.

## Vérification exécutée

Python 3.13.5, scratch isolé contenant les contenus exacts des blobs GitHub finaux du checker et du test, ainsi que le registre actuel :
- 5 tests / 5 PASS : registre courant, M04 manquant, M04 dupliqué, anciens rôles seuls, transverse absent.
- Compilation syntaxique du checker et du test : PASS.
- SHA Git recalculés et concordants : checker `ef5f5dd2c1e63f1858a853e1a851a221cd71c49a`, test `d3972419ed0138df7afc7d5883ea2a728a8a1971`, registre `49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0`.
- Comparaison initiale : base `ecb3bd1cc48744cbd4b854c50d21cdda0e9eeae8`, branche avant la première actualisation du reçu `5d96299be91b00bbbf6771c3d8088df197fdef63`, 5 commits en avance, 0 en retard, exactement trois chemins modifiés (ce reçu, le test, le checker).
- Aucun checkout complet, service, réseau, jeton, projet réel ou environnement Oracle utilisé.

## Réconciliation main après livraison

- HEAD main observé au dernier contrôle : `033975c747358891c6539b782fa07e333198ae93`.
- Trois commits main depuis la base du lot ; leur diff cumulé ne touche que `ETAT.md` (2 ajouts, 1 suppression).
- Comparaison branche/main effectuée avant la présente mise à jour du reçu : branche 8 commits en avance et 3 en retard ; les trois chemins de la branche restent distincts du seul chemin modifié par main.
- Aucun rebase/merge effectué : aucun conflit de chemin constaté, et réécrire/merger l'historique n'apporterait pas de valeur à ce support DEV non fusionné.

## Limites et suite

- Ce résultat qualifie le validateur de rôles sur fixtures ; il ne constitue pas un PASS du checker complet sur un checkout intégral.
- Revue indépendante non effectuée ; le même principal GitHub ne peut pas se donner une approbation indépendante.
- Branche non fusionnée. Le prochain contrôle indépendant doit exécuter `python3 tools/check_governance.py` et `python3 -m unittest discover -s tests -v` sur un checkout complet avant toute intégration.
