# M04 — challenge du garde LIVE du lecteur documentaire

**Verdict :** `FINDING_LIVE_FRESHNESS_GUARD_IS_NOT_TRANSPORT_PROVENANCE` / `PARK_OWNER_LIVE_BINDING_CANDIDATE_UNTIL_READER_OWNERSHIP_IS_ENFORCED` / `BLOCK_FULL_PACKAGE_TESTS`.

## Identités et sources

- Branche candidate visée : `m04/owner-document-live-mode-binding-20261216` @ `0c7d04340f4d7fab00f3270316c36449fec48432`.
- Source candidate `jarvis/owner_document.py` blob `10e6a0f0b7c88a60cfd190b66230a43121e104a7`; test candidat `tests/test_m04_owner_document.py` blob `45af0ac5915700a45b8aa2e80db405a901761386`.
- Sources main au relevé : `owner_document.py` blob `d799b845013d5b5e3c98d4a777f6da9523e5ee24` (sans le garde candidat) ; `github_document.py` blob `13b895e77c469aac565068a063cf4ee0d8c9cd27`. La classe `GitHubDocumentReader` n'a pas de `__slots__` ; ses méthodes d'instance peuvent être masquées.
- Branche evidence-only : `m04/owner-live-transport-provenance-challenge-20261216`, créée depuis main `e450ea4fa460cba3b3832d5e97e459f6f113ecf5`. Aucun code produit modifié.

## Finding

Le garde candidat LIVE vérifie uniquement `isinstance(reader, GitHubDocumentReader)` et `isinstance(reader._get, GhReadOnlyGet)`. Un objet exact `GitHubDocumentReader` portant un `GhReadOnlyGet` exact peut néanmoins avoir ses méthodes `head` et `read_document` masquées sur l'instance. Le garde accepte alors l'objet, les méthodes locales renvoient le commit épinglé et un document fixture, et le rapport conserve `PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY` alors que l'adaptateur GET n'a reçu aucun appel.

Le test candidat existant refuse un lecteur local ordinaire ; il ne couvre pas le masquage de méthodes sur un lecteur de type accepté. Ce finding est conditionnel à la frontière de confiance : si seul `inspect_live` construit le lecteur et qu'aucun autre code ne peut le muter, le scénario peut être hors périmètre ; cette propriété d'ownership n'est pas imposée par la fonction générique `inspect_documents`.

## Test exécuté

- CPython 3.13.5, Linux 6.18.64 x86_64.
- `python3 -I -S -B witness.py`, exit 0.
- Contrôle positif : lecteur normal → 3 appels à l'adaptateur, label LIVE.
- Contrôle négatif : lecteur local ordinaire → refus `OWNER_LIVE_TRANSPORT_REQUIRED`.
- Contre-exemple : types exacts acceptés, trois appels locaux, zéro appel GET, label LIVE conservé.
- Witness SHA-256 `0d65c127e13a7c6385f32722203673e37c626f93143b82ff6b2d328fb00c32ea`; terminal `0ec7d1b5419fd5be15cfb0f7c4a5803a13c5cde5ce6d399c2599f1d40de95319`.

Le witness est un fragment source-derived avec classes et helpers de test ; il n'importe pas le package complet et ne valide pas le chemin réel `GhReadOnlyGet`. Il falsifie la suffisance du garde de type seul, pas l'existence d'un accès réel ou d'une fuite de credential.

## Décision et prochaine action

Ne pas intégrer le candidat LIVE sur la seule base du garde `isinstance`. Préférer un chemin LIVE détenu par le contrôleur qui construit et conserve lui-même le lecteur, sans accepter un reader mutable du caller ; à défaut, sceller le lecteur et ses méthodes et ajouter ce contre-exemple à la suite maintenue. Rejouer uniquement sur checkout DEV exact et suite package après admission.

Aucun credential, réseau, projet réel, service, Oracle, Quant, permission, STOP, coût, runtime, installation, déploiement ou activation touché. T03, T04, C2, N4/N5 et les BLOCK existants restent inchangés. Aucun rebase, PR, merge ou promotion.
