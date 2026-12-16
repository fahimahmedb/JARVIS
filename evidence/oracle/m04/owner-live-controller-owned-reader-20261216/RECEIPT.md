# M04 — LIVE inspection derrière un lecteur possédé par le contrôleur

Date : 16 décembre 2026.

**Verdict :** `PASS_SCOPE_GENERIC_LIVE_CALLER_REJECTED` / `PARK_FULL_PACKAGE_AND_LIVE_TRANSPORT` / `BLOCK_LOCAL_CHECKOUT_ABSENT`.

## Identités exactes

- Base `main` : `e19111e5f3bd258a8cf0d0000b50e94711a7d01f`.
- Branche candidate isolée : `m04/owner-live-controller-owned-reader-20261216`.
- Source candidate : commit `d6f8da4de7fc5c3c3462b0252b4dc41acc8ab56c`, `jarvis/owner_document.py`, blob `3095efa5ef5fa121057dfbabe309d3132fda527e`.
- Test maintenu ajouté : commit `1db9c510c9bb719a610ca14e2fcac2405d94bc64`, `tests/test_m04_owner_document.py`, blob `f0da4a00dc0d6b0f33fad823c1f09ed6fa07e55d`.
- Finding source : `m04/owner-live-transport-provenance-challenge-20261216` @ `6b5ed774f20930a714870204ae6cfdc3f83f8831`, reçu blob `60260381220255c4fcb00700cda471e3c0336487`.
- Main source de départ : `jarvis/owner_document.py` blob `d799b845013d5b5e3c98d4a777f6da9523e5ee24`; test maintenu blob `af06d721bf04eec34b2c72b150189f68d5e92118`.

## Correction candidate

- Le worker de lecture devient privé : `_inspect_documents`.
- L'API générique `inspect_documents` refuse `LIVE_GITHUB_GET_ONLY` avant tout appel à un reader fourni par le caller.
- Le chemin `inspect_live` construit lui-même son `GitHubDocumentReader` et appelle le worker interne ; il n'accepte aucun reader en argument.
- Les modes local et capture historique continuent d'utiliser l'API générique.
- Une régression maintenue vérifie qu'un reader piégé n'est jamais consulté pour une demande LIVE générique.

Cette séparation protège l'API prise en charge contre un reader caller-owned. Elle ne constitue pas une sandbox contre du code Python arbitraire déjà exécuté dans le même processus ; le worker privé reste un détail interne, pas une frontière d'autorisation.

## Test réellement exécuté

- Runtime : CPython 3.13.5, Linux 6.18.64 x86_64.
- Commande : `python3 -I -S -B /tmp/jarvis-m04-live-ownership-witness.py`, exit 0.
- Résultat : 3 assertions PASS — refus LIVE avant toute consultation du reader ; délégation local et capture historique préservée.
- Witness SHA-256 : `f0df2fcc132fced61dd611a9697b97fd68276a42fbd57c1f672aec3c780541be`.
- Terminal SHA-256 : `4725d98dc52f2949aea454d391d5dd1f43e65eff03a845d09e44d1d4b005b5d4`.
- Le witness est un fragment source-derived ; il ne charge pas le package complet et ne teste pas le transport GET réel.

## Limites conservées

- Le test maintenu ajouté n'a pas été exécuté dans un checkout complet ; aucun `py_compile` complet ni suite M04 exécutée.
- Aucun vrai `GhReadOnlyGet`, token, réseau, projet réel, service, runtime, Oracle ou Quant utilisé.
- La preuve ne qualifie ni l'admission DEV, ni T03/T04, ni l'activation LIVE.
- Aucun changement sur `main`, aucun rebase, PR, merge ou promotion ; aucun STOP, permission, grant, coût ou service modifié.
- C2 reste `STOP/NON_EXECUTED`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, N4/N5 `BLOCK`.

## Prochaine action

Sur checkout DEV exact, exécuter `tests/test_m04_owner_document.py` et `tests/test_m04_live_owner.py`, challenger l'usage du worker privé et obtenir une revue distincte avant toute intégration. Conserver le chemin LIVE et tout accès réel PARK jusqu'aux admissions applicables.
