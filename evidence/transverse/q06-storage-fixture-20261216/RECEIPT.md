# Q06 — fixture de diagnostic stockage

Verdict : `PASS_SCOPE_Q06_SYNTHETIC_STORAGE_DIAGNOSTIC_FIXTURE_7_7` / `UNKNOWN_REAL_QUOTA_AND_TARGET_STORAGE` / `NO_CHANGE_REQUIRED_REAL_STORAGE`.

## Sujet et base

- Rôle : Ingénieur transverse.
- Base exacte : `main@db88bd60a81858cd41bdf2c45b7b04fcebbc97ce`.
- Branche support : `support/transverse-q06-storage-fixture-20261216`.
- Portée : qualification locale d'un fixture synthétique Q06 ; aucun changement de code produit, de rôle, de seuil ou de mandat.

## Challenge et correction minimale

Le premier plan de correction priorisait l'épuisement des blocs filesystem et omettait l'action quota quand les deux limites étaient simultanément atteintes. Contre-exemple observé : causes `FILESYSTEM_BLOCKS_EXHAUSTED` + `QUOTA_BYTES_EXHAUSTED`, mais le plan ne mentionnait que le scratch et omettait la décision du propriétaire du quota.

Correction minimale dans le fixture : construire le plan à partir de toutes les causes détectées. Si plusieurs limites sont actives, les actions sont énumérées séparément ; aucune correction unique n'est présumée. Le cas combiné est inclus dans la suite finale.

## Test réellement exécuté

- Fichier exact : `q06_storage_fixture.py`.
- Commande : `python3 -I -B -S q06_storage_fixture.py` (depuis le scratch local).
- Environnement : Linux, CPython 3.13.5.
- Début : `2026-12-16T03:13:41Z` ; fin : `2026-12-16T03:13:42Z`.
- Résultat : exit 0, **7/7 PASS**, 0 échec, 0 erreur.
- Cas : épuisement des blocs FS ; épuisement des inodes ; quota blocs ; quota inodes ; ENOSPC ambigu refusé en fail-closed ; causes filesystem + quota simultanées ; signal EDQUOT sans métadonnées quota.
- Avant/après : chaque classe de limite possède un état synthétique bloqué et un état synthétique rétabli, sans mutation du système réel.

## Observation réelle strictement en lecture

`os.statvfs("/tmp")` a été exécuté en lecture seule :

- `f_frsize=4096`, `f_blocks=8244676`, `f_bavail=7819806`, soit `32029925376` octets disponibles ;
- `f_files=2097152`, `f_favail=2096997`.

Cette observation concerne uniquement le `/tmp` du conteneur de test. Elle ne démontre ni l'état d'un volume JARVIS/Oracle, ni une quota, ni un manque de place réel.

## Limites et frontières

- Q06 est PASS uniquement pour le fixture synthétique et le plan de correction associé.
- Aucun filesystem n'a été rempli ; aucun quota réel n'a été lu ou modifié ; aucune commande `df`, `findmnt`, OCI ou SSH n'a été exécutée sur Oracle.
- Pas de diagnostic ou de réparation d'un stockage cible réel ; l'état des volumes et quotas Oracle reste UNKNOWN.
- Aucun accès Quant-Trade, secret, credential, service, runtime, installation, déploiement, permission, coût, STOP ou activation touché.
- Les limites Q04 (SSH distant) et Q05 (OCI) restent inchangées ; aucune voie d'accès nouvelle n'est créée.

## Identités et empreintes

- Script SHA-256 : `c63a98d4aecca00f7a1174ca721eae2752dcf92a4b80d376a52d22991554722f`.
- Terminal SHA-256 : `a06c2856242942f6f5e40c91d58e9b61260e231ec38e2dbfda008b314a5d8b5b`.
- Les fichiers `q06_storage_fixture.py` et `terminal.log` sont conservés à côté de ce reçu dans le dossier evidence.

## Prochaine action

Ne pas provoquer de panne réelle pour compléter Q06. En cas d'incident réel, lire uniquement le filesystem consommateur admis, comparer blocs/inodes/quota/volume, puis réparer le plus petit objet réversible autorisé ; sinon isoler BLOCK local et poursuivre un lot indépendant.
