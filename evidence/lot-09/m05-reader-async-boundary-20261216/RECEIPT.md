# M05 — lecture asynchrone, annulation et empreinte locale (16 décembre 2026)

Verdict : `PASS_SCOPE_M05_READER_ASYNC_BOUNDARY_7_7` / `NO_CHANGE_REQUIRED_TO_READER_CORE_FOR_THESE_CASES` / `PARK_NATIVE_M05`.

## Identités et reprise

- Main lu avant ce lot et revalidé avant la création de branche : `ac0f098d81e931ec647296857dd318aac7a87965`; ETAT blob `b90ba54543e43a473ffb9950f8fc3514ed8bbd03`.
- MANDAT `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`, AGENTS `cc8adf9ab5ba620f242f64898aee50464778d1fc`, roles `e52f1f183569cab448fa78afc4eb49ef93c5a4f9`, ROADMAP `5acf037462fd33c29af5c11c6bb14769a6a65a80` lus ; contrat M05 `b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d`, R03/R09.
- PR #94 OPEN/DRAFT, HEAD `5c10589d4ce4f1b090fd0d11d3ca7a5db040137c`, base `cd93b92726967176acaf8b21e164db1eb5bcfa2e`. Core `3199bb1029367c2a2d446aaf3c827e304f358c06` récupéré par blob, reconstruit dans scratch et recalculé par git hash-object : égalité exacte. SHA-256 `06fb7baa87227771ee1fe623be0ad68ec28d7956147ee6289a8bbc0d9c893f96`. Ne pas confondre avec jarvis/core.py.
- Dernier reçu M05 #7770583992 relu : consommation R07 sur deux documents, sans rejeu. Les 64 tests parser, le strict TS, les 9 tests R07/M05 des états de divulgation et les compositions M04 ne sont pas rejoués. Activité du fil remplacé UNKNOWN, aucune exclusivité d'écriture affirmée ; ce lot autonome de scratch est sans effet partagé. Aucun changement de PR94.

## Test exécuté

Node v22.16.0, PID 473, scratch Linux /tmp privé ; module TypeScript complet exact, sans renderer ni package natif. Aucun réseau : fetcher injecté, réponses/JSON différés et WebCrypto digest simulés ; horloge virtuelle Node MockTimers. La fixture est une enveloppe minimale pour le lecteur core, pas une projection M04 valide ni une preuve de droit. Les délais de 250 et 8000 ms sont les constantes DEV existantes, pas des seuils produit ou mesures Safari.

Commande : `node --experimental-strip-types --test reader-boundary.test.mjs`, exit 0 ; 7/7 PASS, aucun skip ni annulation. Test blob `2b8b94a455f59f23898846757b3eefbe049b5894`, SHA-256 `1d4f9d5b3b0e4980858cfae5200c36fec3fab32a834a6855a96579efb7541718`. Journal final blob `26d5a3776479fcde7f3e8f8110afb398500e99ae`, SHA-256 `733369369d8e83229634e119413666330f3adfee1c9493f928beb0bcf3c19453`. Les deux blobs distants relus concordent avec les fichiers exécutés.

1. Timeout pendant JSON : loading à 7999 ms virtuels ; unavailable et signal aborté à 8000 ; JSON tardif ne republie pas ; pas de retry.
2. Nouveau 401 pendant ancien JSON : ancien signal aborté, signed-out persiste malgré résolution ancienne, pas de retry.
3. Dispose pendant JSON : abort, aucun nouveau publish ni requête.
4. Suspend pendant empreinte : abort, digest tardif sans publish ni recheck.
5. Digest lent : loading à 249 ms virtuels, ready avec empreinte null à 250, digest tardif sans republication ; recheck autorisé après succès à 8000 ms virtuels, réponse 503 stoppe les rechecks.
6. Digest rejeté : ready avec empreinte null, suspension annule recheck.
7. Nouveau 401 pendant digest précédent : signed-out persiste après résolution ancienne.

Chaque appel est vérifié hors du fetcher (car le lecteur absorbe ses erreurs) : GET /api/status, same-origin, no-store, redirect:error. Première version du banc 7/7 non additionnée, puis assertions déplacées dans le hook de test pour empêcher un faux PASS dû à une exception interceptée. Aucun changement du core.

## Challenge du banc

Contrôle négatif séparé, uniquement dans copie scratch du test : substitution unique de l'attendu GET par INVALID_NEGATIVE_CONTROL via sed. `node --experimental-strip-types --test --test-name-pattern='timeout while JSON body pending' reader-oracle-negative.test.mjs` PID 519, exit 1 attendu, 0/1 PASS, ERR_ASSERTION hookFailed, GET != INVALID_NEGATIVE_CONTROL. Aucune modification du core, aucune requête réelle.
Copie négative locale blob `bdea18976148d19a327ce0b37cf541e61fe8e83b`, SHA-256 `6cf9469b98a16ff30b7b98ee748090508ffaf0119c170c966d395513d1fc11dd`. Journal local blob `a740e58e17c0aef4f54f90a3239a56179dbcda84`, SHA-256 `a250c8d2a97f019c3122e6f93961aa0bf5aa7efd17a29d4c19346bcd7b433651`. Journal distant relu `8dbabf4f9e0bb08a5a3cb862d36a04a1eca472c4` : même résultat textuel observé mais identité byte-exacte non démontrée ; ne pas lui attribuer le hash local. Le contrôle négatif ne compte pas comme un échec produit ni comme un huitième PASS.

## Frontières et prochaine action

NO_CHANGE_REQUIRED au core dans ce scope. Ni preuve réelle WebCrypto iOS, ni React/Vitest/DOM, renderer, WebKit/Safari, simulateur, iPhone, auth, révocation, transport, commande, runtime ou qualification produit. Aucune installation, accès au stock protégé, Oracle, Quant, projet réel, permission, dépense ou activation. Aucun STOP levé ; C2 NON_EXECUTED. Les quatre BLOCK M05 et PARK intégration PR94 demeurent. Prochain geste natif uniquement après handoff admis renderer/fixture et admission effective de l'environnement ; pas de rejeu des stages refusés. Reproduire ce banc uniquement avec le blob core exact dans scratch, sans renommer ni reconstruire de renderer. Reçu evidence-only sur branche distincte, pas de modification ETAT ni merge.
