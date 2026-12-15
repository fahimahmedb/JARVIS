# M05 DEV — indication réseau et disponibilité de la source

Date : 2026-12-16

## Identité et périmètre

- Branche : `dev/m05-connectivity-hint-20261216`.
- Parent exact : PR #94 HEAD `a3ad687f4aa13044a0423ad173d0680d9429dc24`, elle-même basée sur `dev/m05-native-terminal-boundary-20261213` HEAD `cd93b92726967176acaf8b21e164db1eb5bcfa2e`.
- Exigence ciblée : M05-R03 (connectivité et état source visibles).
- Vue avant correction : blob `3a1853b842fb0093301574b39c233e7fbd3e249f`.
- Vue après correction : blob `79d24a044cc6791640375236f1c10d30be5fd625`.
- Test DOM candidat : blob `2ed5dc1eead543247a1faa609af71bd192466697`.
- Core inchangé : blob `3199bb1029367c2a2d446aaf3c827e304f358c06`.
- Parser corrigé hérité de PR #94 : blob `52728b0d74aa43760636970346a125f04741cfd2`.

## Écart et correction minimale

La vue utilisait déjà `navigator.onLine` pour suspendre ou reprendre les lectures, mais n'affichait pas le signal réseau au propriétaire. L'état de la source n'était donc pas visuellement distingué du signal réseau local.

La correction ajoute :
- un libellé de connectivité navigateur, explicitement présenté comme indication locale qui ne garantit pas la disponibilité du service ;
- un état source séparé : lecture en cours, réponse reçue (instantané non live), session non valide ou source indisponible/non vérifiée ;
- la mise à jour du signal réseau lors des événements de reprise et de suspension existants.

Aucun nouvel endpoint, aucune mutation, aucun outil, aucune commande, aucun accès, aucun secret et aucun effet runtime n'ont été ajoutés.

## Vérification réellement exécutée

Contrôle statique exécuté sur les blobs récupérés de cette branche dans ce tour : **10/10 assertions PASS** :
1. état réseau local déclaré ;
2. actualisation du signal à la reprise ;
3. actualisation du signal à la suspension ;
4. caveat explicite sur la non-garantie de disponibilité du service ;
5. séparation du statut source et du signal réseau ;
6. core inchangé : un seul GET `/api/status`, same-origin, no-store, redirect:error ;
7. aucune nouvelle requête réseau dans la vue ;
8. scénario ajouté couvrant hors ligne, navigateur en ligne/service indisponible, puis réponse reçue ;
9. neuf scénarios DOM candidats présents (huit existants + un nouveau) ;
10. garde minimale et intersection des coupes UTF-8 du parser PR #94 toujours héritées.

## Limites et statut

- Suite React/Vitest : **NOT_EXECUTED** dans ce lot ; le nouveau scénario est ajouté mais non exécuté.
- Renderer/build, navigateur, Safari, simulateur et iPhone physique : **NOT_EXECUTED**.
- Aucun serveur, runtime, authentification, service, projet réel, installation, déploiement ou activation touché.
- PR #94 demeure OPEN/DRAFT et non revue ; ce lot est une branche DEV candidate dépendante de son parser, pas une intégration ni une promotion.
- Aucun STOP, permission, coût, critère ou admission n'a été modifié.

## Prochaine action

Après intégration autorisée du parser PR #94 et disponibilité du chemin de test natif, exécuter la suite React/Vitest complète sur ces pins exacts. L'intégration renderer et la recette iPhone restent distinctes et soumises à leurs admissions propres.
