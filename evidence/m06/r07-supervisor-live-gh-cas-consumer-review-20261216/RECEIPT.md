# M06 — revue consommatrice R07 Supervisor → M04 GhReadOnlyGet → Hermes → M06

Date : 2026-12-16

**Disposition :** `PASS_SCOPE_R07_SAME_GRANT_SYNTHETIC_CALLBACK_COMPOSITION` / `FINDING_R07_DID_NOT_EXERCISE_STRICT_M04_CLAIM_ADAPTER` / `FINDING_BOOLEAN_CALLBACK_DOES_NOT_BIND_PROJECT` / `BLOCK_SUPERVISOR_CYCLE_AND_TRUSTED_ORIGIN_VERSION` / `PARK_NATIVE_RUNTIME_AND_PROMOTION` / `NO_REPLAY`.

## Canon et périmètre

- Base exacte : main `23c222c0f35469c5dc1853d95865d6403aeaaad7`; ETAT blob `2afbb5b463d91fa7fdb0546790891c7b36bc1294`; MANDAT blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`; AGENTS blob `cc8adf9ab5ba620f242f64898aee50464778d1fc`; roles/README blob `e52f1f183569cab448fa78afc4eb49ef93c5a4f9`.
- Lot consommé : `support/r07-supervisor-live-gh-cas-composition-20261216` @ `624f5766637fd3d3934b7abb3ecb116d0bc46628`.
- Reçu R07 : `evidence/r07/supervisor-live-gh-cas-composition-20261216/RECEIPT.md`, blob `74e8ccce3bb9df9a724a626c64925eddb84c1f21`.
- Witness blob `884839ea5f2fc3e52c7f67c45e01e1fb4cac3876`; run.json blob `3c7fffd8d6dcf95cc4e9017488e88695d449dd17`; source-pins blob `6ad793f4d085805f6443f90607d5ae03aa45fd30`; terminal blob `aad9351839a42eaa7ef887d1f450714d594e4ca9`.
- Cette revue M06 est evidence-only et distincte de la production R07. Aucun test R07 n'a été rejoué ; aucun code produit, main, ETAT, PR, rebase, merge, droit, STOP, service, coût, Oracle, Quant ou activation modifié.

## Intégrité et sources exactes

- Les 15 fichiers du manifeste `source-pins.json` ont été re-fetchés sur leurs refs exactes ; les 15 Git blob SHA-1 correspondent au manifeste (15/15).
- Les six sources référencées depuis le main historique `e747b168e375970b2ff10c4e395107b1122ea8f5` ont été comparées au main courant `23c222c0f35469c5dc1853d95865d6403aeaaad7` ; les six blobs sont inchangés (6/6). Les SHA-256 et tailles du manifeste producteur sont réutilisés, non recalculés indépendamment dans cette revue.
- Pins déterminants :
  - M03 `core.py` `8d94f837c7c40f39e9478fda6715012883c5c6fe`, `supervisor.py` `1abc6f00e0433c47b7ce999c20a2a374989b14cb`.
  - M04 lecteur/guard `github_document.py` `b0af82fd88e9c737f3ecbb53300bdbfd6a35e1be`, contrôleur utilisé par R07 `m04_controller.py` `be9c32b853a01f267f4903a2d2ca3217d53083fa`.
  - M06 binder `hermes_document.py` `c23e7d688a330862a7617a2e52765e6b1a83c19a`, vérificateur `m06_l10_native_find_dev.py` `b378c99e4814f1982f9f681756fd27730f98653a`.
  - Hermes `tools/registry.py` `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f` et `tools/arg_validation.py` `d1084f91c1c7c5f24e129d0b8a407d164aa27288`, au commit upstream `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.

## Portée réellement démontrée par R07

- Le témoin appelle le candidat M03 `Supervisor.claim_document_scope(grant)`, obtient la lease et son callback `scope.is_running`, puis transmet ce callback avec le même grant au contrôleur M04.
- Le contrôleur utilise le candidat `GhReadOnlyGet` et `GitHubDocumentReader`, le binder M06 et le vérificateur M06. Le module Hermes `tools.registry` est chargé depuis son blob épinglé ; ce n'est pas un import complet de l'application Hermes/JARVIS.
- Le témoin crée un Store SQLite scratch et deux GitMemory synthétiques. Le binaire `gh` est un script local qui sert des JSON synthétiques. Le terminal rapporte CPython 3.13.7 / Darwin, PID 96884, exit 0, cinq invocations Popen et aucun réseau/credential réel.
- Le run.json rapporte les refus avant Popen, le refus après STOP, l'absence de réactivation de l'ancienne lease et le refus du handler échappé. `controller_coverage=COMPLETE_VERIFIED`, `model_coverage=EXCERPTS_ONLY`, `claim_status=UNKNOWN`, `authority_granted=false`.
- Verdict limité : PASS pour le chemin synthétique nominal où le même grant est transmis à M03 et M04. Ce résultat n'accorde aucune autorité et ne qualifie ni le modèle ni le cycle complet.

