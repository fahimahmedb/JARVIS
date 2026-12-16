# M01 — inventaire statique de l’arbre systemd versionné

Date : 16 décembre 2026

**Statut :** `PASS_SCOPE_TRACKED_SYSTEMD_TREE_INVENTORY` / `UNKNOWN_HOST_SYSTEMD_EFFECTIVE_STATE` / `PARK_NO_ACTIVATION`

## Sujet exact et preuve primaire

- Dépôt : `fahimahmedb/JARVIS`, branche `main`.
- Commit exact : `76b9f1c67e24225ec135319a690b533442859a7c`.
- Tree exact : `3455d70aa695067fb5ffd18cdd1d570828fe3e89`.
- Lecture API GitHub : `GET /repos/fahimahmedb/JARVIS/git/trees/3455d70aa695067fb5ffd18cdd1d570828fe3e89?recursive=1`.
- Résultat : 1 044 entrées, `truncated=false`.

## Résultat borné du scan

Les seuls objets versionnés correspondant aux unités systemd sont :

| Chemin | Mode/type | Blob |
|---|---|---|
| `deploy/systemd/jarvis-oracle.service` | `100644`, blob | `e51f3c0b0c79c14136cf5a3c15171c80fdeea22b` |
| `deploy/systemd/jarvis-oracle.timer` | `100644`, blob | `0e25a087894f8f706ddac059f0e830633ba0b5ed` |

Aucun objet Git de mode `120000` (symlink) ni gitlink (`type=commit`) n’apparaît dans l’arbre. Aucun chemin versionné correspondant à un répertoire `.wants`, `.requires`, drop-in `.d` ou générateur systemd n’a été trouvé. Le résultat porte uniquement sur l’arbre Git exact ci-dessus.

## Contre-épreuve et risque résiduel

- Le service `main` contient `After=quant-local-model.service` **et** `Requires=quant-local-model.service`. `Requires=` est une dépendance de démarrage : une activation du service JARVIS peut tirer la cible Quant. Ce constat est statique ; aucun démarrage ni état hôte n’a été observé.
- Le timer contient `OnBootSec=2min`, `OnUnitInactiveSec=10min`, `Unit=jarvis-oracle.service` et `WantedBy=timers.target`. `WantedBy` est une métadonnée d’installation ; elle ne prouve pas que le timer est activé sur l’hôte.
- Contre-exemple à toute conclusion trop large : des drop-ins, symlinks d’activation, générateurs ou unités hors dépôt peuvent exister sur l’hôte sans apparaître dans cet arbre. L’état effectif reste donc `UNKNOWN`.

## Réconciliation du candidat

PR #101 est toujours `OPEN/DRAFT`, non fusionnée, sans revue enregistrée au relevé ; son unité candidate exacte remplace `Requires=` par `Requisite=` tout en conservant `After=`. Les branches de correction/test existantes restent candidates et non intégrées. Cette preuve ne qualifie ni le candidat, ni le runtime, ni l’hôte.

## Actions et limites

- Test exécuté : lecture statique de l’arbre Git récursif non tronqué et lecture des deux blobs exacts.
- Aucun `systemctl`, service, timer, hôte Oracle, processus, modèle, réseau, token, permission, secret, configuration ou donnée Quant n’a été touché.
- Aucun STOP n’a été levé ou effacé ; aucune activation, installation, promotion, fusion ou modification de code n’a eu lieu.
- Aucun accès hôte n’a été tenté ; les drop-ins, unités externes, liens installés et états live restent inconnus.

**Décision :** conserver le constat statique ; `PARK_NO_ACTIVATION`. Ne pas activer l’unité `main` qui contient encore `Requires=quant-local-model.service`. Réconcilier le travail M01 actif sur PR #101 avant toute action d’intégration ; aucune modification de protection ou de permission n’est demandée par ce reçu.

## Réemploi du scan source précédent — contrôle de dérive

Le reçu M01 existant `evidence/m01/tracked-quant-activation-surface-scan-20261216/RECEIPT.md`, blob `234b1f75e93e01f1c4a818ca040c779addf239df`, a déjà couvert les 10 scripts shell, 17 modules `jarvis/*.py`, 12 outils M01/Oracle ciblés et les deux unités systemd au commit `fc4ca7b3fb365b98d95381884d4e81cf87bbe258`. Il est réutilisé sans rejeu.

Comparaison GitHub `fc4ca7b3fb365b98d95381884d4e81cf87bbe258...76b9f1c67e24225ec135319a690b533442859a7c` : 84 commits ahead / 0 behind ; les 19 chemins modifiés sont limités à `AGENTS.md`, `ETAT.md`, documentation transverse, reçus `evidence/`, rôles et skills. Aucun script de déploiement, module applicatif, outil M01, unité ou timer n’a changé dans cet intervalle. Le présent lot ajoute donc uniquement le contrôle de l’arbre récursif, des modes Git et des chemins d’installation versionnés ; il ne répète pas l’inventaire d’appels effectué par le reçu précédent.

## Recheck de pertinence contre le main courant

Au recontrôle, `main` est au commit `48c5b023a3ae6a4361abdf509db2f895a260c073`. Comparaison exacte `76b9f1c67e24225ec135319a690b533442859a7c...48c5b023a3ae6a4361abdf509db2f895a260c073` : 9 commits ahead / 0 behind, avec un seul chemin modifié, `ETAT.md` (19 additions, 7 deletions). Aucun fichier de déploiement, unité, timer, outil ou code applicatif n’a changé depuis le snapshot scanné ; les blobs systemd cités restent donc applicables au main observé à ce recontrôle. La branche de reçu demeure evidence-only, non fusionnée et en retard sur main ; aucune promotion n’est revendiquée.
