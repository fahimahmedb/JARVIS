# M01 — correction du garde systemd sur dépendances listées

Date : 16 décembre 2026

**Statut :** `PASS_SCOPE_M01_SYSTEMD_LIST_DEPENDENCY_GUARD` / `PARK_PR101_INTEGRATION_PENDING_MAIN_REFRESH_AND_RUNTIME_ADMISSION`

## Sujet exact et preuve d'origine

- PR #101 : `OPEN/DRAFT`, branche originale `m01/systemd-requisite-guard-20261216`, HEAD `bc6d8b8f2929a4e708b822c7e447108290ced89e`.
- Unité candidate : `deploy/systemd/jarvis-oracle.service`, blob `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187`.
- Timer inchangé : `deploy/systemd/jarvis-oracle.timer`, blob `0e25a087894f8f706ddac059f0e830633ba0b5ed`.
- Revue indépendante de la sémantique directe : commentaire Transverse [#7756169001](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7756169001), qui confirme le choix `Requisite=` + `After=` ; cette correction concerne uniquement la couverture du test, pas l'unité.

Le garde précédent recherchait seulement les lignes exactes `Requires=quant-local-model.service`, etc. Il acceptait donc une valeur listée où la cible apparaissait après une autre dépendance. Un test parser supplémentaire a établi que systemd concatène les lignes terminées par backslash : la cible peut également apparaître sur une ligne continuée.

## Correction minimale candidate

Branche isolée : `m01/systemd-requisite-list-token-20261216`, créée depuis le HEAD exact PR #101 `bc6d8b8f2929a4e708b822c7e447108290ced89e`.

- Seul artefact modifié : `evidence/oracle/m01/systemd-requisite-guard-20261216/test_systemd_requisite_guard.sh`, blob `34eb036fcb6353071a3349d6e5345b19b763e872`.
- Journal : `evidence/m01/systemd-requisite-list-token-20261216/TEST.log`, blob `200610f6386448b6233f9f727f1469c5f29715e5`.

Le helper AWK reconstitue d'abord les lignes continuées (backslash + saut de ligne), puis tokenise les valeurs des directives listées `Requires=`, `Wants=`, `BindsTo=` et `Upholds=`. Il rejette la présence de `quant-local-model.service` comme token, quelle que soit sa position ou la répétition de la directive. Les dépendances sans cette cible restent acceptées. L'unité et le timer ne sont pas modifiés.

## Vérification réellement exécutée

En scratch local uniquement (Linux 6.18.64 x86_64, UID 0, Bash 5.2.37, mawk 1.3.4, systemd 257.9-1~deb13u1) :

- Unité candidate exacte : policy PASS.
- Contrôle négatif direct `Requires=quant-local-model.service` : BLOCKED.
- Quatre directives listées, cible en première et deuxième position : 8/8 BLOCKED.
- Répétition de `Requires=` avec cible sur la ligne suivante : BLOCKED.
- Backslash continuation avec et sans espace avant le backslash : 2/2 BLOCKED.
- Dépendance non cible `Requires=telemetry.service` : PASS.
- Ligne commentaire : ignorée, PASS.
- Syntaxe du scratch policy harness : `bash -n`, PASS.
- Contre-épreuve systemd parse-only : le service synthétique continué avec `Requires=telemetry.service \\\n quant-local-model.service` échoue avec `Unit quant-local-model.service not found` ; le contrôle sans backslash retourne 0 avec `Missing '=', ignoring line`. Aucun service n'est démarré.

Un premier runner scratch a échoué avant assertions à cause d'une variable `work` non exportée sous `set -u`. Le runner a été corrigé pour dériver son répertoire depuis `$0`, puis les assertions ci-dessus ont réussi. C'était un défaut du runner scratch, pas du garde candidat.

## Limites et autorité

- Le harness complet mis à jour n'a pas été exécuté ; les anciens résultats `systemd-analyze verify` candidat/baseline de PR #101 sont réutilisés, non rejoués.
- La fonction AWK est une garde de test ciblée, pas un parseur complet de toute la grammaire systemd.
- Les drop-ins, chemins d'activation indirects et l'état hôte restent hors de cette preuve ; aucun runtime Oracle n'est qualifié.
- Aucun `systemctl`, start/stop/enable, service/timer, modèle, unité Quant, réseau, token, permission, credential, déploiement, merge ou activation n'a été exécuté.
- PR #101 et sa branche originale sont inchangées. Cette branche candidate n'est pas une intégration, une promotion ou une activation ; aucun rebase ou merge n'a été effectué.

**Décision :** `PASS_SCOPE_M01_SYSTEMD_LIST_DEPENDENCY_GUARD` sur l'unité candidate et fixtures synthétiques ; `PARK_PR101_INTEGRATION_PENDING_MAIN_REFRESH_AND_RUNTIME_ADMISSION`. Conserver les STOP et l'interdiction OWNER de réactivation Quant.


## Final child-PR scope reconciliation

A draft PR comparison initially exposed an unrelated ETAT.md delta in this branch tree. It was not part of the list-guard lot. The branch ETAT.md was restored byte-for-byte to the exact PR #101 base blob d765a0aadc8ee831c625ec53520b26252b784798. The subsequent PR #112 comparison contains only three intended paths: this receipt, TEST.log, and test_systemd_requisite_guard.sh. No ETAT.md update is included in the child PR. This is branch-scope hygiene only; no test or production code result is inferred from the reset.
