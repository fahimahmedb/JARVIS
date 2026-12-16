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
- Aucun STOP n’a été lujusté ou effacé ; aucune activation, installation, promotion, fusion ou modification de code n’a eu lieu.
- Aucun accès hôte n’a été tenté ; les drop-ins, unités externes, liens installés et états live restent inconnus.

**Décision :** conserver le constat statique ; `PARK_NO_ACTIVATION`. Ne pas activer l’unité `main` qui contient encore `Requires=quant-local-model.service`. Réconcilier le travail M01 actif sur PR #101 avant toute action d’intégration ; aucune modification de protection ou de permission n’est demandée par ce reçu.
