# M05 — lecteur complet, WebCrypto réel et limites UTF-8 (16 décembre 2026)

Verdict : PASS_SCOPE_M05_READER_REAL_WEBCRYPTO_6_6 / NO_CHANGE_REQUIRED_TO_READER_FOR_TESTED_CASES / PARK_NATIVE_M05.

## Reprise et identité

- Main lu avant le lot puis revérifié avant publication : ac0f098d81e931ec647296857dd318aac7a87965, ETAT blob b90ba54543e43a473ffb9950f8fc3514ed8bbd03. MANDAT 7e70cc8ad2c11bf31135ba49f27c8f24862b2224, AGENTS cc8adf9ab5ba620f242f64898aee50464778d1fc, rôles e52f1f183569cab448fa78afc4eb49ef93c5a4f9, ROADMAP 5acf037462fd33c29af5c11c6bb14769a6a65a80. Contrat M05 b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d, R04/R09.
- PR94 OPEN/DRAFT, non fusionnée, HEAD 5c10589d4ce4f1b090fd0d11d3ca7a5db040137c, base cd93b92726967176acaf8b21e164db1eb5bcfa2e. Sujet exact : evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/m05-consultation-core.ts, blob 3199bb1029367c2a2d446aaf3c827e304f358c06, SHA-256 06fb7baa87227771ee1fe623be0ad68ec28d7956147ee6289a8bbc0d9c893f96. Source relue via GitHub, reconstruite en scratch, git hash-object concordant avant exécution.
- Précédent M05 reader-async-boundary HEAD 4f1ce3488565c6364e840c5b1685f5474e48bdc6 : 7/7 avec digest et horloge simulés. R09 fingerprint-cap HEAD 8acc771f36e11483861ff2ba72acb790cee81896 : benchmark d'un fragment du blob historique, variantes PARK. Le présent lot cible le lecteur entier au blob courant, sans reprendre les tests d'annulation, les benchmarks, les tests parseur 64/64 ou les compositions R07. Activité de l'ancien chat UNKNOWN ; aucune cessation ni quiescence revendiquée.

## Exécution

Node v22.16.0, PID 412, scratch privé Linux local, sans installation. Commande réellement exécutée : node --experimental-strip-types --test reader-real-crypto.test.mjs, exit 0, 6/6 PASS, 0 échec/skip/annulation. Durée totale du harnais 340.965624 ms, non assimilable à une mesure iOS.

Le harnais utilise Response JSON local et fetcher injecté (aucun HTTP réel), WebCrypto natif Node, comparé à node:crypto createHash. Les assertions portent sur les publications et options de lecture après appel, hors du fetcher dont les erreurs peuvent être absorbées par le lecteur. Les fixtures d'enveloppe sont synthétiques, avec un champ padding volontaire ; ce ne sont pas des projections M04 qualifiées.

1. Unicode, sauts de ligne et échappements : le digest du JSON décodé concorde avec le calcul de référence et diffère de l'empreinte annoncée.
2. JSON document ASCII exactement 1 048 576 octets : ready et digest conforme.
3. ASCII 1 048 577 octets : ready, fingerprint null.
4. JSON document UTF-8 exactement 1 048 576 octets, longueur JS inférieure : ready et digest conforme.
5. UTF-8 1 048 577 octets, longueur JS inférieure au plafond : ready, fingerprint null. Contre-épreuve du garde en octets, non seulement en unités UTF-16.
6. Même digest de source annoncé, contenu décodé différent : empreinte locale différente.

Chaque lecture conserve la donnée annoncée et verified_completion UNKNOWN ; une seule requête injectée GET /api/status, same-origin, no-store, redirect:error. Dispose en finally. Le résultat ne signifie pas que la taille totale de réponse HTTP est plafonnée, que le document est autorisé ou que l'empreinte source est vérifiée. Le plafond de 1 Mio ne s'applique ici qu'au calcul d'empreinte de présentation.

## Artefacts

- reader-real-crypto.test.mjs : blob d12075493a3d29fe69ee56aaf0d4e9166ccbb558, SHA-256 21c0997b682cdb9db41bd25020d125d64b38ae808b86f10df90aaaa748180436.
- terminal.log : blob 07f28ef3c7f3c2db5d18a53cf7c336d8c16de50a, SHA-256 f32c1d72b3ecbc44da8a43846158325d801bffd594e0c805d4569f1361d80980.
- Pour reproduire seulement en scratch admis, récupérer le core exact indiqué ci-dessus dans le même répertoire que le test ; contrôler git hash-object avant l'exécution. Aucun nouveau code produit. Les deux blobs du test et du journal créés sur GitHub concordent avec les identités locales avant création du commit.

## Décision et limites

NO_CHANGE_REQUIRED dans ce scope. Ni preuve de réouverture DOM, ni d'authentification, de contrôle de droit, de provenance du contenu, de performance Safari, de renderer, de navigateur, d'iPhone, de runtime ou d'effet réel. Les quatre BLOCK M05 (BUILD_AUTHORIZED_PATH, LOCAL_BROWSER_POLICY, APPROVED_RENDERER_FIXTURE_HANDOFF, MOBILE_ENVIRONMENT_ADMISSION) restent inchangés ; PR94 intégration PARK, C2 STOP / NON_EXECUTED. Aucune permission, service, modèle, coût, installation, déploiement, Oracle, Quant ou projet réel touché. Aucun STOP levé. Reçu sur branche evidence-only distincte, pas de modification ETAT ni merge.

Prochain geste natif : uniquement après disponibilité du chemin M05 autorisé vers le stock Hermes déjà épinglé, handoff renderer/fixture admis et environnement de test admis. Ne pas rejouer le bootstrap ou les tests source acquis pour obtenir un nouveau PASS.
