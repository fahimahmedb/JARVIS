# Reçu — garde locale des fichiers sensibles dans Git

Date : 15 décembre 2026  
Statut : `PASS_SCOPE_SYNTHETIC_GITIGNORE_GUARD` — candidat isolé, non intégré.

## Périmètre et base

- Dépôt : `fahimahmedb/JARVIS`.
- Base exacte : `main` à `179f04165cb0705ca08f01c9baf8d81244404877`.
- `.gitignore` initial : blob `cd9422524dec32404545dd822deb7e9ed8ea749c`.
- Inventaire de l'arbre récursif : 839 blobs, `truncated=false`.
- Recherche effectuée sur les seuls chemins suivis : aucun nom correspondant aux catégories ciblées (.env, clés, magasins de credentials) observé. Ce n'est pas une analyse du contenu des fichiers.
- Aucun secret réel, jeton, credential, service, hôte, projet réel ou compte externe consulté.

## Correction proposée

Conservation des trois règles initiales (`__pycache__/`, `*.pyc`, `var/`) et ajout de règles d'exclusion locales pour :
- fichiers d'environnement `.env*` et `*.env*`, avec exceptions d'exemples `*.env.example` et `*.env.template` ;
- `.npmrc`, `.netrc`, `.pypirc` et répertoires `.ssh/`, avec exception `.npmrc.example` ;
- clés privées et magasins courants : `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, `*.keystore`, `id_rsa`, `id_ed25519`.

## Test réellement exécuté

Script : `test_gitignore_guard.sh`  
SHA-256 : `98767d8ec8a1d6ced5be8d4d3890e19d948f99ad452de931442b7c7478265f2a`  
Sortie : `TEST_OUTPUT.txt`  
SHA-256 : `544ffb7d5b62bdc8dc0e003f38c6b9d56daff99f5acb61255efb83940d7d2b49`

Exécution dans un dépôt Git temporaire avec des noms et contenus fictifs uniquement :
- 20/20 chemins de données locales sensibles ignorés ;
- 6/6 exemples/configurations non sensibles autorisés ;
- les trois règles préexistantes restent couvertes ;
- résultat : `PASS_SYNTHETIC_GITIGNORE_CASES=26`.

## Challenge et limites

- `.gitignore` n'empêche pas `git add -f`, n'enlève pas un fichier déjà suivi et ne détecte pas les secrets dans le contenu d'un fichier.
- `*.pem` ignore aussi un éventuel certificat public PEM ; une exception explicite et revue serait nécessaire si un tel artefact public devait être versionné.
- Le test est synthétique et qualifie seulement la sémantique Git des motifs ; il ne constitue ni une barrière d'accès, ni un scanner, ni une garantie de non-divulgation.

## Décision

Correction minimale proposée sur cette branche de support uniquement. Aucun merge, PR, modification de `main`, de `ETAT.md`, des permissions, des services, de l'Oracle, de Quant-Trade, des coûts ou des STOP. Aucune activation ni qualification de production revendiquée.
