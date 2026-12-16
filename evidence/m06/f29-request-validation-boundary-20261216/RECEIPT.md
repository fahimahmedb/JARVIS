# M06 — F29 request-validation boundary source-slice challenge

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_M06_F29_REQUEST_VALIDATION_BOUNDARY` / `FINDING_HERMES_REGISTRY_VALIDATES_NAMES_NOT_NESTED_SCHEMA_CONSTRAINTS` / `KEEP_UNKNOWN_NATIVE_REGISTRY_SCOPE_EXCLUSIVITY` / `PARK_F29_FULL_PACKAGE_AND_RUNTIME` / `NO_PROMOTION`.

## Objectif et anti-doublon

Reprendre le point ouvert par la revue M06 du schéma fournisseur et le résultat R07 de composition Hermes/M06. Le sujet est limité à la validation de la requête documentaire F29, avant tout appel au lecteur/transport. Ce lot n'est ni une nouvelle expérience R08, ni une revue de compétence N4/N5, ni une intégration F29.

Il complète sans rejouer :
- la revue M06 R07 FIND_MANY antérieure, qui ne couvrait pas encore `bind_document_tool` et le registre Hermes natif ;
- le témoin R07 plus récent, qui exerce le binder M06 candidat et le registre Hermes épinglé, mais ne couvre que l'argument inconnu et la liste `find_many` dupliquée pour les refus d'arguments ;
- le contrôle M06 du CAS de nettoyage, qui conserve un résidu conditionnel de remplacement avant la première capture de l'entrée.

## Sources primaires et identités

Base de branche : JARVIS `main@e4dda32fc9d2bedbcde99f43990dbcecc2aca6ec`, ETAT blob `64f11dea8bfa3f154dd6bccd6d67fc31a3b00cb0`, MANDAT `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`, AGENTS `cc8adf9ab5ba620f242f64898aee50464778d1fc`, rôles `e52f1f183569cab448fa78afc4eb49ef93c5a4f9`.

Sources JARVIS au HEAD courant :
- `jarvis/hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b`, `_request` lignes 26–44 et handler lignes 317–322.
- `jarvis/memory.py` blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`, `_document_path` / `DocumentGrant` lignes 18–42, `valid_document_query` lignes 156–159.
- `jarvis/core.py` blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`, constantes `SAFE_NAME`, `MAX_BYTES` et exception `Refusal`.

La fonction `_request` de la branche candidate M06 `m06/f29-owned-entry-cas-fix-20261216` @ `2101663bb80de57fbfdabaffd86a992ddd7ced3f`, blob `c23e7d688a330862a7617a2e52765e6b1a83c19a`, lignes 26–44, a été récupérée séparément et comparée au fragment de main : les deux textes sont identiques octet pour octet. Le test du présent reçu est donc applicable au garde de requête du binder candidat R07 sur ce fragment, sans prétendre tester son nettoyage CAS.

Hermes amont épinglé à `NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64` :
- `tools/arg_validation.py` blob `d1084f91c1c7c5f24e129d0b8a407d164aa27288`, lignes 70–128.
- `tools/registry.py` blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`, lignes 1014–1043.

Composition R07 consommée, sans rejeu : branche `support/r07-supervisor-live-gh-cas-composition-20261216` @ `624f5766637fd3d3934b7abb3ecb116d0bc46628`, reçu blob `74e8ccce3bb9df9a724a626c64925eddb84c1f21`, witness `884839ea5f2fc3e52c7f67c45e01e1fb4cac3876`, terminal `aad9351839a42eaa7ef887d1f450714d594e4ca9`, pins `6ad793f4d085805f6443f90607d5ae03aa45fd30`. Le terminal producteur rapporte le registre et le binder chargés depuis les sources épinglées ; M06 n'a pas rejoué ce test.

## Faits établis sur les barrières

1. Le fournisseur de modèle n'est pas une garantie de validation JSON Schema des arguments générés.
2. Le registre Hermes épinglé appelle `check_tool_args` avant le handler. Pour un schéma tiers fermé par `additionalProperties: false`, `_closed_schema_refusal` refuse les noms non déclarés. Le code de ce chemin ne valide pas les contraintes imbriquées `type`, `minItems`, `maxItems`, `uniqueItems`, `minLength` ou `maxLength`.
3. Le binder M06 appelle `_request(grant,args)` avant `result_reader` / `document_result`. Ce garde local vérifie le dictionnaire exact, les trois formes de requête admises, le chemin du grant, le commit, le type et la plage de l'index, la longueur/caractères de recherche et les cardinalités / unicité de `find_many`.
4. Dans le témoin R07, l'argument supplémentaire est refusé avant le faux `gh`/Popen par le contrôle du registre ; `find_many` dupliqué est refusé avant Popen par le chemin binder. Ce sont deux barrières différentes. Le résultat R07 est une composition DEV synthétique, pas une preuve d'exécution package complet.

