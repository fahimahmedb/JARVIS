# TRANSVERSE — bypass whitespace du matcher systemd M01

Date : 2026-12-16

**Verdict :** `FINDING_SYSTEMD_ASSIGNMENT_WHITESPACE_BYPASS` / `PASS_SCOPE_SYSTEMD_ANALYZE_STATIC_PARSER_CHALLENGE` / `PARK_PR101_TEST_UPDATE_AND_INTEGRATION`.

## Réconciliation et pins

- Branche evidence-only créée depuis `main` @ `8666d91d7b6c0ccd5e337e02906faafc5da10d4e`.
- Relecture postérieure : `main` @ `be18420565b20fa26b6f952dfcc16f303dd96dfd`; unité main `deploy/systemd/jarvis-oracle.service` toujours blob `e51f3c0b0c79c14136cf5a3c15171c80fdeea22b`, contenant `Requires=quant-local-model.service`.
- PR #101 reste OPEN/DRAFT, branche `m01/systemd-requisite-guard-20261216`, HEAD `bc6d8b8f2929a4e708b822c7e447108290ced89e`; unité candidate blob `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187` (`Requisite=quant-local-model.service`), timer blob `0e25a087894f8f706ddac059f0e830633ba0b5ed`. L'unité candidate n'a pas de `OnFailure=` ni `OnSuccess=`.
- Matcher challengé : branche M01 `m01/systemd-lifecycle-trigger-guard-20261216` @ `2d7475db8381df828a170d322dec833e2e5473f3`, script `test_lifecycle_trigger_guard.sh` blob `a2bd53658c529c163bb9076a9d151f9145151d87`, journal blob `4ace125bb17d6913b0ba7995b61e4429f7409589`. Le test ajouté ensuite à la branche PR101 `m01/systemd-lifecycle-trigger-guard-test-20261216` @ `013af5e8b0c449b3969181cd1968c7f3a84afc15` réutilise ces mêmes octets ; aucun service/timer ou test original n'est modifié.

## Finding et preuve primaire

- Le matcher AWK exact exige `^[[:space:]]*(Requires|Wants|BindsTo|Upholds|OnFailure|OnSuccess)=`. Il ne permet aucun espace entre le nom de directive et `=`.
- Sur Linux x86_64, UID 0, `systemd 257.9-1~deb13u1`, trois unités synthétiques ont été passées à `systemd-analyze verify --man=no` avec les lignes `Requires = quant-local-model.service`, `OnFailure = quant-local-model.service` et `OnSuccess = quant-local-model.service`.
- Pour les trois formes, `systemd-analyze verify` sort avec exit 0 et le dump debug du service cible expose respectivement `RequiredBy: source.service`, `OnFailureOf: source.service` et `OnSuccessOf: source.service`. Cela démontre que systemd 257 reconnaît les directives et établit les relations malgré l'espace avant `=`.
- Le matcher M01 exact renvoie `BYPASS` pour les trois formes espacées ; les contrôles directs sans espace (`Requires=`, `OnFailure=`, `OnSuccess=`) sont tous reconnus : contre-exemples 3/3, contrôles directs 3/3.
- Journal : `SPACED_ASSIGNMENT_COUNTEREXAMPLES=3/3`, `DIRECT_CONTROLS=3/3`, `NO_SYSTEMCTL_NO_SERVICE_ACTION_NO_RUNTIME=PASS`, `PASS_SYSTEMD_ASSIGNMENT_WHITESPACE_GAP`.
- Le faux positif exploratoire avec valeur citée (`OnFailure="quant-local-model.service"`) a été rejeté par systemd 257 (`Failed to add dependency ... Invalid argument`) ; il n'est pas compté comme bypass.

## Portée et correction minimale proposée

- Finding limité au matcher de test/politique : aucune unité actuelle n'utilise la syntaxe espacée. L'unité main contient déjà `Requires=` ; la candidate PR101 utilise `Requisite=` et ne contient pas les triggers de cycle de vie. Aucune activation réelle n'est démontrée.
- Correction candidate minimale : accepter les espaces avant `=` dans l'alternance exacte, par exemple `^[[:space:]]*(Requires|Wants|BindsTo|Upholds|OnFailure|OnSuccess)[[:space:]]*=` ; conserver la comparaison des tokens de valeur et ajouter ces trois cas aux négatifs permanents. Ne pas traiter cela comme une fermeture des drop-ins, symlinks, générateurs ou `Also=`.
- Exécution statique uniquement : `systemd-analyze verify` sur des fichiers temporaires, sans manager, sans `systemctl`, sans transaction ni transition d'état. Aucun service, timer, hôte Oracle, Quant, runtime, modèle, réseau, token, secret, permission, déploiement ou activation touché.
- Aucun code produit, PR #101, unité main, timer, branche M01, `main`, `ETAT.md`, droit ou STOP modifié. PR #101 reste OPEN/DRAFT ; garder intégration et admission runtime PARKED. M01 reste propriétaire du correctif.

## Artefacts

- `test_systemd_assignment_whitespace.sh` — Git blob `996b151bd55c13c09d8b7fcd26fc5fce2266b8b2`, SHA-256 `9819496d94701104ed211e202eb4aa4e51342d87b8b43d20734321c9008845af`.
- `TEST.log` — Git blob `e819a06d1a95334aae5f1538403bea669cbbb8da`, SHA-256 `63dc102a64416e09f0c2f6a173119b231577a3b955a445f201ce778b96862142`.
- `SHA256SUMS` — empreintes SHA-256 du script et du journal.
