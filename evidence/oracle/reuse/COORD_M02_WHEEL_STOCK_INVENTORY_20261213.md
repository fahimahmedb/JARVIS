# COORDINATEUR — M02, inventaire physique borné du stock de dépendances — 2026-12-13

Base main d1428af5163d1c2117968459af9d73600f7d84f8, ETAT 475097f2a269b2d3a8961edd0703c807d4233a6a, MANDAT 37469364e8facdc24522be4dfac351eefff8d8df, ROADMAP de18c86fd82be2656f432fe4256a8d1d84836682, rôle coordinateur 977a967820a1a934edeb212453a0373a813e32fa. Reçu d'ordre bootstrap 338b8fb9c6df92cd7a1febbbe2566fe276b0501c blob 46c4075b8197bea87fa6e048841222b3e9423a86. OWNER dans ce chat : « j’autorise l’inventaire en lecture seule du stock de dépendances dédié à JARVIS sur Oracle, avec vérification des tailles et SHA256, priorité aux quatre dépendances PM. Aucun téléchargement, installation, accès à Quant, changement de permission ou contournement. Poursuis ensuite les travaux admissibles. » Autorité limitée à cet inventaire. Aucun nouveau droit de publication PM ou d'acquisition. Préparation et témoins précédents non rejoués.

## Entrées et critères avant exécution

Manifeste exact Assistant 7a07f6f4acbf6b9fbf68f0720a4fae9d545c09f8, manifest.tsv blob 5815b285098f3a832ead2d5ce332bb3e1059d7ac, 77 lignes déjà vérifiées au reçu 2c21bda5. README blob cc0fa020351e58609af130982ff063b30ea0d986, sections inventaire/stock relues. Source Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64, uv.lock 274f123cf618acc6ca87aaa55376dfb6f7abda34 et pm/uv.lock f0a7de5f4feaa3dfba68864d11f1ab613c11d88f. Noms exacts des fichiers retrouvés en joignant chaque ligne à l'unique wheel de même package/version/taille/hash du verrou. Quatre PM prioritaires. Critère : fichier régulier dédié, nom épinglé (ou entrée fetch-<hash> dans le stock du compte dédié), taille exacte puis SHA256 de l'octet réellement accessible, identité/mtime/ctime stables. Aucun fichier non candidat ouvert. Zéro candidat n'est pas zéro hash échoué ; si stock absent, conclure uniquement dans les bornes inspectées.

## Lot A — stock du compte dédié

Appareil 8ceea4d9-4c05-4e47-8030-07f293642676 quant-p0-targer, start_process 12/13/2026, 00:19:13 UTC (01:19:13 Paris), PID 810095, read_process_output offset 0 : 16 lignes, exit 0, 0.05s. Aucune demande Run once, exécution directe par l'outil. Identité UID/GID 994/987 et groupe unique, ARM64, HOME réel 0700, descripteurs de répertoires O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_NOATIME, fichier O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_NOATIME, même filesystem, propriétaire, nlink=1, contrôle d'identité avant/après lecture. Premier niveau du HOME dédié, seules racines de stock à préfixes explicites et chemins .cache/uv, .cache/pip, .hermes/tools/cache/wheelhouse, hermes-source/wheelhouse, toolchain-pins-20261212. Aucun parcours général des sources ou du toolchain extrait, aucune lecture de secret, aucun autre projet. Bornes : profondeur 8, 30000 entrées, 160 Mio hashés, délai 80s/timeout 90s ; refus symlinks et limites signalés. Aucun import de Hermes/PM, aucun réseau ni écriture intentionnelle de données, pas de sortie redirigée vers fichier Oracle ; pas de garantie sur journaux OS.

Sortie d'origine récupérée via historique :
```text
Process started with PID 810095 (shell: /bin/bash)
Initial output:
PASS_DEDICATED_WHEEL_INVENTORY_IDENTITY 994 987
ROOT_ABSENT .cache/pip
ROOT_ABSENT .cache/uv
ROOT_ABSENT .hermes/cache
ROOT_ABSENT .hermes/tools
ROOT_ABSENT .hermes/wheelhouse
ROOT_ABSENT hermes-source/wheelhouse
ROOT_SCANNED toolchain-pins-20261212 entries 2
PM_PIN_MATCH_COUNTS {"packaging": 0, "ruamel-yaml": 0, "tomli-w": 0, "truststore": 0}
PM_MISSING_PAYLOAD_BYTES 275506
BASE_MATCHED 0 OF 76
ALL_MATCHED 0 OF 77
BASE_UNMATCHED_PAYLOAD_BYTES 48691423
BUILD_MATCHED False
INVENTORY_SCOPE {"candidate_count": 0, "entries": 5, "hashed_bytes": 0, "limits": [], "roots_scanned": ["toolchain-pins-20261212"]}
END_M02_WHEELHOUSE_READ_ONLY

✅ Process 810095 has finished execution
```
Confirmation de fin read_process_output : exit 0, 0.05s.
Résultat : 5 entrées (dont 2 dans toolchain-pins), six racines explicites absentes, aucune racine de stock supplémentaire découverte par les préfixes choisis ; 0 candidat, 0 octet hashé, 0 limite signalée. 0/4 PM, 0/76 base, 0/77 total. Aucun SHA256 de fichier wheel calculé parce qu'aucun fichier candidat n'a été trouvé.

## Lot B — recherche de réemploi dans les anciennes acquisitions JARVIS

Reçus antérieurs a721322b1f88819f3e0bf0e44e92295a0a70f85c et 4175384b18eff11131cd68bd8604c6a0ced6ce54 relus. Ils identifient sept racines exclusivement JARVIS sous /home/ubuntu, déjà inspectées pour les archives Python/uv mais pas pour les wheels. Nouvelle question matérielle distincte, pas de replay. Recherche de premier niveau et seuls éventuels sous-dossiers de stock de dépendances dans ces sept racines, sous identité propriétaire ubuntu UID1001, sans sudo ni changement de permission ; ne pas traverser hermes-source, modèles, dossiers cachés, projets, sessions, secrets, caches partagés. Pas de parcours de HOME global, pas d'accès à Quant, pas d'usage de l'identité ubuntu pour donner accès au compte dédié à une ressource précédemment refusée. Garde hostname/ARM64/UID, racine non symlink, propriétaire et même filesystem, 20000 entrées/8 niveaux, 160 Mio hashés, 60s/timeout75s, taille/hash exacts des seuls noms sélectionnés, O_NOATIME et contrôles de concurrence. L'identité de stock à rechercher est la même, sans variante arbitraire ou scan de tous les octets.

PID 810144, start_process 12/13/2026, 00:20:37 UTC (01:20:37 Paris), read_process_output offset 0 : 11 lignes, exit 0, 0.04s.
```text
Process started with PID 810144 (shell: /bin/bash)
Initial output:
HISTORICAL_ROOT_SCANNED jarvis-reuse.pj6wmLVd entries 6
HISTORICAL_ROOT_SCANNED jarvis-reuse-transfer.mbzsGSFL entries 6
HISTORICAL_ROOT_SCANNED jarvis-gate-stage.IG6SpF6r entries 2
HISTORICAL_ROOT_SCANNED jarvis-stage.1OGijxHW entries 17
HISTORICAL_ROOT_SCANNED jarvis-stage.Xoc7PRW7 entries 17
HISTORICAL_ROOT_SCANNED jarvis-stage.tMoZzXpq entries 16
HISTORICAL_ROOT_SCANNED jarvis-hermes-bootstrap.jSgNMN1E entries 0
HISTORICAL_PM_COUNTS {"packaging": 0, "ruamel-yaml": 0, "tomli-w": 0, "truststore": 0}
HISTORICAL_ALL_MATCHED 0 OF 77
HISTORICAL_SCOPE {"candidate_count": 0, "entries": 64, "hashed_bytes": 0, "limit_count": 0, "limits": [], "roots_scanned": ["jarvis-reuse.pj6wmLVd", "jarvis-reuse-transfer.mbzsGSFL", "jarvis-gate-stage.IG6SpF6r", "jarvis-stage.1OGijxHW", "jarvis-stage.Xoc7PRW7", "jarvis-stage.tMoZzXpq", "jarvis-hermes-bootstrap.jSgNMN1E"]}
END_M02_HISTORICAL_WHEEL_STOCK_READ_ONLY

✅ Process 810144 has finished execution
```
Résultat : 7 racines, 64 entrées, 0 candidat, 0 hash, 0 limite signalée, 0/4 PM et 0/77 total. Aucun accès au contenu de modèle, service Quant, source ou autre projet. Les exclusions intentionnelles subsistent. Aucun nouveau relevé Quant effectué, conformément à l'interdiction d'accès ; ne pas prétendre prouver la continuité de Quant par ce lot.

