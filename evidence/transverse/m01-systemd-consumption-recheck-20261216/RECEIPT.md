# Receipt — transverse M01 systemd coverage-consumption recheck

Date: 2026-12-16  
Role: Ingénieur transverse  
Base exacte : `main@480c7e7220920af33bbbbdb8556c2a4cda3770e9`  
Branche evidence-only : `support/transverse-m01-systemd-consumption-recheck-20261216`  
Scope : relecture source-level des PR M01 ouvertes et consommation de deux reçus Transverse déjà exécutés. Aucun test systemd rejoué, aucun patch M01.

## Verdict

- `PASS_SCOPE_SOURCE_LEVEL_CONSUMER_RECHECK`
- `FINDING_M01_INSTALL_ALSO_TIMER_NOT_COVERED_REMAINS`
- `FINDING_SYSTEMD_REQUIRES_DIRECTORY_SYMLINK_PULL_IN_BYPASS_REMAINS`
- `PARK_M01_CONSUMPTION_AND_HOST_ADMISSION`

## Canon et état exacts

- Main lu : `480c7e7220920af33bbbbdb8556c2a4cda3770e9` — `docs(M03): refresh supervisor bridge branch reconciliation`.
- `ETAT.md` blob : `f6fb9d20a38ae7acbf329556b4270449113d774b`.
- Le delta ETAT M01 consigne PR #108 et PR #114 comme tests synthétiques non intégrés ; il laisse les arbres hôte, drop-ins, symlinks .wants/.requires, générateurs externes et état live UNKNOWN.
- PR #113 : OPEN/DRAFT, head `m01/systemd-dropin-policy-gap-20261216@39795c99dfa07f5ddf88b7c37ec209eef9a512dc`, base PR #101.
- PR #114 : OPEN/DRAFT, head `m01/systemd-install-also-dropin-guard-20261216@de1d8d61341b4c1acd170747372fac28f4c0b7bc`, base PR #108.
- PR #101 candidate : `bc6d8b8f2929a4e708b822c7e447108290ced89e`; service blob `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187`, timer blob `0e25a087894f8f706ddac059f0e830633ba0b5ed`.
- PR #108 : head `e9b7e3687750458b90493cc4f4e5e5511c479fac`; test blob `a375185d49503ac93eb1f9cdc51ae1f515b98375`.
- PR #113 test blob : `a736be90f320516ba503e0a03aa54ef5f52d8d0a`.
- PR #114 script blob : `8217d5370706f0713f8efa8a6c4b80b439d79d94`; helper blob : `721027fdc9f81e75dcc0ea79833cd758163cc41b`; reçu PR #114 blob : `a0fa26924435371425107215906977271904e0e4`.

## Finding 1 — timer installable non couvert par PR #114

Relecture du script PR #114 :
- L'argument est nommé `PATH_TO_CANDIDATE_SERVICE`.
- Le mode complet copie l'artefact donné, mais le self-test du helper construit toujours `jarvis-oracle.service`.
- `semantic_enable` exécute `systemctl --root=...` sur `jarvis-oracle.service`, jamais sur `jarvis-oracle.timer`.
- Les fixtures de self-test couvrent les drop-ins, alias, Also transitif et %i du service ; aucun cas timer n'est créé ou activé.

Contre-épreuve déjà exécutée et réutilisée sans rejeu :
- Reçu Transverse `support/transverse-m01-install-also-timer-coverage-20261216` HEAD `9f7bc0ca2285e04c577f2cbbf13257eb98c5a50e`, reçu blob `364f631205117091be8196f9942f70f1ca2808b8`, reproducer blob `431f51b07e9fa73721cbdb1e153affcb8facf40e`, log blob `c6d13da53776598aa0f82148818cd857b8a87c52`.
- Sur systemd 257.9, `systemctl --root=<temporary-root> enable jarvis-oracle.timer` a créé `timers.target.wants/jarvis-oracle.timer` et `multi-user.target.wants/quant-local-model.service`.
- Le timer candidat PR #101 porte `[Install] WantedBy=timers.target`; le service candidat n'a pas de section `[Install]`.

Conclusion : `FINDING_M01_INSTALL_ALSO_TIMER_NOT_COVERED_REMAINS`. C'est une lacune de couverture du test, pas une preuve que le timer actuel contient `Also` (il ne le contient pas dans le blob épinglé).

