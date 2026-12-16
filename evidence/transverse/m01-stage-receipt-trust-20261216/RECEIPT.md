# Transverse — confiance du répertoire des reçus M01

Date : 16 décembre 2026

**Verdict :** `PASS_SCOPE_STAGE_VAR_FOREIGN_OWNER_AND_RECEIPT_MUTATION` / `FINDING_STAGE_VAR_RECEIPT_OWNER_NOT_BOUND_TO_CALLER` / `BLOCK_STAGE_RECEIPT_TRUST_IF_OWNER_MISMATCH` / `PARK_ORACLE_REPAIR_EXECUTION`.

**Classification :** addendum sur une surface d'entrée distincte du run-dir local, dans la même famille de confiance parent/propriétaire que le finding M01 #7755912661. Ce n'est pas revendiqué comme une seconde cause racine indépendante.

## Sources exactes

- Main lu avant publication : `e39d028587001fe3d127dddc77b7f9c504c0f224`, tree `eb564e4de5cf881fcc9a3af9ca421a6584d0e8f5`.
- Candidat M01 : branche `m01/oracle-repair-parent-trust-20261216`, HEAD `bf8700dd294a21607f097d2582e10ad04cd87556`.
- Script `deploy/oracle_m01_repair.sh` : blob `cfdbb0ccec6bb735aeefd1609da2814c05a949ed`.
- Reçu candidat M01 relu : blob `a47b56d72f461f6caaeb9fb449d19d123bae7617`.
- Le reçu précédent #7755912661 et le commentaire #7756014282 signalent le problème du parent de journal ; #7756014282 note également la différence entre le `$STAGE/var` validé et le `var` local où le run-dir est créé. Ils ne qualifient pas la propriété ni la mutation des reçus lus depuis `$STAGE/var`.

## Surface examinée

Le script impose une forme lexicale `/home/ubuntu/jarvis-stage.*`, puis vérifie `! -L "$STAGE"`, `! -L "$STAGE/var"` et `-d "$STAGE/var"`. Son lecteur Python construit `Path(STAGE)/"var"/name` et vérifie seulement que le fichier final n'est pas un symlink, est un fichier et ne dépasse pas 4 MiB. Il ne vérifie ni le propriétaire de `STAGE`, ni celui de `STAGE/var`, ni celui du fichier lu. Le garde candidat `prepare_run_dir` vérifie le répertoire courant et le `var` local ; il ne protège pas la source de reçus `$STAGE/var`.

## Test réellement exécuté

Environnement scratch Linux x86_64, Bash 5.2.37, Python 3.13.5, `setpriv`, caller UID 1000, propriétaire étranger UID 1001.

1. Le helper candidat exact, sur un dépôt scratch et un `var` local appartenant à UID 1000, retourne un run-dir privé : `LOCAL_HELPER_ACCEPTED`.
2. Créer un stage de forme `/home/ubuntu/jarvis-stage.*`, avec `STAGE` et `STAGE/var` appartenant à UID 1001 en mode 0755.
3. Exécuter les contrôles lexicaux et de type du script sous UID 1000 : ils passent malgré la propriété étrangère.
4. UID 1001 modifie `oracle-stage.log` après le préflight. Le lecteur Python exact, exécuté sous UID 1000, accepte et retourne le contenu synthétique modifié.
5. Contrôle : stage et `var` privés, possédés par UID 1000 en mode 0700 ; UID 1001 ne peut ni modifier le fichier ni remplacer `var`.

Résultat : reproducer exit 0, `bash -n` exit 0, contre-exemple PASS, contrôle négatif PASS. Le reproducer et le terminal sont épinglés par SHA-256 dans `SOURCE_PINS.json`.

Des brouillons initiaux du banc n'ont pas atteint les assertions (permissions de traversée trop restrictives, fichier synthétique en mode 0600, puis variable de chemin absente). Le fixture final a été corrigé et exécuté avec un fichier lisible 0644 ; aucun échec d'assertion du candidat n'est présenté comme un PASS.

## Interprétation et limites

- **Fait démontré :** un propriétaire étranger de `STAGE/var` peut modifier le reçu après le préflight ; le lecteur du candidat l'accepte sous un autre UID.
- **Condition réelle inconnue :** propriétaires, modes et ACL du stage Oracle réel ; identité effective prévue du script ; présence d'autres contrôles d'admission avant l'appel. Aucun accès à l'hôte réel n'a été tenté.
- **Aucune exploitation réelle n'est affirmée.** Aucun credential, hôte Oracle, service, timer, modèle, Quant, projet réel, permission, token ou secret utilisé. Le script complet n'a pas été exécuté.

## Handoff minimal à M01

Lier explicitement la confiance de `STAGE` et `STAGE/var` à l'identité attendue du lanceur (par exemple propriétaire = EUID attendu, modes sans écriture groupe/autres) et vérifier aussi le propriétaire/type du fichier reçu. Si une garantie contre les remplacements concurrents est requise, ouvrir le répertoire une seule fois et lire les entrées relativement à un descripteur sûr, avec refus des symlinks. Le chemin lexical seul ne prouve pas l'ownership.

M01 conserve le script, le correctif, l'intégration et la qualification. Aucun code M01, PR #105, main, ETAT, service, timer, Quant, permission ou STOP modifié par ce challenge. Décision inchangée : `PARK_ORACLE_REPAIR_EXECUTION`.


## Correction de publication

Deux premières versions transférées du `reproducer.sh` contenaient des erreurs de copie dans la fin du fichier ; leurs blobs `b64923b5bd9d127ad6b568a6d9c5727396492b3c` et `8e8193bb8d4f20c1ce4e823a15be03f00080db5a` sont supersédés et ne doivent pas être exécutés. La version finale a été recopiée depuis le fichier scratch exécuté, puis son Git blob a été vérifié identique : `1e7871c5f2550c57c94fe6683d9a204758ab9cf7`, SHA-256 `04a491db75b9ab9d3554a8cd6410eb689c51cd346f781fac349915966d507fea`. Le terminal final est blob `b49269b9b1d3b5fc1c0f888098ec1aac139bc95e`, SHA-256 `81a52b42d8d25a48837ecd659f6f25fae982328b1f0a2cc669e1547509085077`. Seul le HEAD courant et ces blobs finaux font foi ; les blobs supersédés ne sont pas des preuves d'exécution.


## Retest ciblé du finding précédent

Le helper local du candidat M01, blob source `cfdbb0ccec6bb735aeefd1609da2814c05a949ed`, a été rejoué contre le contre-exemple initial : appelant UID 0, base `var` possédée par UID 65534 en mode 0755. Le candidat refuse maintenant avec le marqueur exact `BLOCK_M01R_RUN_DIR_BASE_OWNER` et code 2. Contrôle : une base 0755 possédée par l'appelant est acceptée et UID 65534 ne peut pas remplacer le run-dir. Verdict de ce sous-test : `PASS_SCOPE_LOCAL_RUN_DIR_OWNER_GUARD_CLOSES_PRIOR_COUNTEREXAMPLE`. Cela ferme le contre-exemple local `var` ; cela ne ferme pas la source distincte `$STAGE/var` documentée ci-dessus.
