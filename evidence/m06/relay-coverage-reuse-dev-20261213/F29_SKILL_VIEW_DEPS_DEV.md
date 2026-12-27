# F29 — frontière d'activation implicite lors de skill_view (DEV)

## Lot et preuves
Reprise OWNER 13/12/2026, #21 7678261257, parent M06 336bb14621ecb71f9f07a359660db8a7a90cb4e4. Delta distinct des tests de résolution, dédup/rendu et rollback acquis ; aucune exécution modèle. Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64, tools/skills_tool.py blob 1c065f7faa73f27da69441fa7042ad67104f571f. Corps intégral de skill_view, depuis def skill_view( jusqu'avant les deux sauts de ligne précédant SKILLS_LIST_SCHEMA, 6353 B, blob 7848cbe0d8fdf2f3b8ef3d39e09b5d66ab95d76a. Extraction GitHub et reconstruction locale, empreinte Git concordante (SHA1 côté extraction avec vecteur abc correct et git hash-object). Exécuté Python3.13.5 Linux x86_64 PID505, python3 -I -B skill_view_deps_probe.py, exit0. Lecture d'un SKILL.md de fixture réel, frontmatter déjà parsé, resolver, scanner, readiness, preprocessing, linked-file et pm explicites doubles ; aucun import du vrai pm, aucune commande shell, installation, réseau, modèle ou activation. Les dépendances de l'extrait ne représentent pas une garde réelle.

- [Script](skill_view_deps_probe.py) blob 7c24e9e678e34b0f162a700cf3d0ebc18c16988e, 4754 B, SHA256 5453bda40d170e765dca2f33123c4070e443d5aae834ad6d667e9d3e881a5b13, commit 6c55833d18ca434d6ddfcb5b677c0eccfdc4e054.
- [Journal brut](skill_view_deps_probe.log) blob 9a3bcda3ba3d35d859d487740292df5f997e1ade, 545 B, SHA256 fdd4dfdf449d5b0bf495aa1edcd443357aad3d33111ffd23feef48db9e7a7d06, commit 3aaf2688d3c63ee951ee4d2d76032ab164cb6e3c. Blobs relus exacts.
- Reproduction en scratch privé : récupérer source exacte et vérifier blob, extraire le corps intégral avec sa fin de ligne comme ci-dessus dans skill_view_excerpt.py, vérifier blob extrait, lancer le script à côté. OWN_FIXTURE_CLEANUP_TRUE.

## Observations
1. Frontmatter sans deps : aucune tentative ensure, contenu renvoyé.
2. Liste de deux deps : deux appels au double pm.ensure, tous refusés, mais success=True et deps_note propose une commande d'installation.
3. Dépendance sous forme de chaîne, preprocess=False : appel ensure malgré absence de preprocessing.
4. Branche linked-file : aucun ensure dans ce corps, service du fichier simulé.
5. Skill désactivé : refus avant ensure dans ce corps.
6. Précontrôle candidat strict de fixture : absence de deps ou liste réellement vide seulement ; refuse chaîne, liste non vide et types ambigus (null, false, 0, dict, chaîne vide, liste de chaîne vide). Ce n'est pas une garde active.

PASS_SCOPE_M06_F29_NATIVE_SKILL_VIEW_DEPS_ADAPTERS_ONLY=6/6. Six observations prévues constatées, pas preuve d'une installation réelle ni d'un refus OS. Le retour success=True ne prouve pas l'absence de tentative d'effet. preprocess=False ne désactive pas la branche deps. Aucun succès de promotion.

## Sources complémentaires et décision
pm/__init__.py blob b738469c81615aa214f9f5eba2a409629e4ad734 (facade ensure -> pm.client), pm/client.py 08f6b9a49ccec3feded6aa5a68ee1089fb98696c L298–324 (direct runtime ou requête worker), pm/install.py a3256c20188288ab803bac868540e188aaa33c59 L185–216 et L645–710 (lazy_installs_allowed, ensure) : lecture statique seulement. Le paramètre security.allow_lazy_installs est par défaut True si config lisible sans valeur ; false strict ou env de refus peut bloquer le chemin ordinaire des paquets manquants. StatePackage passe par sync_venv, non analysé/exécuté ici : ne pas généraliser cette garde à tous les effets. Le candidat SKILL.md M06 blob 1418ea85f9c5747eae641af53969c5e849e0b109 relu : frontmatter name et description uniquement, aucune déclaration deps ; aucune activation de ce candidat.

REUSE : contrôler le package entier et frontmatter strict avant appel skill_view/activation, dans le scope initial 0 EUR et sans installation aucun deps non vide/ambigu ; vérifier en plus la garde effective native et OS, y compris security.allow_lazy_installs réellement false, inline_shell réellement false (témoin précédent), aucun pm install, aucun accès supplémentaire. Ne pas suivre le remède proposé par deps_note, ne pas assimiler success=True à absence d'effet. Validation par package pin + version effectivement rendue et envoyée au modèle après admission ; ne pas désactiver les gardes pour A/B. Ce contrôle sera raccordé à l'autorité existante M03/M04 et politique d'outils ; pas de deuxième registre ni nouveau runtime, pas de changement de configuration dans ce lot. Plugin namespace, parser réel et PM réel non exécutés ; pas de garantie runtime.

M03 cession historique #21 7678266923 reçue (concerne M03 seul, terminal RED sans admission), cession M06 F24 7677598533 reste UNKNOWN. M05 conserve delta gateway post-restauration, M02 C2 reste BLOCK_DISK_RESERVE et R8 sans modèle. Aucun claim ARM/AMD/Mac, aucune fusion, ETAT/main, skill actif, secret, droit ou dépense additionnelle. Corpus final séparé intact.
