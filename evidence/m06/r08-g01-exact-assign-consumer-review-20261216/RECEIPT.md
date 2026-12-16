# M06 — reconsommation R08 G01 exact assign (16 décembre 2026)

Disposition : `PASS_SCOPE_M06_G01_EXACT_ASSIGN_CONSUMER_RECONCILIATION` / `FINDING_SCOPE_R08_ARCHIVE_MANIFEST_TRAILING_LF_MISMATCH` / `PARK_M06_ADOPTION_PENDING_M03_FIX_AND_R08_MANIFEST_REPAIR`.

## Sujet et non-chevauchement

Consommation du nouveau reçu R08 G01 avec la primitive exacte `resources.assign → team.choose`. Lot distinct des travaux M06 déjà terminés sur I7.a, I7.h/K0, E03/D04, F24 et F29. Il ferme le manque de couverture identifié dans l'addendum M06 G01 du 15 décembre : le témoin R08 précédent doublait `assign`.

Aucun rejeu du témoin R08, aucun accès à corpus/holdout masqué ou refusé, aucun patch Astra, aucun effet partagé. Cette revue consommateur n'est ni une QA indépendante ni une APPROVE formelle.

## Canon et identité des artefacts

- Base de la branche evidence-only M06 : main `f9de877f160c04154e23b4ce30d905cd8795c68b`.
- `ETAT.md` à cette base : blob `4bd2c3012e19f72d9787c1e5307c770675fcc8e1` (non modifié par ce lot).
- Reçu M06 antérieur : `evidence/m06/r08-g01-equal-score-consumer-addendum-20261215/RECEIPT.md`, blob `9b860bd733c057df228b14ba6c5b9879682cd5e4`.
- R08 : branche `support/r08-g01-exact-assign-regression-20261216`, commit `ddc9d9e22e14adfbfe04d56286b21e7e19ac8b15`.
- Reçu R08 : `evidence/r08/g01-exact-assign-regression-20261216/RECEIPT.md`, blob `73999c34dc8da23e3dcda64e2523fa28596504fa`.
- Loader : blob `84395d82509b877f19029cca124684ac297ff69a`.
- Terminal : blob `e3915660074c54e95b8ba9a24f53fe5add0f5160`.
- Manifeste source-pins : blob `87af6a634703345027d040e0122bf2910dde71a9`.
- SHA256SUMS : blob `a72511db0b4a424cf7013ffc93bfa24c87da6e4c`.
- Archive base64 : blob `0af796d9406d4c3f70472dc74b7d21d4426741fb`.

Snapshot Astra III `44661d5efa3892cd41492a4eeab87c9da9242ea4`. Les quatre blobs source du nouveau reçu sont identiques à ceux déjà consommés par M06 le 15 décembre :
- `resources.py` `f73922d7ad2033780583259e5c3887067f3775cd`.
- `team.py` `e473156d8d909c3ccc307eb9da928b2ab7ab143e`.
- `reasoning.py` `01077c32daca298831cd6ad26a8d795e6fe630c6`.
- `strategy.py` `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.

## Reconciliation du résultat fonctionnel

Le reçu R08 est cohérent avec le finding déjà établi par M03 et M06 :
- la composition utilise cette fois la primitive exacte `resources.assign`, non un double ;
- l'oracle synthétique énumère 16 affectations et identifie quatre équipes fortes de score égal ;
- la primitive ne conserve qu'un seul témoin de score égal avant `team.choose` ;
- la permutation des offres conserve qualités/coûts mais change l'équipe choisie de A/B à C/D ;
- le contrôle à témoin fort unique reste correct.

Conclusion : reproduction exacte du défaut de conservation des témoins, pas découverte nouvelle. La cause documentée reste `alternatives.setdefault(score, (witness, cost, transfers))`. La correction appartient à M03 : conserver les témoins distincts jusqu'à la préférence, borner la cardinalité (maximum documenté `4^6 = 4096`) et retourner `UNKNOWN` au dépassement, sans troncature ni sélection arbitraire. Le prédicat `team.choose` isolé n'est pas réfuté par ce cas.

## Challenge de l'intégrité de l'archive

Recalcul SHA-256 effectué sur les fichiers GitHub exacts, avec une implémentation locale vérifiée sur le vecteur standard `abc` :
- loader : `2c52c63cd302f737b466ed3b8dfe075c945161916eb41122e08a1db5ba4069ae` — concordant ;
- terminal : `f9e773cfd50a23c96f27ecd47c6df483ceb0aa399cd0c0f7f28d7c90fd3a5077` — concordant ;
- source-pins : `b5301a4ee3d66ec2646ef3f938bb07979c9fa350b4db7b10b07f4b50237af9a4` — concordant ;
- archive `witness.py.gz.b64` : contenu commité de 8728 octets, SHA-256 réel `6deb55bd2bce9b68fcd47ac20191297e4516d3bf5d973e259d34edd67029ec61`, non concordant avec le manifeste qui annonce 8729 octets et `fb511801696b2d92552ea6a86eb7cbe3a66223a69a4086c1e4398a8f0e858c78`.

Challenge minimal : le SHA-256 du contenu commité auquel on ajoute un unique LF devient exactement `fb511801696b2d92552ea6a86eb7cbe3a66223a69a4086c1e4398a8f0e858c78`. Le delta est donc un LF final absent du blob commité ; le `source-pins.json` et `SHA256SUMS` décrivent la version avec LF, tandis que Git contient la version sans LF.

Limite de portée : le loader appelle `.strip()` avant le décodage base64 ; le terminal consigne `PAYLOAD_SHA256_VERIFIED=4597509dd78637d9aae07f340847b3da572dfa941f68297e092f1fa6e2aa8ee2`. La différence d'un LF ne change donc pas le payload décodé et ne réfute pas les trois cas synthétiques. Elle invalide en revanche la concordance exacte de l'empreinte archive annoncée. Le témoin R08 n'a pas été rejoué par M06.

## Décision et prochaine frontière

- `NO_CHANGE_REQUIRED_TO_M06_G01_FINDING` : le manque de couverture par double `assign` est maintenant fermé par la reproduction exacte R08.
- `PARK_M06_ADOPTION` jusqu'au correctif source M03, à sa revue distincte et à une consommation admise.
- R08 : réparation minimale du reçu/manifeste, soit restaurer le LF final du fichier base64, soit recalculer `source-pins.json` et `SHA256SUMS` sur les octets réellement commités.
- M03 : correction bornée de `resources.assign`, test exact de composition et stress test ; M06 reconsommera les nouveaux SHA après publication.
- Aucun changement des critères I7.g/I7.h, aucun gain F29/S03/N4/N5 qualifié.

Aucun code Astra, branche R08/M03, PR, main, `ETAT.md`, modèle, runtime, corpus réel, holdout, Oracle, Quant, projet réel, permission, coût, STOP ou activation modifié.
