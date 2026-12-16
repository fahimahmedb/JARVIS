# M06 — T11 challenge consommateur : identité des acteurs du temps humain

Date : 2026-12-16  
Disposition : `PASS_SCOPE_M06_T11_HUMAN_TIME_ACTOR_ALIAS_COUNTEREXAMPLE` / `FINDING_T11_ACTOR_LABELS_ARE_NOT_CANONICAL_IDENTITY` / `UNKNOWN_TRUSTED_ACTOR_IDENTITY_AND_HUMAN_TIME_PROVENANCE` / `PARK_T11_PRODUCT_METRICS_AND_N4_QUALIFICATION` / `NO_PROMOTION`.

## Sujet et périmètre

Consommation du lot M03 T11 « metric-domain challenge », limitée à la fonction `person_seconds()` et à la primitive `frontier()`. Question M06/I7.h : l'identité des acteurs est-elle garantie avant de fusionner les intervalles et de comparer le coût humain ?

Lot indépendant des revues R08 consolidées dans le main courant. Aucun test M03 T11 existant n'a été rejoué. Aucun code M03, M02, modèle, runtime, service ou projet réel n'a été modifié.

## Sources et pins exacts

- Base de publication : JARVIS `main@3a151ae8f0a443856cd196977e95da43531126d8`, `ETAT.md` blob `d1dfec85abfdfdbcb85b4b66a3a20f21042f78f0` ; `MANDAT.md` blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224` ; `AGENTS.md` blob `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- M03 T11 challenge : branche `m03/t11-metric-domain-challenge-20261216` @ `a6512db559870642495cbd7612d6aef097844b55` ; reçu blob `6b24e335736e1d9d1435b83e36383578442458cb` ; witness challenge blob `b3a3be4091e2ce26996c38e117076acaf606ab1d` ; terminal producteur blob `1a8372d315c7bb2022dc6e7ce085e35d4c715822`.
- Archive de la fixture T11 d'origine : branche `m03/t11-human-cost-comparability-dev-20261216` @ `461557c6e609a067480b01bae1720b6128f53a4b` ; `evidence.json.gz.b64` blob `c7c90dc8dec4714935b9e89415fb5898eabd59eb` ; witness archivé blob `a24728c419e7070f6c0207279f939b0cf73715b6` ; extrait exact `SOURCE` / `frontier` blob `41a1fb9d1ff1b0a319763213aed83fd7343ce853`.
- Consommation M02 T11 : commit `54b2af3e26177f92596254eaf8e2c307b68b2f7f`, reçu blob `8bd368cffafbda6688eb36ef3384caa9d5dbd08f`. M02 indique que l'union par acteur est cohérente lorsque « l'identité des acteurs et leur complétude sont fiables » ; cette condition n'est pas une preuve d'identité canonique.
- Référentiel M06 I7.h : `docs/oracle/m06/BA_L10_EXPERTISE.md` blob `1813c4fd3fd009ad108883f30754d21f74f4b8b8`. Stratégie M02 blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`. SFD/stratégie M03 blobs `99a8fec59204f49cb4bcb69516afae1b39f4db23` / `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.

## Test réellement exécuté

Commande : `python3 -I -S -B witness.py`  
Runtime : CPython 3.13.5  
Résultat : exit 0.

Le témoin M06 vérifie les SHA-256 du texte d'archive (`546fe7ceee83f6e07e8ca1fee87ad7921391e6f2f6e3492ed7934777776ea281`) et du gzip (`674dbb53ae35704a6d7caab57e9795dbf89476035c26a9b4a84dd2f72361a462`), puis le Git blob du witness original (`a24728c419e7070f6c0207279f939b0cf73715b6`) et celui de l'extrait `frontier` (`41a1fb9d1ff1b0a319763213aed83fd7343ce853`). Il extrait et exécute uniquement les fonctions exactes `person_seconds`, `label`, `require` et `frontier` ; il ne lance ni le témoin M03 complet ni sa suite de tests.

Fixture : la même personne est active sur deux catégories pendant les mêmes intervalles `[0,120]`.

- Identifiant constant `OWNER` dans les deux catégories : union = **120 s**.
- Libellés `OWNER` et `owner` pour cette même personne : le code crée deux clés d'acteur et additionne **240 s**.
- À qualité, CPU et interventions égaux, les vecteurs à coût humain réel égal donnent la frontière `['A', 'D']`. Le coût aliasé appliqué à A donne `['D']` : A est éliminé artificiellement.

Le challenge M03 T11 appelle `person_seconds()` puis place `-human` dans le vecteur passé à `frontier()` ; l'alias affecte donc matériellement la dimension coût si les libellés ne sont pas canoniques. Le témoin M06 exécute les deux primitives exactes séparément, pas le comparateur `guarded_compare` complet.

## Finding et contre-exemple

`person_seconds()` valide la forme des libellés (`str` non vide) et fusionne les intervalles par égalité exacte de chaîne. Il ne dispose ni d'un identifiant d'acteur stable, ni d'une table de correspondance de confiance, ni d'une garde qui prouve que deux libellés distincts désignent deux personnes distinctes.

Le contre-exemple est conditionnel : si `OWNER` et `owner` sont deux identifiants canoniques de personnes distinctes, 240 s est correct. Si ce sont deux alias de la même personne, 240 s est un double comptage. Le code seul ne peut pas distinguer ces sémantiques. Aucun journal réel n'a été consulté ; aucune présence d'alias dans les données de production n'est alléguée.

## Décision et correction minimale attendue

- `FINDING_T11_ACTOR_LABELS_ARE_NOT_CANONICAL_IDENTITY` : l'identité acteur est un prérequis matériel de l'union, pas une simple propriété de présentation.
- `UNKNOWN_TRUSTED_ACTOR_IDENTITY_AND_HUMAN_TIME_PROVENANCE` : M02/M03 n'établissent pas dans les sources examinées une identité d'acteur canonique ou une provenance qui la garantit.
- Correction minimale à la charge de M03/BA-QA : fournir un identifiant d'acteur stable issu d'une source de confiance, ou retourner `UNKNOWN_HUMAN_IDENTITY` lorsque la correspondance est incertaine ; conserver les intervalles par acteur et l'union temporelle existante. Ajouter un contrôle positif avec deux acteurs réellement distincts et un contrôle négatif où deux alias attestés du même acteur ne doivent compter qu'une fois. Ne pas appliquer un simple `lower()` : cela pourrait fusionner deux acteurs distincts.
- M06 ne modifie ni le producteur M03, ni le contrat M02, ni les seuils. I7.h ne peut pas consommer une mesure de temps humain comme fiable avant que l'identité, la complétude et la provenance des intervalles soient établies.

## Limites et non-actions

Source-slice et données synthétiques uniquement. Pas de temps humain réel, oracle authentifié, campagne D/F/A, package complet, runtime natif, modèle, Hermes/Qwen, Oracle, Quant, projet réel, secret, credential, service, permission, coût, installation, déploiement, activation, merge ou modification de STOP. C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`. Aucun test M03 T11 historique rejoué. Aucune revue humaine indépendante formelle revendiquée.

Prochaine action : M03/BA-QA fixe l'identité acteur de confiance et sa provenance dans le contrat de mesure ; M06 consommera les nouveaux blobs sans rejouer les témoins T11 déjà exécutés.