## Test M06 réellement exécuté

Commande : `python3 -I -S -B witness.py`  
Environnement : CPython 3.13.5, Linux x86_64.  
Résultat : exit 0 ; **7/7 formes acceptées** et **25/25 entrées refusées**.

Le témoin épingle par SHA-256 les fragments exacts `_request`, `valid_document_query`, `_document_path` et `DocumentGrant` avant de les exécuter. Les empreintes sont :
- `_request` : `bd804aadb908c667e30101c451e49111d366baba33f5b7a1b7287279a0307100`
- `valid_document_query` : `bcb20d6ef1a8839731f623dc57ebd4ace65913923fef22ee240e202bec2fa4a7`
- `_document_path` : `d52c6e76158ff93fb5ff29b8aa2be58473f7c0c289b86ccb92a747aa6260b1f9`
- `DocumentGrant` : `96ac59943dab9ac1d7c0a8e8cb68dc170f39e1b4efc39d4a44e57e78cb93e51c`

Les cas positifs couvrent index minimal/maximal, recherche de 1 et 128 caractères, liste de 1 et 4 requêtes, et deux littéraux distincts par casse. Les refus couvrent arguments supplémentaires/manquants/multiples, chemin et commit hors grant ou mal typés, index booléen/négatif/flottant/chaîne/hors borne, requête vide/trop longue/contrôle/surrogate, `find_many` non-list/vide/5 éléments/duplication/non-chaîne/objet non hashable/requête vide/trop longue, et arguments non-dictionnaire. Le plafond calculé est 65 segments ; l'index valide maximal est 64.

## Challenge et limites

- Le témoin exécute uniquement les fragments source de `_request` et `valid_document_query` avec un `DocumentGrant` synthétique. Il n'exécute ni `bind_document_tool`, ni `registry.dispatch`, ni Hermes complet, ni le modèle, ni le transport/Popen.
- Le test R07 fournit séparément le passage réel source-pinné par le registre et le binder candidat, mais son terminal producteur n'a pas été rejoué par M06 ; il ne teste que les refus d'argument inconnu et de `find_many` dupliqué.
- Les contraintes JSON Schema imbriquées ne doivent pas être considérées comme appliquées par le fournisseur ou le validateur générique Hermes. Pour cette route, la protection démontrée est le garde propre au binder ; tout autre chemin qui contournerait le handler resterait hors preuve.
- Le contrôle M06 antérieur du CAS conserve le résidu où un même handler/toolset/schema peut être réinscrit dans le même scope avant la première capture d'entrée. Le contrôleur M04 candidat crée un répertoire temporaire privé et unique, mais l'exclusivité de scope pour toute la durée et l'identité du module natif fourni ne sont pas garanties sur main. `UNKNOWN_NATIVE_REGISTRY_SCOPE_EXCLUSIVITY` reste.
- L'origine de requête et `objective_version` du DocumentGrant, `Supervisor.cycle()`, le runtime, l'import complet, les credentials, le réseau GitHub, le projet réel, Oracle et Quant restent hors périmètre.

## Décision

Le garde local `_request` satisfait les cas synthétiques exécutés ; **aucun défaut de validation de requête n'est reproduit dans ce fragment**. La validation de fournisseur / JSON Schema seule ne suffit pas : la route doit continuer à passer par le handler M06. Conserver le résultat R07 comme preuve de composition DEV uniquement.

`PASS_SCOPE_M06_F29_REQUEST_VALIDATION_BOUNDARY` n'autorise ni intégration, ni activation, ni gain F29, ni promotion N4/N5. Garder `UNKNOWN_NATIVE_REGISTRY_SCOPE_EXCLUSIVITY`, `UNKNOWN_DOCUMENT_GRANT_ORIGIN_AND_OBJECTIVE_VERSION` et `PARK_F29_FULL_PACKAGE_AND_RUNTIME`. Aucun changement produit, skill actif, main, ETAT, PR, permission, STOP/C2, coût, service, modèle, runtime, Oracle, Quant ou projet réel.

Aucun rejeu des tests R07, du CAS ou des témoins précédents. Aucun ETAT modifié dans ce lot M06 ; la consolidation partagée reste au titulaire désigné pour cette surface.


## Réconciliation après publication

À la vérification finale, main est à `e3162c785201a4610c94cd68aeb75e242cd52942` (commit M01 distinct) et ETAT blob `e0d30d6f0aeb8d8aa098908c1fc93306a6313f9b`. La branche de preuve est à `69d43a17d123941d2585226fb22345820a72221f`, divergente de main (`ahead_by=5`, `behind_by=1`, merge-base `e4dda32fc9d2bedbcde99f43990dbcecc2aca6ec`). Les blobs JARVIS de `hermes_document.py`, `memory.py` et `core.py` épinglés pour le test n'ont pas changé dans cette avancée main. Aucun rebase, merge ou mise à jour ETAT n'a été tenté.