## Finding 2 — répertoire .requires symlinké non couvert par PR #113/#114

Relecture des tests :
- PR #113 `has_pull_in_dependency` analyse le fichier principal seulement ; son scénario additionnel ajoute `.service.d/override.conf`, sans inspecter `.requires/` ou `.wants/`.
- PR #114 traite la fermeture `[Install] Also`, pas les répertoires implicites de dépendance `.requires/` et `.wants/`.

Contre-épreuve déjà exécutée et réutilisée sans rejeu :
- Reçu Transverse `support/transverse-m01-systemd-requires-symlink-challenge-20261216` HEAD `53c638586f05b9fe833fdcceb1d9766c44114c2e`, reçu blob `7cf2a6de67d40fa96579785e227898b8bc3a276e`, reproducer blob `0baecb78d3993f35c46a1c44cbdb93516913c59d`, log blob `c9971e6f769a272e4c90876b10c4e92532853baf`.
- Le matcher PR #113 restait négatif après ajout d'un symlink `jarvis-oracle.service.requires/quant-local-model.service`.
- `systemd-analyze verify` passait avant le symlink, signalait ensuite `Unit quant-local-model.service not found.`, puis repassait quand l'unité Quant synthétique était fournie ; 6 assertions rapportées PASS.

Conclusion : `FINDING_SYSTEMD_REQUIRES_DIRECTORY_SYMLINK_PULL_IN_BYPASS_REMAINS`. C'est une lacune de composition du test, pas une preuve qu'un tel symlink existe sur Oracle.

## Handoff minimal au propriétaire M01

1. Dans la suite de PR #108/#114, inspecter les deux unités candidates et ajouter une contre-épreuve `systemctl --root enable jarvis-oracle.timer` avec `Also=quant-local-model.service` synthétique.
2. Dans la suite PR #101/#113, ajouter une fixture de répertoire `.requires` symlinké (et contrôle négatif `.wants` si pertinent), ou inspecter une composition effective couvrant ces chemins.
3. Garder l'inspection de l'arbre systemd réel et toute admission/activation hôte PARK jusqu'à autorisation propre.

## Exécution et frontières de ce lot

- Tests préexistants, reçus et journaux relus par SHA ; aucun test, `systemctl`, `systemd-analyze`, manager live, hôte, service ou timer n'a été exécuté dans ce lot.
- Aucune branche M01, PR #101/#108/#113/#114, unité, ETAT, permission, token, STOP, Oracle, Quant, runtime, installation, déploiement, merge ou activation modifié.
- Seul ce reçu evidence-only est ajouté sur une nouvelle branche support créée depuis le HEAD main exact ci-dessus. Aucun PR, auto-approbation ou promotion n'est effectué.
- Activité du chat prédécesseur : UNKNOWN ; aucune cessation/quiescence n'est revendiquée.


## Correction de déduplication — 16 décembre 2026

Après récupération complète et paginée des commentaires de l'issue #21, deux reçus antérieurs au présent commit ont été retrouvés :
- #7757968212 (03:19:42Z) : recheck du finding `.requires` après PR #114 ; conclusion `NO_CHANGE_TO_FINDING_SYSTEMD_REQUIRES_DIRECTORY_SYMLINK_PULL_IN_BYPASS`.
- #7757971297 (03:19:52Z) : relecture du follow-up PR #114 ; conclusion `FINDING_M01_TIMER_SCOPE_STILL_NOT_COVERED` et `FINDING_SYSTEMD_REQUIRES_DIRECTORY_REMAINS_SEPARATE`, avec le contre-exemple négatif `Also=-quant-local-model.service`.

Ces commentaires couvrent déjà le même périmètre et sont les références canoniques de la relecture post-PR114. Le présent reçu est donc **DUPLICATE_NON_CANONICAL** : ne pas le compter comme un nouveau lot, une seconde revue indépendante ou un nouveau finding. Aucun élément des findings originaux n'est levé. Les reçus originaux timer et `.requires` restent les preuves d'exécution ; #7757971297 est la preuve canonique de consommation post-PR114.

La création/commit/readback de cette branche reste une observation technique valide pour Q02, mais le contenu de revue systemd n'ajoute aucune information décisionnelle. Aucun nouveau test ou effet n'a été exécuté.
