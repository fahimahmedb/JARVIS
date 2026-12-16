# M02 — composition TI02 du préflight avec le contrôle intégral du ledger

Date : 16 décembre 2026  
Statut : `PASS_SCOPE_M02_TI02_FULL_SOURCE_PREFLIGHT_COMPOSITION_23_OF_23` / `PARK_PRODUCT_INTEGRATION_AND_ADOPTION` / `UNKNOWN_REAL_LEDGER_COST` / `PARK_DISTINCT_REVIEW`

## Sources et identités exactes réutilisées

- Source complète du ledger : branche `m02/ti02-full-cost-ledger-contract-20261216`, HEAD `e9fa950ed6deedc376162b08376468345c5f4ff1`, fichier `challenge.py` blob `5747a1a26a902e3fed55b94579002261f622943b`, SHA-256 `e09f14e01e63cd687562aa407d64761c75113bd07b79012e1d8cf080df4d29b1`.
- Candidat préflight réduit : branche `m02/ti02-composed-quality-cost-preflight-20261216`, HEAD `e7424cacd3715e98a570dcb8234a8b9e4aacae44`, script blob `2a46bc6b5e02643d4c547b8aef65751cb0abf2f4`, reçu blob `796b3dcd13845e21f719aadbb7250640ab483475`.
- Revue indépendante antérieure du candidat réduit : branche `m02/ti02-composed-preflight-independent-review-20261216`, HEAD `fd9354783956e9e46a79873338ec7098fbaf28d2`, reçu blob `7d0a1985097ded9a82642e712fd4cee46428fdd2`, journal blob `df8e414f4c8147edce2d21d434bf6ae9e50e810a`. Elle a exécuté 6/6 contrôles ciblés et confirmé que le fragment réduit ne porte pas la validation du total ; cette revue n'est pas revendiquée comme revue de la présente branche.

## Candidat evidence-only

Branche créée depuis le HEAD exact de la source complète : `m02/ti02-full-source-composed-preflight-20261216`.

- `integrated_candidate.py` : 2 444 octets ; Git blob `542f49afd14e51073aa1ef48cb93674d714ad855` ; SHA-256 `5098b214ec55cdb3c12911a3c5f649ac5cc73008112e3af9e74b2d92febd5ad9`.
- `test_integrated_candidate.py` : 6 062 octets ; Git blob `4a25cfa91a2f281e0f4456fa589d0e08c162c96f` ; SHA-256 `f4b5c8aa0889acde4758b9252da7b606f709008dbff8ef02b0d59ce8e4078546`.
- `compile.log` : 18 octets ; Git blob `474a04be55ac6c86643610025e7d35e7fbb7ddc3` ; SHA-256 `3fa1ae2611513af3cbf6b1b2d3be958233f60170e1734d3d66299fc9d5eb83da`.
- `run.log` : 3 257 octets ; Git blob `c1c78d391526bbdca1bb62762a4feb04bd518ae0` ; SHA-256 `3718b2a20b0049db756b6f7d52cf4b2ce87b2e6d576a6970da7db55720c07a67`.

Le wrapper charge le module source complet depuis le chemin du dépôt, puis délègue à son `source.check_pair(pair)` exact. Il n'appelle pas le fragment réduit `source_check_pair()` du candidat précédent. Le fichier source local utilisé pour l'exécution a été comparé au Git blob source exact : SHA blob identique `5747a1a26a902e3fed55b94579002261f622943b`.

## Test prévu et exécution réelle

Environnement : CPython 3.13.5 ; Linux 6.18.64 x86_64 ; glibc 2.41.

- `python3 -I -m py_compile integrated_candidate.py test_integrated_candidate.py` : exit 0 (`compile.log`).
- `python3 -I -S -B test_integrated_candidate.py` : exit 0 ; **23/23 tests PASS** (`run.log`).

Deux assertions supplémentaires vérifient que le module importé provient du chemin attendu et que son Git blob calculé correspond au pin source exact. C’est la différence matérielle avec la branche `m02/ti02-full-source-composition-20261216` (HEAD `6f4bfd97104a8651bddb095a6ff1dfdff5cddfc2`) : son reçu précise que les corps source sont copiés et que le module complet n’est pas importé byte-identiquement ; le présent candidat charge le fichier source exact et vérifie son blob avant d’appeler `source.check_pair()`.

Les contrôles couvrent la composition du préflight et la conservation des gardes du module complet :
- budget booléen et verdict/oracle non hashables arrêtés avant le prédicat source ; coût externe numérique non nul bloqué ;
- dictionnaire total absent/malformé, coût total booléen ou non fini, composant absent ou provenance invalide ;
- arithmétique du ledger, plafonds, hash de reçu qualité et contrôles sur baseline comme candidate ;
- forme de paire, coût non fini, coût négatif et incohérence entre coût total et postes.

La suite originale du ledger complet (20/20) et la suite du candidat réduit (20/20) sont réutilisées depuis leurs reçus ; elles ne sont pas rejouées. Les 6 contrôles de la revue indépendante antérieure sont également réutilisés, pas recomptés. Les 23 tests ci-dessus exécutent le contrôle `check_pair()` du module complet épinglé.

## Challenge et limites

La contre-épreuve principale est un total dont `external_cost_eur` vaut le booléen `False` : le préflight ne le masque pas ; le contrôle complet retourne `UNKNOWN_TOTAL_MEASURE`. Un total absent retourne `UNKNOWN_TOTAL_OR_BUDGET`, une composante incomplète `UNKNOWN_COST_COMPONENTS_INCOMPLETE`, une somme incohérente `BLOCK_LEDGER_ARITHMETIC_MISMATCH`, et un reçu qualité invalide `UNKNOWN_INDEPENDENT_QUALITY_ORACLE`. Cela démontre que la composition du préflight ne supprime pas les contrôles du ledger complet dans cette fixture.

Limite : la source complète est un contrat synthétique evidence-only, pas le moteur de production. Aucun ledger réel, coût réel, trace backend ou valeur économique n'est qualifié. Aucun modèle, Hermes, Qwen ou runtime n'est exercé. La suite 20/20 antérieure n'est pas recomptée. Le candidat ne modifie pas le module source ; il le charge et délègue à son prédicat complet.

## Décision et non-actions

`PASS` limité à la composition du préflight avec le contrôle intégral du ledger synthétique. `UNKNOWN_REAL_LEDGER_COST` et `UNKNOWN_REAL_METHOD_VALUE` restent inchangés. `PARK_PRODUCT_INTEGRATION_AND_ADOPTION` : aucune modification produit, aucune intégration runtime, aucune promotion. La revue antérieure portait sur le candidat réduit, pas sur cette branche ; une revue distincte de ce nouveau candidat reste requise avant toute adoption.

Aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, Oracle, Quant, projet réel, permission, service, seuil, coût réel, activation, merge, PR ou lot masqué/refusé n'a été utilisé ou modifié. C2 demeure `STOP / NON_EXECUTED`.