## Verdict et prochaine décision

PASS_SCOPE_M02_DEDICATED_WHEEL_INVENTORY_EXECUTED et NO_MATCH_IN_BOUNDED_JARVIS_WHEEL_STOCK. Deux contrôles effectivement exécutés, terminés exit 0 ; 69 entrées au total, 0 candidat, 0 octet hashé. 0/4 PM, 0/76 base, 0/77 manifeste. UNKNOWN_WHEELHOUSE_AVAILABILITY hors périmètre : inventaire non exhaustif de l'hôte, fichiers renommés arbitrairement, variantes de wheels non sélectionnées, contenu d'archives/expanded cache, autres racines ou fichiers d'autres comptes non examinés. Les 77 correspondances métadonnées antérieures restent valides, non confondues avec stock. Pas de nouveau scan sans indice d'un stock JARVIS précis admissible. BLOCK_PM_LOCAL_WHEELS_NOT_FOUND_IN_SCOPE et BLOCK_PM_STORE_INTEGRATION_NOT_DEMONSTRATED, BLOCK_REAL_M02. Aucun téléchargement ni installation autorisé ou exécuté. Aucun nouvel accès Quant, aucune permission modifiée, aucun modèle, aucun service, aucune approbation personnelle rejouée. L'admission de cet inventaire est consommée dans son périmètre.

Préparation documentaire minimale suivante : quatre wheels PM purs Python, URL/taille/SHA256 extraits du pm/uv.lock exact, déjà inclus au manifeste vérifié, 275506 octets payload compressé (269.05 Kio), pas le trafic total. Aucun accès aux URLs de ces fichiers ni téléchargement à ce stade ; disponibilité CDN actuelle UNKNOWN. Ne pas demander 76 dépendances, build wheel ou fallback pour résoudre le seul bootstrap PM.

| Fichier exact | Octets | SHA256 |
|---|---:|---|
| packaging-26.3-py3-none-any.whl | 129956 | d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c |
| ruamel.yaml-0.18.16-py3-none-any.whl | 119858 | 048f26d64245bae57a4f9ef6feb5b552a386830ef7a826f235ffb804c59efbba |
| tomli_w-1.2.0-py3-none-any.whl | 6675 | 188306098d013b691fcadc011abd66727d3c414c571bb01b1a174ba8c983cf90 |
| truststore-0.10.5-py3-none-any.whl | 19017 | 9aaaedaefaf06d8b206278cf8b5012bc897f485a874503501e12d776df78951c |

URLs exactes du verrou :
- https://files.pythonhosted.org/packages/63/34/ba1c580383c9eada3711951fef0795c80b829a078d72188184bcab9dd527/packaging-26.3-py3-none-any.whl
- https://files.pythonhosted.org/packages/0f/73/bb1bc2529f852e7bf64a2dec885e89ff9f5cc7bbf6c9340eed30ff2c69c5/ruamel.yaml-0.18.16-py3-none-any.whl
- https://files.pythonhosted.org/packages/c7/18/c86eb8e0202e32dd3df50d43d7ff9854f8e0603945ff398974c1d91ac1ef/tomli_w-1.2.0-py3-none-any.whl
- https://files.pythonhosted.org/packages/51/e9/3a7820be2bb0fe53b6bc9c3be26d3d1158004e4c3ab953aa6840b955b1e9/truststore-0.10.5-py3-none-any.whl

Prochaine admission OWNER distincte, si coût supplémentaire exclu dans ce périmètre : acquisition exclusive de ces quatre fichiers vers nouveau wheelhouse privé dédié, sous identité dédiée, vérification taille et SHA256 locale au point d'usage ; aucune installation ni exécution de code wheel, aucun autre accès, pas de fallback. Admission financière précédente portait seulement sur deux archives Python/uv ; ne pas l'étendre implicitement, facture/quotas globaux UNKNOWN. Préparation de publication PM/native puis PM runtime avec quatre wheels requiert admission distincte et preuve de voie amont, selon reçu 338b8fb9. Si stock local alternatif attesté, REUSE avant acquisition. Aucune nouvelle commande prévue en arrière-plan. M02 reste BLOCK ; autres branches/jalons ne sont pas repris.

## Commandes originales (archive inerte, ne pas rejouer)