## Challenge matériel : le contrôleur épinglé par R07 n'est pas l'adaptateur strict

- Le fichier M04 effectivement épinglé par R07 (`be9c32b853a01f267f4903a2d2ca3217d53083fa`) contient `guarded_native_document_controller`, qui vérifie que le grant est un `DocumentGrant` exact et que `is_running` est callable. Le témoin appelle directement cette fonction et lui transmet le callback.
- Ce fichier ne contient pas `guarded_native_document_controller_from_claim`. Le helper strict existe sur une autre branche M04, `m04/controller-owned-registry-cas-composition-20261216`, contrôleur blob `066ddd668232ce908fad63fd4a716c544bed9034`. Il vérifie le type `LeaseScope`, l'identité du Store, le projet, task id, owner, génération et la méthode liée avant d'ouvrir le contrôleur natif. Ce helper n'est pas utilisé ni testé par le reçu R07 consommé ici.
- Le risque de confusion n'est pas hypothétique : le reçu R07 source-slice antérieur `support/r07-supervisor-m04-source-slice-composition-20261216`, reçu blob `4eaa173d92ad7cd0250645e6371105b710f0a296`, a reproduit l'acceptation d'un callback de projet P1 avec un grant M04 de projet P2 et une lecture P2 synthétique par la frontière générique. Il s'agit d'un mauvais raccord du caller de confiance, pas d'un accès réseau ou d'une autorisation réelle ; le callback booléen ne transporte pas l'identité du projet.
- Le reçu M04 du helper strict (`SUPERVISOR-LEASE-RECEIPT.md`, blob `73d7c1781aa2ff52ebcaede7f1eb730dc3a1f8f7`) rapporte 25/25 sur un témoin source-slice et le refus P1/P2. Toutefois, le SHA-256 du témoin local exécuté (`824f8a2bf78e171cf048c8b3f5d51854b7c5782b1fed7d691a802d7cd60523ad`) diffère de celui du témoin commité (`2486cf844cfedd09ac29953fc2c481d3e1d419ae594180cc6f3826546e365465`). Le reçu M06 antérieur `evidence/m06/m03-m04-supervisor-lease-cas-composition-consumer-review-20261216/RECEIPT.md`, blob `f1b5d4b89cd1b3847e6c909f30ac43b3e5af5710`, a déjà conservé `BLOCK_EXACT_EXECUTION_WITNESS_CUSTODY`. Cette revue réutilise ce constat sans rejouer les 25 assertions.
- En conséquence, le PASS R07 courant ne doit pas être transféré au helper strict ni interprété comme une preuve de refus cross-grant. Il prouve le chemin nominal même-grant, pas la résistance au mauvais raccord.

## Limites maintenues

- Le témoin ne lance pas `Supervisor.cycle()`, le backend modèle, proposition/approbation ni le cycle complet. Dans le candidat M03, `cycle()` appelle encore `admit_next()` puis `store.run_once()` ; aucun callsite de cycle intégré n'est prouvé.
- Le `DocumentGrant` est construit par le harnais : provenance non authentifiée. `request origin` et `objective_version` restent non liés/UNKNOWN.
- Le modèle thread du runtime admis reste UNKNOWN ; l'ancien témoin R07 a déjà observé un `sqlite3.ProgrammingError` cross-thread. Aucun résultat de ce reçu same-thread ne lève cette limite.
- Pas de vrai binaire gh, réseau GitHub, token/credential, import complet, suite package maintenue, projet réel, Oracle/Quant, runtime, iPhone, endurance, activation ou promotion.
- C2 reste `STOP/NON_EXECUTED`, N4/N5 `BLOCK`. Aucun STOP ou droit n'est modifié.

## Décision et prochaine action

- Conserver `PASS_SCOPE_R07_SAME_GRANT_SYNTHETIC_CALLBACK_COMPOSITION` uniquement pour les sources et le scénario exacts épinglés.
- Conserver `FINDING_R07_DID_NOT_EXERCISE_STRICT_M04_CLAIM_ADAPTER` et `FINDING_BOOLEAN_CALLBACK_DOES_NOT_BIND_PROJECT`. Ne pas prétendre que le helper strict est qualifié par ce reçu.
- Prochaine preuve utile : R07/M03/M04 publient un nouveau témoin qui utilise effectivement `guarded_native_document_controller_from_claim` (ou un contrat équivalent portant l'identité du projet), avec cas nominal et contre-exemple P1-claim/P2-grant, et conservent les octets exacts exécutés plus le terminal. M03 traite séparément le callsite `Supervisor.cycle()`, la provenance du grant, `request origin` et `objective_version`. Les tests package maintenus restent à exécuter sur checkout DEV synthétique admis.
- M06 consommera les nouveaux blobs sans rejouer les cinq Popen, les 25 assertions ou les témoins déjà exécutés.

**Effets de cette revue :** aucun test R07/M04 rejoué, aucun code source modifié, aucun main/ETAT/PR/rebase/merge/activation, aucun droit ou STOP modifié.
