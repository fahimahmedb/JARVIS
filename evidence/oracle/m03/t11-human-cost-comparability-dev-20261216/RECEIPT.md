# M03 T11 — Comparabilité du coût humain (DEV seulement)

Date : 2026-12-16. Mandat M03 ; aucun accès runtime, Oracle, Quant, projet réel, activation, dépense ou effet incertain rejoué.

## Identités et réemploi
- Base main vérifiée : 750e573d2d42a0fa229253eb722f3e03333820ee.
- SFD M03 : blob 99a8fec59204f49cb4bcb69516afae1b39f4db23 ; stratégie : e03be74f55af497bd16dfaa9f65863d69dd3bea7.
- Astra source frontier : blob f7317e0d44448d75efd19e7cf4bfe7b6d6202592 ; extrait exact 836 octets, blob 41a1fb9d1ff1b0a319763213aed83fd7343ce853 (def require jusqu'avant def impact, puis def frontier jusqu'avant def alternatives). Empreinte vérifiée. Réemploi de la frontière de Pareto, sans pondération implicite ni nouveau solveur.
- Pas de rejeu des lots S10/T11 antérieurs. Recherche préalable de branche T11 sans résultat ; recherche PR : documentation prospective uniquement. Nouveau témoin isolé, non intégré.

## Exécution observée
CPython 3.13.5, scratch privé mode 700, unittest 7/7, exit 0. Archive exacte publiée au commit 2a7056bf9fdff89cceaa92fd982c7d1f81f9ff37 et relue :
- evidence.json.gz.b64 blob c7c90dc8dec4714935b9e89415fb5898eabd59eb ; gzip SHA256 674dbb53ae35704a6d7caab57e9795dbf89476035c26a9b4a84dd2f72361a462.
- JSON contenant witness.py (blob a24728c419e7070f6c0207279f939b0cf73715b6, SHA256 1aed9dcda9eab36ab764dfd40713b78e8fd15d5f4c2eb65da6f73fca20e082ce) et terminal.log (blob 150561e52c3d3ca0cae91956c580374896a94f30, SHA256 838b910bb4f306f170fb6d0f950075d67def2f6076801688b68b60304d1259d9).
- Reproduction hors production : décoder base64, décompresser gzip, extraire les deux membres UTF-8 du JSON dans un scratch isolé et exécuter python witness.py. Vérifier les empreintes avant exécution.

## Résultats synthétiques
Même valeur vérifiée 10, même enveloppe et politique, échéance déclarée satisfaite. D CPU 100 s / humain 360 s ; F 140 / 480 ; A 80 / 660 (240 + 420 de correction tardive). Frontière complète A,D. Si la correction tardive de A est faussement déclarée vide, A devient seul dominant : contre-exemple à une évaluation tronquée. Une observation tardive incomplète ou catégorie absente donne UNKNOWN. Une violation critique ou une escalade obligatoire manquée exclut A indépendamment du gain CPU. Union des intervalles par acteur : OWNER 0–60 et 30–90 = 90, REVIEWER 30–90 = 60 ; total 150 personnes-secondes, ni 180 ni 90. Périmètres/politiques incompatibles, horodatage invalide ou sécurité inconnue : pas de comparaison qualifiée. Pas de grant d'exécution.

## Limites / décision
PASS_DEV_FIXTURE_COMPARABILITY, pas PASS produit T11. Les secondes sont injectées, non mesurées sur le produit ou sur un OWNER réel. La complétude est déclarative ; un appelant qui ment sur celle-ci peut fausser le résultat. Le témoin suppose des données typées de confiance ; il ne valide pas un oracle réel. Une échéance déclarée non satisfaite serait exclue comme UNKNOWN/incomparable et non classifiée FAIL_DEADLINE ; aucun test de retard distinct, donc ce témoin n'est pas un comparateur général. Aucun résultat N4, aucun benchmark réel D/F/A, aucune promotion. PARK intégration et qualification jusqu'à preuve de provenance, horizon complet de correction, oracle et runtime admis. Reprendre par le harnais réel existant avec même enveloppe et mêmes critères, et tester explicitement l'échec d'échéance. Ne pas créer de second moteur de décision ni assouplir les protections.