Historique appareil, lot A 22412 caractères :
```sh
sudo -n -u jarvis-qual -- /usr/bin/env -i HOME=/var/lib/jarvis-qual PATH=/usr/bin:/bin LANG=C /usr/bin/timeout 90 /usr/bin/python3 -I -B - <<'JARVIS_WHEEL_INVENTORY'
PINS=[{"name":"packaging","version":"26.3","cls":"D","size":129956,"sha":"d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c","filename":"packaging-26.3-py3-none-any.whl"},{"name":"ruamel-yaml","version":"0.18.16","cls":"D","size":119858,"sha":"048f26d64245bae57a4f9ef6feb5b552a386830ef7a826f235ffb804c59efbba","filename":"ruamel.yaml-0.18.16-py3-none-any.whl"},{"name":"tomli-w","version":"1.2.0","cls":"D","size":6675,"sha":"188306098d013b691fcadc011abd66727d3c414c571bb01b1a174ba8c983cf90","filename":"tomli_w-1.2.0-py3-none-any.whl"},{"name":"truststore","version":"0.10.5","cls":"D","size":19017,"sha":"9aaaedaefaf06d8b206278cf8b5012bc897f485a874503501e12d776df78951c","filename":"truststore-0.10.5-py3-none-any.whl"},{"name":"aiohappyeyeballs","version":"2.7.1","cls":"T","size":15038,"sha":"9243213661e29250eb41368e5daa826fc017156c3b8a11440826b2e3ed376472","filename":"aiohappyeyeballs-2.7.1-py3-none-any.whl"},{"name":"aiohttp","version":"3.14.5","cls":"D","size":1882422,"sha":"1eb8167961ec4dfcc8cb9dd50bd0ee72519f7ef496be95203e49e27b01618382","filename":"aiohttp-3.14.5-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"aiosignal","version":"1.4.0","cls":"T","size":7490,"sha":"053243f8b92b990551949e63930a839ff0cf0b0ebbe0597b0f3fb19e1a0fe82e","filename":"aiosignal-1.4.0-py3-none-any.whl"},{"name":"annotated-doc","version":"0.0.5","cls":"T","size":5302,"sha":"117bac03a25ede5df5440e855b32d556049ca169ead221505badf432fed4b101","filename":"annotated_doc-0.0.5-py3-none-any.whl"},{"name":"annotated-types","version":"0.8.0","cls":"T","size":13427,"sha":"f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0","filename":"annotated_types-0.8.0-py3-none-any.whl"},{"name":"anyio","version":"4.15.1","cls":"T","size":132079,"sha":"6152fdbbf9a77fdec97731721bebf7c4c44f7c29b424b0065826173efc7ed101","filename":"anyio-4.15.1-py3-none-any.whl"},{"name":"attrs","version":"26.1.0","cls":"T","size":67548,"sha":"c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309","filename":"attrs-26.1.0-py3-none-any.whl"},{"name":"browser-harness","version":"0.1.13","cls":"D","size":121123,"sha":"2491459e4bfc0ee8aea22dc6c4680fc0f791b7ba553446323c50d2883449d769","filename":"browser_harness-0.1.13-py3-none-any.whl"},{"name":"cdp-use","version":"1.4.5","cls":"T","size":350504,"sha":"8f8e2435e3a20e4009d2974144192cf3c132f6c2971338e156198814d9b91ecb","filename":"cdp_use-1.4.5-py3-none-any.whl"},{"name":"certifi","version":"2026.10.19","cls":"D","size":136464,"sha":"42d35340cc5b9ba78e818ddbff0c5b1c2b779de448a340fd1b989f5fa8670e1b","filename":"certifi-2026.10.19-py3-none-any.whl"},{"name":"cffi","version":"2.1.1","cls":"T","size":222328,"sha":"58acb8ab8e295e6c5ea12f888cbb13cf21511ef2a3303a23f4325c29d17fe5c1","filename":"cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl"},{"name":"charset-normalizer","version":"3.5.2","cls":"T","size":247095,"sha":"8d86d6fc60743dc916eb79e2eb1ec4818e21e427731543af40a3021851174a13","filename":"charset_normalizer-3.5.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"click","version":"8.5.0","cls":"T","size":125251,"sha":"255bc9599cf7748b4b1a446ccc735421bd08a2ae529a8b88597d3de5664ee360","filename":"click-8.5.0-py3-none-any.whl"},{"name":"croniter","version":"6.2.4","cls":"D","size":46677,"sha":"8ef3d544107a5c05a150a2d78f8bf5a8eb9c5c4d93405a736b824109574e3f4d","filename":"croniter-6.2.4-py3-none-any.whl"},{"name":"cryptography","version":"50.0.2","cls":"D","size":4731146,"sha":"79def8d059362e7831389ed3be0ecdf58a89386e1271e35dd9f5af84e81bffd0","filename":"cryptography-50.0.2-cp311-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.whl"},{"name":"defusedxml","version":"0.7.1","cls":"D","size":25604,"sha":"a352e7e428770286cc899e2542b6cdaedb2b4953ff269a210103ec58f6198a61","filename":"defusedxml-0.7.1-py2.py3-none-any.whl"},{"name":"distro","version":"1.9.0","cls":"T","size":20277,"sha":"7bffd925d65168f85027d8da9af6bddab658135b840670a223589bc0c8ef02b2","filename":"distro-1.9.0-py3-none-any.whl"},{"name":"fastapi","version":"0.133.1","cls":"D","size":109029,"sha":"658f34ba334605b1617a65adf2ea6461901bdb9af3a3080d63ff791ecf7dc2e2","filename":"fastapi-0.133.1-py3-none-any.whl"},{"name":"fetch-use","version":"0.4.0","cls":"T","size":9468,"sha":"b7885f2907e7920373fa75dcdb00afd6e603a25a9ee2151aa2881f5465e1a2c0","filename":"fetch_use-0.4.0-py3-none-any.whl"},{"name":"fire","version":"0.7.1","cls":"D","size":115945,"sha":"e43fd8a5033a9001e7e2973bab96070694b9f12f2e0ecf96d4683971b5ab1882","filename":"fire-0.7.1-py3-none-any.whl"},{"name":"firecrawl-anydoc","version":"0.2.4","cls":"D","size":3265363,"sha":"17720ba093820654162891d7995fd2dbae948b16fe1c174ba799bddfc0b92ad6","filename":"firecrawl_anydoc-0.2.4-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"},{"name":"frozenlist","version":"1.8.0","cls":"T","size":232015,"sha":"778a11b15673f6f1df23d9586f83c4846c471a8af693a22e066508b77d201ec8","filename":"frozenlist-1.8.0-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"h11","version":"0.16.0","cls":"T","size":37515,"sha":"63cf8bbe7522de3bf65932fda1d9c2772064ffb3dae62d55932da54b31cb6c86","filename":"h11-0.16.0-py3-none-any.whl"},{"name":"httpcore","version":"1.0.9","cls":"T","size":78784,"sha":"2d400746a40668fc9dec9810239072b40b4484b640a8c38fd654a024c7a1bf55","filename":"httpcore-1.0.9-py3-none-any.whl"},{"name":"httptools","version":"0.8.0","cls":"D","size":480865,"sha":"d76ad7b951387e3632c8716a9bb03ac5b45c5f16119aa409db0459520887944e","filename":"httptools-0.8.0-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"httpx","version":"0.28.1","cls":"D","size":73517,"sha":"d909fcccc110f8c7faf814ca82a9a4d816bc5a6dbfea25d6591d6985b8ba59ad","filename":"httpx-0.28.1-py3-none-any.whl"},{"name":"idna","version":"3.20","cls":"T","size":69583,"sha":"ab7ae7122974553370f0bdb919e1a960b2cd1bc1ef0276416d896db81c14582c","filename":"idna-3.20-py3-none-any.whl"},{"name":"jinja2","version":"3.1.6","cls":"D","size":134899,"sha":"85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67","filename":"jinja2-3.1.6-py3-none-any.whl"},{"name":"jiter","version":"0.17.0","cls":"T","size":343897,"sha":"dc0288ce39190ee33fe6e4ec73161eed34e7e2da509b525546ca061778d62b64","filename":"jiter-0.17.0-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"},{"name":"markdown","version":"3.11.2","cls":"D","size":114266,"sha":"f80390747a2a0ff2ba54da074ce4f862f72a6685f608cd2637b646a6d83993f5","filename":"markdown-3.11.2-py3-none-any.whl"},{"name":"markdown-it-py","version":"4.2.0","cls":"T","size":91687,"sha":"9f7ebbcd14fe59494226453aed97c1070d83f8d24b6fc3a3bcf9a38092641c4a","filename":"markdown_it_py-4.2.0-py3-none-any.whl"},{"name":"markupsafe","version":"3.0.4","cls":"T","size":24434,"sha":"1caa2fa5a6184fb233153b35f654e6687bd555476f6170f29d8ee9be1a8b0af9","filename":"markupsafe-3.0.4-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"mdurl","version":"0.1.2","cls":"T","size":9979,"sha":"84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8","filename":"mdurl-0.1.2-py3-none-any.whl"},{"name":"multidict","version":"6.9.1","cls":"T","size":329197,"sha":"989261c5f1735a165f2e4e87cf6d5f17ab734fa18f9ad0383d5adfcdaefce701","filename":"multidict-6.9.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"nemo-relay","version":"0.11.0","cls":"D","size":10390006,"sha":"b5c4d07ecfa35e09cf64c625c970778d8b0596143473ec29c25a8b33efa5c53c","filename":"nemo_relay-0.11.0-cp311-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"},{"name":"openai","version":"2.54.0","cls":"D","size":1660351,"sha":"89089789197ccdb87f173a03145ed1598d00795220c93e96cf712b1cbf5e5f2b","filename":"openai-2.54.0-py3-none-any.whl"},{"name":"pathspec","version":"1.1.1","cls":"D","size":57328,"sha":"a00ce642f577bf7f473932318056212bc4f8bfdf53128c78bbd5af0b9b20b189","filename":"pathspec-1.1.1-py3-none-any.whl"},{"name":"pillow","version":"13.0.0","cls":"D","size":6516058,"sha":"5933fcea5a5ba64c686f55c886a115cbfd92f2900460784a1e79909fdbafd7b6","filename":"pillow-13.0.0-cp314-cp314-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl"},{"name":"pillow-heif","version":"1.8.1","cls":"D","size":6418471,"sha":"0ba18074ad0bd4eb115544b902412c4526ff1a991a89f2951a04d7af40ba8e5a","filename":"pillow_heif-1.8.1-cp314-cp314-manylinux_2_26_aarch64.manylinux_2_28_aarch64.whl"},{"name":"prompt-toolkit","version":"3.0.53","cls":"D","size":392288,"sha":"01c0891d7f9237d5e339f7d3e42cdae80b7534abb1c7c0e3352efba6231492f2","filename":"prompt_toolkit-3.0.53-py3-none-any.whl"},{"name":"propcache","version":"0.5.4","cls":"T","size":232647,"sha":"251c63dd46a0659bb875cb254dc4c1e79ee91a847c737cd62373295afc2235dc","filename":"propcache-0.5.4-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"psutil","version":"7.2.2","cls":"D","size":156997,"sha":"b0726cecd84f9474419d67252add4ac0cd9811b04d61123054b9fb6f57df6e9e","filename":"psutil-7.2.2-cp36-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"ptyprocess","version":"0.7.0","cls":"D","size":13993,"sha":"4b41f3967fce3af57cc7e94b888626c18bf37a083e3651ca8feeb66d492fef35","filename":"ptyprocess-0.7.0-py2.py3-none-any.whl"},{"name":"pycparser","version":"3.11","cls":"T","size":51178,"sha":"51d5a8ba2be0bbe440b99d2112604c95bbbc3c2748a64260186c541e1729cd80","filename":"pycparser-3.11-py3-none-any.whl"},{"name":"pydantic","version":"2.14.1","cls":"D","size":488106,"sha":"9195d967ec791692a04438115466764fb8b9a27b31f14a760437694f40d6b454","filename":"pydantic-2.14.1-py3-none-any.whl"},{"name":"pydantic-core","version":"2.50.1","cls":"T","size":2049435,"sha":"0036473f5583e6a60e50b8b21651511564277a3f05cc5dab8cf579f552cd5f6c","filename":"pydantic_core-2.50.1-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"},{"name":"pygments","version":"2.21.0","cls":"T","size":1250147,"sha":"2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9","filename":"pygments-2.21.0-py3-none-any.whl"},{"name":"pyjwt","version":"2.15.1","cls":"D","size":33860,"sha":"42d59d631f7768a1028a64c7ff581a9bf7519804daf91fc5b6c56e30eec5e193","filename":"pyjwt-2.15.1-py3-none-any.whl"},{"name":"pypng","version":"0.20220715.0","cls":"T","size":58057,"sha":"4a43e969b8f5aaafb2a415536c1a8ec7e341cd6a3f957fd5b5f32a4cfeed902c","filename":"pypng-0.20220715.0-py3-none-any.whl"},{"name":"python-dateutil","version":"2.9.0.post0","cls":"T","size":229892,"sha":"a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427","filename":"python_dateutil-2.9.0.post0-py2.py3-none-any.whl"},{"name":"python-dotenv","version":"1.2.4","cls":"D","size":23266,"sha":"42269a8a5b3fd54ffa6f3d84b18abed50064717576b4ecf03dc4a55d8aa04fdc","filename":"python_dotenv-1.2.4-py3-none-any.whl"},{"name":"python-multipart","version":"0.0.32","cls":"D","size":30042,"sha":"ff6d3f776f16878c894e52e107296ffc890e913c611b1a4ec6c44e2821fe2e23","filename":"python_multipart-0.0.32-py3-none-any.whl"},{"name":"qrcode","version":"7.4.2","cls":"D","size":46197,"sha":"581dca7a029bcb2deef5d01068e39093e80ef00b4a61098a2182eac59d01643a","filename":"qrcode-7.4.2-py3-none-any.whl"},{"name":"requests","version":"2.34.2","cls":"D","size":73075,"sha":"2a0d60c172f83ac6ab31e4554906c0f3b3588d37b5cb939b1c061f4907e278e0","filename":"requests-2.34.2-py3-none-any.whl"},{"name":"resvg-py","version":"0.5.0","cls":"D","size":1414542,"sha":"1e66216f78c84a27d34ce75f4535d8e26565771be4f1848ddc71e8a7ce78973a","filename":"resvg_py-0.5.0-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"},{"name":"rich","version":"14.3.4","cls":"D","size":310480,"sha":"07e7adb4690f68864777b1450859253bed81a99a31ac321ac1817b2313558952","filename":"rich-14.3.4-py3-none-any.whl"},{"name":"ruamel-yaml-clib","version":"0.2.15","cls":"D","size":746944,"sha":"bfd309b316228acecfa30670c3887dcedf9b7a44ea39e2101e75d2654522acd4","filename":"ruamel_yaml_clib-0.2.15-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"setuptools","version":"84.1.0","cls":"B","size":819380,"sha":"5231689c6ac8156cd155cfb98c3fd6fb252c3e7e9bd3d78b64d3c55f132624c9","filename":"setuptools-84.1.0-py3-none-any.whl"},{"name":"six","version":"1.17.0","cls":"T","size":11050,"sha":"4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274","filename":"six-1.17.0-py2.py3-none-any.whl"},{"name":"sniffio","version":"1.3.1","cls":"T","size":10235,"sha":"2f6da418d1f1e0fddd844478f41680e794e6051915791a034ff65e5f100525a2","filename":"sniffio-1.3.1-py3-none-any.whl"},{"name":"snowballstemmer","version":"3.1.1","cls":"D","size":104164,"sha":"7e207fa178741da09cdee59d3ecec3827ad5f92b1fc5c9ff3755b639f71f5752","filename":"snowballstemmer-3.1.1-py3-none-any.whl"},{"name":"socksio","version":"1.0.0","cls":"T","size":12763,"sha":"95dc1f15f9b34e8d7b16f06d74b8ccf48f609af32ab33c608d08761c5dcbb1f3","filename":"socksio-1.0.0-py3-none-any.whl"},{"name":"starlette","version":"1.9.0","cls":"T","size":80335,"sha":"fd3f159936e882d06c1108f84688f7cda2cf85fc6a592a50edbd175e882c2ddc","filename":"starlette-1.9.0-py3-none-any.whl"},{"name":"termcolor","version":"3.3.0","cls":"T","size":7734,"sha":"cf642efadaf0a8ebbbf4bc7a31cec2f9b5f21a9f726f4ccbb08192c9c26f43a5","filename":"termcolor-3.3.0-py3-none-any.whl"},{"name":"tqdm","version":"4.70.1","cls":"T","size":80199,"sha":"c293e525e6fef9c20e8728fd4612df02a0aa31bb5fe91ecd93e123b1b7bffa73","filename":"tqdm-4.70.1-py3-none-any.whl"},{"name":"typing-extensions","version":"4.16.0","cls":"T","size":45571,"sha":"481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8","filename":"typing_extensions-4.16.0-py3-none-any.whl"},{"name":"typing-inspection","version":"0.4.4","cls":"T","size":14750,"sha":"65b8397ba37ccbce054456aaccddfc91e6e3083c92824df348d96ca832f3f147","filename":"typing_inspection-0.4.4-py3-none-any.whl"},{"name":"urllib3","version":"2.8.0","cls":"D","size":135717,"sha":"0cf3cae568d36aa9576b28dfb35f11328f1cb974ca7647d9475ebb86c75ac6e3","filename":"urllib3-2.8.0-py3-none-any.whl"},{"name":"uvicorn","version":"0.54.0","cls":"D","size":87427,"sha":"505bdb0f318731d45f1f712071fc781a8981f6847a31c902c9f5e652d4f67faf","filename":"uvicorn-0.54.0-py3-none-any.whl"},{"name":"watchfiles","version":"1.3.0","cls":"D","size":454994,"sha":"4af9c464d410e8c44b58ddf1cbec7c3a02c1cb2c6c80df9c74659ba2fbda0ab5","filename":"watchfiles-1.3.0-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"},{"name":"wcwidth","version":"0.9.2","cls":"T","size":771632,"sha":"674b518af28d38ee645ff97b74f5760abee5fad4bac74413bfc4b881ef2ce724","filename":"wcwidth-0.9.2-cp310-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.whl"},{"name":"websockets","version":"15.0.1","cls":"D","size":169743,"sha":"f7a866fbc1e97b5c617ee4116daaa09b722101d4a3c170c787450ba409f9736f","filename":"websockets-15.0.1-py3-none-any.whl"},{"name":"yarl","version":"1.25.1","cls":"T","size":116025,"sha":"77e5099b99b37f3cf79c246998ca9f7313a78054cd1809ec46bc1afad47e1c4c","filename":"yarl-1.25.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"}]
import os,sys,stat,hashlib,time,json
def need(ok,msg):
    if not ok: raise RuntimeError(msg)
HOME="/var/lib/jarvis-qual"
D_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_NOATIME
F_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_NOATIME
MAX_ENTRIES=30000
MAX_DEPTH=8
MAX_HASH_BYTES=160*1024**2
deadline=time.monotonic()+80
need(os.uname().nodename=="quant-p0-targer" and os.uname().machine=="aarch64","HOST_MISMATCH")
need(os.getuid()==994 and os.geteuid()==994 and os.getgid()==987 and os.getgroups()==[987],"IDENTITY_MISMATCH")
root=os.open(HOME,D_FLAGS)
st=os.fstat(root)
need(st.st_uid==994 and st.st_gid==987 and stat.S_IMODE(st.st_mode)==0o700 and os.path.realpath(HOME)==HOME,"HOME_BOUNDARY")
device=st.st_dev
names={p["filename"]:p for p in PINS}
hashes={p["sha"]:p for p in PINS}
need(len(names)==len(hashes)==77,"MANIFEST_DUPLICATE")
matches={p["name"]:[] for p in PINS}
candidates=[]
limits=[]
seen=set()
entry_count=0
hashed_bytes=0
roots_seen=[]
def issue(code,rel):
    if len(limits)<100:limits.append((code,rel))
def check_dir(fd):
    s=os.fstat(fd)
    need(stat.S_ISDIR(s.st_mode) and s.st_dev==device and s.st_uid==994,"DIRECTORY_BOUNDARY")
    return s
def open_rel(parts):
    fd=os.dup(root)
    try:
        for part in parts:
            child=os.open(part,D_FLAGS,dir_fd=fd)
            os.close(fd);fd=child
            check_dir(fd)
        return fd
    except BaseException:
        os.close(fd);raise
def candidate(fd,name,rel,parent):
    p=names.get(name)
    if p is None and parent.startswith("fetch-"):
        p=hashes.get(parent[6:])
    if p is None:return
    try:s=os.stat(name,dir_fd=fd,follow_symlinks=False)
    except OSError as e:issue("CANDIDATE_STAT_"+str(e.errno),rel);return
    if not stat.S_ISREG(s.st_mode) or s.st_dev!=device or s.st_uid!=994 or s.st_nlink!=1:
        issue("CANDIDATE_NOT_PRIVATE_REGULAR",rel);return
    if s.st_size!=p["size"]:
        print("SIZE_MISMATCH",p["name"],s.st_size,rel,flush=True);return
    candidates.append((p,rel,s))
def walk(fd,parts,recursive,depth=0):
    global entry_count
    s=check_dir(fd)
    ident=(s.st_dev,s.st_ino)
    if ident in seen:return
    seen.add(ident)
    if depth>MAX_DEPTH:
        issue("DEPTH_LIMIT","/".join(parts));return
    with os.scandir(fd) as it:
        for e in it:
            entry_count+=1
            if entry_count>MAX_ENTRIES or time.monotonic()>deadline:
                raise RuntimeError("INVENTORY_BOUND_REACHED")
            name=e.name
            rel="/".join(parts+[name])
            candidate(fd,name,rel,parts[-1] if parts else "")
            if recursive and name not in {".git","node_modules","__pycache__","credentials","secrets","models","projects","workspaces","sessions","logs"}:
                try:
                    if e.is_symlink(): 
                        if name in names or name.startswith("fetch-"):issue("SYMLINK_REFUSED",rel)
                        continue
                    if e.is_dir(follow_symlinks=False):
                        child=os.open(name,D_FLAGS,dir_fd=fd)
                        try:walk(child,parts+[name],True,depth+1)
                        finally:os.close(child)
                except (OSError,RuntimeError) as err:
                    if str(err)=="INVENTORY_BOUND_REACHED":raise
                    issue("DIRECTORY_REFUSED",rel)
def identity(s):
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_uid,s.st_nlink)
print("PASS_DEDICATED_WHEEL_INVENTORY_IDENTITY",os.getuid(),os.getgid(),flush=True)
try:
    # Top-level entries: only explicit dependency stock names, no traversal of source/toolchain or general HOME.
    stock_prefixes=("wheelhouse","wheels","deps","dependencies","dependency-stock","offline","stock","uv-cache","pip-cache","wheel-cache")
    selected=[]
    for n in os.listdir(root):
        if any(n==x or n.startswith(x+"-") or n.startswith(x+"_") for x in stock_prefixes):
            selected.append([n])
    explicit=[[".cache","uv"],[".cache","pip"],[".hermes","tools"],[".hermes","cache"],[".hermes","wheelhouse"],["hermes-source","wheelhouse"],["toolchain-pins-20261212"]]
    walk(root,[],False)
    for parts in sorted(selected+explicit):
        rel="/".join(parts)
        try:fd=open_rel(parts)
        except FileNotFoundError:
            print("ROOT_ABSENT",rel,flush=True);continue
        except (OSError,RuntimeError) as e:
            issue("ROOT_REFUSED",rel);continue
        try:
            roots_seen.append(rel)
            prior=entry_count
            walk(fd,parts,True)
            print("ROOT_SCANNED",rel,"entries",entry_count-prior,flush=True)
        finally:os.close(fd)
    priority={p["name"]:i for i,p in enumerate(PINS)}
    for p,rel,old in sorted(candidates,key=lambda x:(priority[x[0]["name"]],x[1])):
        if time.monotonic()>deadline or hashed_bytes+p["size"]>MAX_HASH_BYTES:
            raise RuntimeError("HASH_BOUND_REACHED")
        parts=rel.split("/")
        fd=open_rel(parts[:-1])
        try:
            f=os.open(parts[-1],F_FLAGS,dir_fd=fd)
            try:
                before=os.fstat(f)
                need(stat.S_ISREG(before.st_mode) and identity(before)==identity(old),"CANDIDATE_CHANGED")
                with os.fdopen(f,"rb",closefd=False) as data:
                    sha=hashlib.file_digest(data,"sha256").hexdigest()
                need(identity(before)==identity(os.fstat(f)),"CANDIDATE_CHANGED_DURING_HASH")
                hashed_bytes+=p["size"]
                if sha==p["sha"]:
                    matches[p["name"]].append(rel)
                    print("PIN_MATCH",p["name"],p["version"],p["size"],sha,rel,flush=True)
                else:print("PIN_HASH_MISMATCH",p["name"],p["size"],sha,rel,flush=True)
            finally:os.close(f)
        except (OSError,RuntimeError) as e:
            issue("HASH_REFUSED_OR_CHANGED",rel)
        finally:os.close(fd)
    pm=[p for p in PINS[:4]]
    missing=[p for p in PINS if not matches[p["name"]]]
    print("PM_PIN_MATCH_COUNTS",json.dumps({p["name"]:len(matches[p["name"]]) for p in pm},sort_keys=True),flush=True)
    print("PM_MISSING_PAYLOAD_BYTES",sum(p["size"] for p in pm if not matches[p["name"]]),flush=True)
    print("BASE_MATCHED",sum(p["cls"]!="B" and bool(matches[p["name"]]) for p in PINS),"OF",76,flush=True)
    print("ALL_MATCHED",77-len(missing),"OF",77,flush=True)
    print("BASE_UNMATCHED_PAYLOAD_BYTES",sum(p["size"] for p in missing if p["cls"]!="B"),flush=True)
    print("BUILD_MATCHED",bool(matches["setuptools"]),flush=True)
    print("INVENTORY_SCOPE",json.dumps({"roots_scanned":roots_seen,"entries":entry_count,"candidate_count":len(candidates),"hashed_bytes":hashed_bytes,"limits":limits},sort_keys=True),flush=True)
    if limits:print("UNKNOWN_PARTIAL_SCOPE_LIMITS",len(limits),flush=True)
    print("END_M02_WHEELHOUSE_READ_ONLY",flush=True)
except Exception as e:
    print("BLOCK_WHEEL_INVENTORY",type(e).__name__,str(e),flush=True);sys.exit(2)
finally:os.close(root)

JARVIS_WHEEL_INVENTORY
```

