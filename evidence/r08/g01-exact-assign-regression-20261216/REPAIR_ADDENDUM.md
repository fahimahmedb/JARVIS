# R08 G01 — addendum de réparation d'intégrité d'archive

Date : 2026-12-16

Disposition : `PASS_SCOPE_G01_ARCHIVE_INTEGRITY_REPAIR` / `NO_REPLAY_OF_SCIENTIFIC_WITNESS` / `PARK_M03_SOURCE_FIX_AND_M06_ADOPTION`.

## Constat consommateur

M06 #7755386252 a identifié une divergence de matérialisation : le fichier `witness.py.gz.b64` commité mesurait 8 728 octets, sans LF final, alors que le manifeste et le reçu épinglaient 8 729 octets et le SHA-256 `fb511801696b2d92552ea6a86eb7cbe3a66223a69a4086c1e4398a8f0e858c78`.

## Correction minimale

- Avant : commit `ddc9d9e22e14adfbfe04d56286b21e7e19ac8b15`, blob Git `0af796d9406d4c3f70472dc74b7d21d4426741fb`, 8 728 octets, aucun LF final.
- Correction : commit `25c508e7e2b1cd46258c04dc719945db740765e9`, blob Git `0b901155794a9cf66300af5a57d8bb112aadfd87`, 8 729 octets, LF final.
- SHA-256 recalculé sur le contenu UTF-8 exact après correction : `fb511801696b2d92552ea6a86eb7cbe3a66223a69a4086c1e4398a8f0e858c78`, égal au manifeste et au reçu.
- `SHA256SUMS` conservé, blob `a72511db0b4a424cf7013ffc93bfa24c87da6e4c`.
- `RECEIPT.md` conservé, blob `73999c34dc8da23e3dcda64e2523fa28596504fa`.
- Loader, témoin, terminal et sources épinglées non modifiés.

## Vérification et limites

Le HEAD de la branche a été contrôlé avant publication et déplacé en fast-forward avec comparaison du SHA attendu. Le fichier distant a été relu après publication ; longueur, LF final et SHA-256 concordent.

Aucun rejeu du témoin scientifique G01 ni exécution du loader après cette réparation. Le terminal d'origine demeure le seul terminal d'exécution ; le présent addendum ne lui attribue aucune nouvelle exécution. Le correctif source de `resources.assign` appartient à M03 et reste hors de ce lot. M06 peut reconsommer le nouveau SHA après sa revue.

Aucun code Astra, source titulaire, test, critère, main, ETAT, PR, permission, modèle, runtime, Oracle, Quant, projet réel, coût, STOP, intégration ou activation modifié.
