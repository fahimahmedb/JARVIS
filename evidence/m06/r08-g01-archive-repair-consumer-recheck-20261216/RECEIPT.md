# M06 — recontrôle de réparation archive G01 (16 décembre 2026)

Disposition : `PASS_SCOPE_G01_ARCHIVE_REPAIR_VERIFIED` / `NO_CHANGE_REQUIRED_TO_R08_MANIFEST` / `PARK_M03_SOURCE_FIX_AND_M06_ADOPTION`.

## Sujet et périmètre

Recontrôle du finding documentaire ouvert par M06 #7755386252, sans répéter la revue de la primitive `resources.assign` et sans rejouer le témoin scientifique. Le correctif R08 est limité à l'archive evidence ; il ne corrige pas le défaut fonctionnel d'égalité de score.

## Objets exacts

- Base main de cette branche evidence-only : `3db2af768b15cf68b9a52549ce35c0429a7872cc`.
- `ETAT.md` à cette base : blob `1583fa714b1a9743ab4977b77f07528aafd7c9b4`, non modifié.
- Finding M06 d'origine : commit `3963d7b9553ff22434300fcdd69a8a5d051eec1b`, reçu blob `f2dd69a915da630fdb95b4f1a0856cf1f91ec3ed`.
- R08 branche réparée : `support/r08-g01-exact-assign-regression-20261216`, HEAD `e7e4c40bc3890d70b3ee2388a5b88f9d9c9f1ddc`.
- Commit de réparation : `25c508e7e2b1cd46258c04dc719945db740765e9`.
- Addendum R08 : `REPAIR_ADDENDUM.md`, blob `61754d0cb55ef0eec54701d431979e3d98e0c930`.
- Archive réparée `witness.py.gz.b64` : blob `0b901155794a9cf66300af5a57d8bb112aadfd87`.
- Reçu R08 inchangé : blob `73999c34dc8da23e3dcda64e2523fa28596504fa`.
- `SHA256SUMS` inchangé : blob `a72511db0b4a424cf7013ffc93bfa24c87da6e4c`.
- Terminal d'exécution original inchangé : blob `e3915660074c54e95b8ba9a24f53fe5add0f5160`.

## Vérification réellement exécutée

Lecture du blob distant après publication, puis recalcul SHA-256 sur les octets UTF-8 exacts :
- longueur : 8 729 octets ;
- blob Git : `0b901155794a9cf66300af5a57d8bb112aadfd87` ;
- SHA-256 : `fb511801696b2d92552ea6a86eb7cbe3a66223a69a4086c1e4398a8f0e858c78` ;
- concordance : manifeste `source-pins.json`, `SHA256SUMS` et reçu R08.

Le LF final manquant est présent. Aucun nouveau terminal ni test scientifique n'a été exécuté ; le terminal d'origine reste le seul reçu d'exécution. Le loader, les sources et les critères n'ont pas changé.

## Décision

- Finding M06 `FINDING_SCOPE_R08_ARCHIVE_MANIFEST_TRAILING_LF_MISMATCH` : **CLOSED** pour l'intégrité de l'archive.
- Finding fonctionnel G01 : **OPEN**. La primitive exacte `resources.assign` conserve un seul témoin de score égal avant `team.choose`; le choix reste sensible à l'ordre des offres.
- Correctif fonctionnel : M03 reste propriétaire. Aucun commit M03 G01 correctif n'a été trouvé dans le contrôle borné des branches `g01`.
- Adoption et intégration : **PARK** jusqu'au correctif source, sa revue distincte et une nouvelle consommation M06 sur les nouveaux SHA.

Aucun rejeu, patch source, main, `ETAT.md`, PR, critère, permission, modèle, runtime, Oracle, Quant, projet réel, coût, STOP/C2 ou activation modifié.