Lot B 20539 caractères :
```sh
/usr/bin/env -i HOME=/home/ubuntu PATH=/usr/bin:/bin LANG=C /usr/bin/timeout 75 /usr/bin/python3 -I -B - <<'JARVIS_HISTORICAL_WHEELS'
PINS=[{"name":"packaging","version":"26.3","cls":"D","size":129956,"sha":"d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c","filename":"packaging-26.3-py3-none-any.whl"},{"name":"ruamel-yaml","version":"0.18.16","cls":"D","size":119858,"sha":"048f26d64245bae57a4f9ef6feb5b552a386830ef7a826f235ffb804c59efbba","filename":"ruamel.yaml-0.18.16-py3-none-any.whl"},{"name":"tomli-w","version":"1.2.0","cls":"D","size":6675,"sha":"188306098d013b691fcadc011abd66727d3c414c571bb01b1a174ba8c983cf90","filename":"tomli_w-1.2.0-py3-none-any.whl"},{"name":"truststore","version":"0.10.5","cls":"D","size":19017,"sha":"9aaaedaefaf06d8b206278cf8b5012bc897f485a874503501e12d776df78951c","filename":"truststore-0.10.5-py3-none-any.whl"},{"name":"aiohappyeyeballs","version":"2.7.1","cls":"T","size":15038,"sha":"9243213661e29250eb41368e5daa826fc017156c3b8a11440826b2e3ed376472","filename":"aiohappyeyeballs-2.7.1-py3-none-any.whl"},{"name":"aiohttp","version":"3.14.5","cls":"D","size":1882422,"sha":"1eb8167961ec4dfcc8cb9dd50bd0ee72519f7ef496be95203e49e27b01618382","filename":"aiohttp-3.14.5-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"aiosignal","version":"1.4.0","cls":"T","size":7490,"sha":"053243f8b92b990551949e63930a839ff0cf0b0ebbe0597b0f3fb19e1a0fe82e","filename":"aiosignal-1.4.0-py3-none-any.whl"},{"name":"annotated-doc","version":"0.0.5","cls":"T","size":5302,"sha":"117bac03a25ede5df5440e855b32d556049ca169ead221505badf432fed4b101","filename":"annotated_doc-0.0.5-py3-none-any.whl"},{"name":"annotated-types","version":"0.8.0","cls":"T","size":13427,"sha":"f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0","filename":"annotated_types-0.8.0-py3-none-any.whl"},{"name":"anyio","version":"4.15.1","cls":"T","size":132079,"sha":"6152fdbbf9a77fdec97731721bebf7c4c44f7c29b424b0065826173efc7ed101","filename":"anyio-4.15.1-py3-none-any.whl"},{"name":"attrs","version":"26.1.0","cls":"T","size":67548,"sha":"c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309","filename":"attrs-26.1.0-py3-none-any.whl"},{"name":"browser-harness","version":"0.1.13","cls":"D","size":121123,"sha":"2491459e4bfc0ee8aea22dc6c4680fc0f791b7ba553446323c50d2883449d769","filename":"browser_harness-0.1.13-py3-none-any.whl"},{"name":"cdp-use","version":"1.4.5","cls":"T","size":350504,"sha":"8f8e2435e3a20e4009d2974144192cf3c132f6c2971338e156198814d9b91ecb","filename":"cdp_use-1.4.5-py3-none-any.whl"},{"name":"certifi","version":"2026.10.19","cls":"D","size":136464,"sha":"42d35340cc5b9ba78e818ddbff0c5b1c2b779de448a340fd1b989f5fa8670e1b","filename":"certifi-2026.10.19-py3-none-any.whl"},{"name":"cffi","version":"2.1.1","cls":"T","size":222328,"sha":"58acb8ab8e295e6c5ea12f888cbb13cf21511ef2a3303a23f4325c29d17fe5c1","filename":"cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl"},{"name":"charset-normalizer","version":"3.5.2","cls":"T","size":247095,"sha":"8d86d6fc60743dc916eb79e2eb1ec4818e21e427731543af40a3021851174a13","filename":"charset_normalizer-3.5.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"click","version":"8.5.0","cls":"T","size":125251,"sha":"255bc9599cf7748b4b1a446ccc735421bd08a2ae529a8b88597d3de5664ee360","filename":"click-8.5.0-py3-none-any.whl"},{"name":"croniter","version":"6.2.4","cls":"D","size":46677,"sha":"8ef3d544107a5c05a150a2d78f8bf5a8eb9c5c4d93405a736b824109574e3f4d","filename":"croniter-6.2.4-py3-none-any.whl"},{"name":"cryptography","version":"50.0.2","cls":"D","size":4731146,"sha":"79def8d059362e7831389ed3be0ecdf58a89386e1271e35dd9f5af84e81bffd0","filename":"cryptography-50.0.2-cp311-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.whl"},{"name":"defusedxml","version":"0.7.1","cls":"D","size":25604,"sha":"a352e7e428770286cc899e2542b6cdaedb2b4953ff269a210103ec58f6198a61","filename":"defusedxml-0.7.1-py2.py3-none-any.whl"},{"name":"distro","version":"1.9.0","cls":"T","size":20277,"sha":"7bffd925d65168f85027d8da9af6bddab658135b840670a223589bc0c8ef02b2","filename":"distro-1.9.0-py3-none-any.whl"},{"name":"fastapi","version":"0.133.1","cls":"D","size":109029,"sha":"658f34ba334605b1617a65adf2ea6461901bdb9af3a3080d63ff791ecf7dc2e2","filename":"fastapi-0.133.1-py3-none-any.whl"},{"name":"fetch-use","version":"0.4.0","cls":"T","size":9468,"sha":"b7885f2907e7920373fa75dcdb00afd6e603a25a9ee2151aa2881f5465e1a2c0","filename":"fetch_use-0.4.0-py3-none-any.whl"},{"name":"fire","version":"0.7.1","cls":"D","size":115945,"sha":"e43fd8a5033a9001e7e2973bab96070694b9f12f2e0ecf96d4683971b5ab1882","filename":"fire-0.7.1-py3-none-any.whl"},{"name":"firecrawl-anydoc","version":"0.2.4","cls":"D","size":3265363,"sha":"17720ba093820654162891d7995fd2dbae948b16fe1c174ba799bddfc0b92ad6","filename":"firecrawl_anydoc-0.2.4-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"},{"name":"frozenlist","version":"1.8.0","cls":"T","size":232015,"sha":"778a11b15673f6f1df23d9586f83c4846c471a8af693a22e066508b77d201ec8","filename":"frozenlist-1.8.0-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"h11","version":"0.16.0","cls":"T","size":37515,"sha":"63cf8bbe7522de3bf65932fda1d9c2772064ffb3dae62d55932da54b31cb6c86","filename":"h11-0.16.0-py3-none-any.whl"},{"name":"httpcore","version":"1.0.9","cls":"T","size":78784,"sha":"2d400746a40668fc9dec9810239072b40b4484b640a8c38fd654a024c7a1bf55","filename":"httpcore-1.0.9-py3-none-any.whl"},{"name":"httptools","version":"0.8.0","cls":"D","size":480865,"sha":"d76ad7b951387e3632c8716a9bb03ac5b45c5f16119aa409db0459520887944e","filename":"httptools-0.8.0-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"httpx","version":"0.28.1","cls":"D","size":73517,"sha":"d909fcccc110f8c7faf814ca82a9a4d816bc5a6dbfea25d6591d6985b8ba59ad","filename":"httpx-0.28.1-py3-none-any.whl"},{"name":"idna","version":"3.20","cls":"T","size":69583,"sha":"ab7ae7122974553370f0bdb919e1a960b2cd1bc1ef0276416d896db81c14582c","filename":"idna-3.20-py3-none-any.whl"},{"name":"jinja2","version":"3.1.6","cls":"D","size":134899,"sha":"85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67","filename":"jinja2-3.1.6-py3-none-any.whl"},{"name":"jiter","version":"0.17.0","cls":"T","size":343897,"sha":"dc0288ce39190ee33fe6e4ec73161eed34e7e2da509b525546ca061778d62b64","filename":"jiter-0.17.0-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"},{"name":"markdown","version":"3.11.2","cls":"D","size":114266,"sha":"f80390747a2a0ff2ba54da074ce4f862f72a6685f608cd2637b646a6d83993f5","filename":"markdown-3.11.2-py3-none-any.whl"},{"name":"markdown-it-py","version":"4.2.0","cls":"T","size":91687,"sha":"9f7ebbcd14fe59494226453aed97c1070d83f8d24b6fc3a3bcf9a38092641c4a","filename":"markdown_it_py-4.2.0-py3-none-any.whl"},{"name":"markupsafe","version":"3.0.4","cls":"T","size":24434,"sha":"1caa2fa5a6184fb233153b35f654e6687bd555476f6170f29d8ee9be1a8b0af9","filename":"markupsafe-3.0.4-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"mdurl","version":"0.1.2","cls":"T","size":9979,"sha":"84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8","filename":"mdurl-0.1.2-py3-none-any.whl"},{"name":"multidict","version":"6.9.1","cls":"T","size":329197,"sha":"989261c5f1735a165f2e4e87cf6d5f17ab734fa18f9ad0383d5adfcdaefce701","filename":"multidict-6.9.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"nemo-relay","version":"0.11.0","cls":"D","size":10390006,"sha":"b5c4d07ecfa35e09cf64c625c970778d8b0596143473ec29c25a8b33efa5c53c","filename":"nemo_relay-0.11.0-cp311-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"},{"name":"openai","version":"2.54.0","cls":"D","size":1660351,"sha":"89089789197ccdb87f173a03145ed1598d00795220c93e96cf712b1cbf5e5f2b","filename":"openai-2.54.0-py3-none-any.whl"},{"name":"pathspec","version":"1.1.1","cls":"D","size":57328,"sha":"a00ce642f577bf7f473932318056212bc4f8bfdf53128c78bbd5af0b9b20b189","filename":"pathspec-1.1.1-py3-none-any.whl"},{"name":"pillow","version":"13.0.0","cls":"D","size":6516058,"sha":"5933fcea5a5ba64c686f55c886a115cbfd92f2900460784a1e79909fdbafd7b6","filename":"pillow-13.0.0-cp314-cp314-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl"},{"name":"pillow-heif","version":"1.8.1","cls":"D","size":6418471,"sha":"0ba18074ad0bd4eb115544b902412c4526ff1a991a89f2951a04d7af40ba8e5a","filename":"pillow_heif-1.8.1-cp314-cp314-manylinux_2_26_aarch64.manylinux_2_28_aarch64.whl"},{"name":"prompt-toolkit","version":"3.0.53","cls":"D","size":392288,"sha":"01c0891d7f9237d5e339f7d3e42cdae80b7534abb1c7c0e3352efba6231492f2","filename":"prompt_toolkit-3.0.53-py3-none-any.whl"},{"name":"propcache","version":"0.5.4","cls":"T","size":232647,"sha":"251c63dd46a0659bb875cb254dc4c1e79ee91a847c737cd62373295afc2235dc","filename":"propcache-0.5.4-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"psutil","version":"7.2.2","cls":"D","size":156997,"sha":"b0726cecd84f9474419d67252add4ac0cd9811b04d61123054b9fb6f57df6e9e","filename":"psutil-7.2.2-cp36-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"ptyprocess","version":"0.7.0","cls":"D","size":13993,"sha":"4b41f3967fce3af57cc7e94b888626c18bf37a083e3651ca8feeb66d492fef35","filename":"ptyprocess-0.7.0-py2.py3-none-any.whl"},{"name":"pycparser","version":"3.11","cls":"T","size":51178,"sha":"51d5a8ba2be0bbe440b99d2112604c95bbbc3c2748a64260186c541e1729cd80","filename":"pycparser-3.11-py3-none-any.whl"},{"name":"pydantic","version":"2.14.1","cls":"D","size":488106,"sha":"9195d967ec791692a04438115466764fb8b9a27b31f14a760437694f40d6b454","filename":"pydantic-2.14.1-py3-none-any.whl"},{"name":"pydantic-core","version":"2.50.1","cls":"T","size":2049435,"sha":"0036473f5583e6a60e50b8b21651511564277a3f05cc5dab8cf579f552cd5f6c","filename":"pydantic_core-2.50.1-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"},{"name":"pygments","version":"2.21.0","cls":"T","size":1250147,"sha":"2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9","filename":"pygments-2.21.0-py3-none-any.whl"},{"name":"pyjwt","version":"2.15.1","cls":"D","size":33860,"sha":"42d59d631f7768a1028a64c7ff581a9bf7519804daf91fc5b6c56e30eec5e193","filename":"pyjwt-2.15.1-py3-none-any.whl"},{"name":"pypng","version":"0.20220715.0","cls":"T","size":58057,"sha":"4a43e969b8f5aaafb2a415536c1a8ec7e341cd6a3f957fd5b5f32a4cfeed902c","filename":"pypng-0.20220715.0-py3-none-any.whl"},{"name":"python-dateutil","version":"2.9.0.post0","cls":"T","size":229892,"sha":"a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427","filename":"python_dateutil-2.9.0.post0-py2.py3-none-any.whl"},{"name":"python-dotenv","version":"1.2.4","cls":"D","size":23266,"sha":"42269a8a5b3fd54ffa6f3d84b18abed50064717576b4ecf03dc4a55d8aa04fdc","filename":"python_dotenv-1.2.4-py3-none-any.whl"},{"name":"python-multipart","version":"0.0.32","cls":"D","size":30042,"sha":"ff6d3f776f16878c894e52e107296ffc890e913c611b1a4ec6c44e2821fe2e23","filename":"python_multipart-0.0.32-py3-none-any.whl"},{"name":"qrcode","version":"7.4.2","cls":"D","size":46197,"sha":"581dca7a029bcb2deef5d01068e39093e80ef00b4a61098a2182eac59d01643a","filename":"qrcode-7.4.2-py3-none-any.whl"},{"name":"requests","version":"2.34.2","cls":"D","size":73075,"sha":"2a0d60c172f83ac6ab31e4554906c0f3b3588d37b5cb939b1c061f4907e278e0","filename":"requests-2.34.2-py3-none-any.whl"},{"name":"resvg-py","version":"0.5.0","cls":"D","size":1414542,"sha":"1e66216f78c84a27d34ce75f4535d8e26565771be4f1848ddc71e8a7ce78973a","filename":"resvg_py-0.5.0-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"},{"name":"rich","version":"14.3.4","cls":"D","size":310480,"sha":"07e7adb4690f68864777b1450859253bed81a99a31ac321ac1817b2313558952","filename":"rich-14.3.4-py3-none-any.whl"},{"name":"ruamel-yaml-clib","version":"0.2.15","cls":"D","size":746944,"sha":"bfd309b316228acecfa30670c3887dcedf9b7a44ea39e2101e75d2654522acd4","filename":"ruamel_yaml_clib-0.2.15-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"},{"name":"setuptools","version":"84.1.0","cls":"B","size":819380,"sha":"5231689c6ac8156cd155cfb98c3fd6fb252c3e7e9bd3d78b64d3c55f132624c9","filename":"setuptools-84.1.0-py3-none-any.whl"},{"name":"six","version":"1.17.0","cls":"T","size":11050,"sha":"4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274","filename":"six-1.17.0-py2.py3-none-any.whl"},{"name":"sniffio","version":"1.3.1","cls":"T","size":10235,"sha":"2f6da418d1f1e0fddd844478f41680e794e6051915791a034ff65e5f100525a2","filename":"sniffio-1.3.1-py3-none-any.whl"},{"name":"snowballstemmer","version":"3.1.1","cls":"D","size":104164,"sha":"7e207fa178741da09cdee59d3ecec3827ad5f92b1fc5c9ff3755b639f71f5752","filename":"snowballstemmer-3.1.1-py3-none-any.whl"},{"name":"socksio","version":"1.0.0","cls":"T","size":12763,"sha":"95dc1f15f9b34e8d7b16f06d74b8ccf48f609af32ab33c608d08761c5dcbb1f3","filename":"socksio-1.0.0-py3-none-any.whl"},{"name":"starlette","version":"1.9.0","cls":"T","size":80335,"sha":"fd3f159936e882d06c1108f84688f7cda2cf85fc6a592a50edbd175e882c2ddc","filename":"starlette-1.9.0-py3-none-any.whl"},{"name":"termcolor","version":"3.3.0","cls":"T","size":7734,"sha":"cf642efadaf0a8ebbbf4bc7a31cec2f9b5f21a9f726f4ccbb08192c9c26f43a5","filename":"termcolor-3.3.0-py3-none-any.whl"},{"name":"tqdm","version":"4.70.1","cls":"T","size":80199,"sha":"c293e525e6fef9c20e8728fd4612df02a0aa31bb5fe91ecd93e123b1b7bffa73","filename":"tqdm-4.70.1-py3-none-any.whl"},{"name":"typing-extensions","version":"4.16.0","cls":"T","size":45571,"sha":"481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8","filename":"typing_extensions-4.16.0-py3-none-any.whl"},{"name":"typing-inspection","version":"0.4.4","cls":"T","size":14750,"sha":"65b8397ba37ccbce054456aaccddfc91e6e3083c92824df348d96ca832f3f147","filename":"typing_inspection-0.4.4-py3-none-any.whl"},{"name":"urllib3","version":"2.8.0","cls":"D","size":135717,"sha":"0cf3cae568d36aa9576b28dfb35f11328f1cb974ca7647d9475ebb86c75ac6e3","filename":"urllib3-2.8.0-py3-none-any.whl"},{"name":"uvicorn","version":"0.54.0","cls":"D","size":87427,"sha":"505bdb0f318731d45f1f712071fc781a8981f6847a31c902c9f5e652d4f67faf","filename":"uvicorn-0.54.0-py3-none-any.whl"},{"name":"watchfiles","version":"1.3.0","cls":"D","size":454994,"sha":"4af9c464d410e8c44b58ddf1cbec7c3a02c1cb2c6c80df9c74659ba2fbda0ab5","filename":"watchfiles-1.3.0-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"},{"name":"wcwidth","version":"0.9.2","cls":"T","size":771632,"sha":"674b518af28d38ee645ff97b74f5760abee5fad4bac74413bfc4b881ef2ce724","filename":"wcwidth-0.9.2-cp310-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.whl"},{"name":"websockets","version":"15.0.1","cls":"D","size":169743,"sha":"f7a866fbc1e97b5c617ee4116daaa09b722101d4a3c170c787450ba409f9736f","filename":"websockets-15.0.1-py3-none-any.whl"},{"name":"yarl","version":"1.25.1","cls":"T","size":116025,"sha":"77e5099b99b37f3cf79c246998ca9f7313a78054cd1809ec46bc1afad47e1c4c","filename":"yarl-1.25.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"}]
import os,stat,hashlib,time,json,sys
def need(ok,msg):
    if not ok: raise RuntimeError(msg)
need(os.uname().nodename=="quant-p0-targer" and os.uname().machine=="aarch64" and os.getuid()==1001 and os.geteuid()==1001,"IDENTITY_OR_HOST")
roots=["jarvis-reuse.pj6wmLVd","jarvis-reuse-transfer.mbzsGSFL","jarvis-gate-stage.IG6SpF6r","jarvis-stage.1OGijxHW","jarvis-stage.Xoc7PRW7","jarvis-stage.tMoZzXpq","jarvis-hermes-bootstrap.jSgNMN1E"]
base="/home/ubuntu"
D=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_NOATIME
F=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_NOATIME
pins={p["filename"]:p for p in PINS}
prefix=("wheelhouse","wheels","deps","dependencies","dependency-stock","offline","stock","uv-cache","pip-cache","wheel-cache")
skip={".git","node_modules","__pycache__","credentials","secrets","models","projects","workspaces","sessions","logs","hermes-source"}
count=0
nbytes=0
cand=[]
limits=[]
hits={}
scanned=[]
deadline=time.monotonic()+60
def sig(s):
    return s.st_dev,s.st_ino,s.st_uid,s.st_nlink,s.st_size,s.st_ctime_ns,s.st_mtime_ns
def scan(fd,parts,device,deep=False,depth=0):
    global count
    s=os.fstat(fd)
    need(stat.S_ISDIR(s.st_mode) and s.st_uid==1001 and s.st_dev==device,"DIR_BOUNDARY")
    if depth>8:
        limits.append(("DEPTH","/".join(parts)));return
    with os.scandir(fd) as entries:
        for e in entries:
            count+=1
            if count>20000 or time.monotonic()>deadline:raise RuntimeError("BOUND")
            n=e.name;rel="/".join(parts+[n])
            if n in pins:
                p=pins[n]
                try:
                    t=os.stat(n,dir_fd=fd,follow_symlinks=False)
                    if stat.S_ISREG(t.st_mode) and t.st_uid==1001 and t.st_dev==device and t.st_nlink==1 and t.st_size==p["size"]:cand.append((p,parts+[n],sig(t)))
                    else:print("CANDIDATE_NOT_EXACT_PRIVATE_SIZE",p["name"],t.st_size,rel,flush=True)
                except OSError:limits.append(("CANDIDATE_STAT",rel))
            if n in skip or n.startswith("."):continue
            if not (deep or any(n==x or n.startswith(x+"-") or n.startswith(x+"_") for x in prefix)):continue
            try:
                if e.is_symlink():limits.append(("SYMLINK_REFUSED",rel));continue
                if e.is_dir(follow_symlinks=False):
                    f=os.open(n,D,dir_fd=fd)
                    try:scan(f,parts+[n],device,True,depth+1)
                    finally:os.close(f)
            except (OSError,RuntimeError) as err:
                if str(err)=="BOUND":raise
                limits.append(("DIR_REFUSED",rel))
def open_path(parts):
    fd=os.open(base+"/"+parts[0],D)
    try:
        s=os.fstat(fd);need(s.st_uid==1001,"ROOT_OWNER")
        for p in parts[1:]:
            q=os.open(p,D,dir_fd=fd);os.close(fd);fd=q
            t=os.fstat(fd);need(t.st_dev==s.st_dev and t.st_uid==1001,"DIR_BOUNDARY")
        return fd
    except BaseException:os.close(fd);raise
try:
    for root in roots:
        path=base+"/"+root
        try:
            need(os.path.realpath(path)==path,"ROOT_SYMLINK")
            fd=os.open(path,D)
        except FileNotFoundError:print("HISTORICAL_ROOT_ABSENT",root,flush=True);continue
        except (OSError,RuntimeError):limits.append(("ROOT_REFUSED",root));continue
        try:
            prior=count
            scan(fd,[root],os.fstat(fd).st_dev)
            scanned.append(root)
            print("HISTORICAL_ROOT_SCANNED",root,"entries",count-prior,flush=True)
        finally:os.close(fd)
    order={p["name"]:i for i,p in enumerate(PINS)}
    for p,parts,old in sorted(cand,key=lambda x:(order[x[0]["name"]],x[1])):
        need(time.monotonic()<deadline and nbytes+p["size"]<=160*1024**2,"HASH_BOUND")
        fd=open_path(parts[:-1])
        try:
            f=os.open(parts[-1],F,dir_fd=fd)
            try:
                s=os.fstat(f);need(stat.S_ISREG(s.st_mode) and sig(s)==old,"CANDIDATE_CHANGED")
                with os.fdopen(f,"rb",closefd=False) as data:h=hashlib.file_digest(data,"sha256").hexdigest()
                need(sig(os.fstat(f))==old,"HASH_RACE")
                nbytes+=p["size"]
                if h==p["sha"]:
                    hits[p["name"]]=hits.get(p["name"],0)+1
                    print("HISTORICAL_PIN_MATCH",p["name"],p["size"],h,"/".join(parts),flush=True)
                else:print("HISTORICAL_HASH_MISMATCH",p["name"],h,"/".join(parts),flush=True)
            finally:os.close(f)
        except (OSError,RuntimeError):limits.append(("HASH_REFUSED_OR_CHANGED","/".join(parts)))
        finally:os.close(fd)
    print("HISTORICAL_PM_COUNTS",json.dumps({p["name"]:hits.get(p["name"],0) for p in PINS[:4]},sort_keys=True),flush=True)
    print("HISTORICAL_ALL_MATCHED",len(hits),"OF",77,flush=True)
    print("HISTORICAL_SCOPE",json.dumps({"roots_scanned":scanned,"entries":count,"candidate_count":len(cand),"hashed_bytes":nbytes,"limits":limits[:100],"limit_count":len(limits)},sort_keys=True),flush=True)
    print("END_M02_HISTORICAL_WHEEL_STOCK_READ_ONLY",flush=True)
except Exception as e:
    print("BLOCK_HISTORICAL_WHEEL_STOCK",type(e).__name__,str(e),flush=True);sys.exit(2)

JARVIS_HISTORICAL_WHEELS
```
