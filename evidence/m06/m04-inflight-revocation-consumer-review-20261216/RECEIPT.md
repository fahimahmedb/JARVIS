# M06 — revue consommateur M04 révocation en vol / durée de vie reader

Date : 2026-12-16

**Verdict :** `PASS_SCOPE_M06_M04_INFLIGHT_REVOCATION_AND_REFERENCE_LIFETIME_CONSUMED` / `NO_CHANGE_REQUIRED_TO_M04_CONTROLLER_SOURCE` / `UNKNOWN_EXPLICIT_PROCESS_EXIT_CODE` / `BLOCK_NATIVE_TRANSPORT_AND_FULL_PACKAGE` / `PARK_REAL_F29_BRIDGE`.

## Périmètre et état

Revue consommateur M06, read-only/evidence-only, d'un nouveau témoin M04 qui couvre le callback déjà engagé lors de la fermeture du contrôleur. Ce lot est distinct de la revue M06 précédente des fixtures et de la libération de références ; il ferme uniquement la lacune de portée « callback en vol », sans rejouer le témoin.

- Main courant à la reprise : `45d78d67a2cdf6e4b93c16eba7639f0b86e78a58`.
- ETAT courant : blob `8325c0299b46d3d1a24b86e80d51970c5d4c793c`.
- Activité physique de l'ancien fil M06 : UNKNOWN ; aucun reçu M06 de consommation de ce nouveau témoin n'a été trouvé dans les surfaces vérifiées. Aucun arrêt du fil n'est revendiqué.
- `ETAT.md` n'est pas modifié par M06 ; sa consolidation est réservée au coordinateur.

## Identités exactes

Branche M04 evidence-only : `m04/controller-inflight-revocation-20261216`, HEAD `0566af4c41f988f278f0b5a13c21bd858258f3cd`, parent du commit final `5ae44fb9d189e46a61eb136933197a39a1282ceb`, base `main@1bd73702ba8a622f3626773f309a7bc0490bb520`.

- Reçu M04 blob `ab8fc0ad3284d233ed6668f63cbc49fe5ca208cf`.
- Témoin blob `c8b82ad572130c5cc30eb48de098103040b59f96`.
- Terminal blob `6a77e796fc613790be0898f9c91558578fff5266`.
- Contrôleur M04 candidat : `jarvis/m04_controller.py`, blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`, commit source `818c6cec17eed67036c3ae216749eecbb2691e5f`.
- Projection : `jarvis/hermes_document.py`, blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- Main courant : projection blob `e77afaed5b0722eb708af82a577d1851cda19d8b`, contrôleur main blob `044a820bccb84ff87db9744c21e6953feddf1538`. Le contrôleur candidat `77450c3f...` n'est pas intégré.

Comparaison fraîche contre main courant :
- Branche M04 in-flight : 3 commits ahead / 13 behind au dernier contrôle ; diff limité aux trois artefacts evidence-only. La première comparaison 3/9 correspondait au snapshot main e823 et est supersédée.
- Candidate M04 controller : 16 ahead / 71 behind ; le diff inclut code contrôleur et tests ; candidate non intégrée.

## Résultat consommé — pas rejoué

Le témoin extrait par AST `guarded_document_controller` du blob M04 exact et `_request` + `document_result` du blob projection exact. Il recalcule les Git blob SHA-1 avant extraction.

Deux cas synthétiques en thread :
1. **Transport après fermeture :** le reader en vol reprend après la sortie du contexte ; le latch `revoked` refuse l'appel transport avec `DOCUMENT_REVOKED`.
2. **Retour local après fermeture :** le reader retourne un document synthétique après la sortie du contexte ; le contrôle post-lecture refuse avant projection de page.

Le terminal montre aussi :
- callback échappé toujours refusé après fermeture ;
- cellule reader de la fermeture vidée à la sortie du contexte ;
- reader/transport actifs conservés jusqu'au retour du callback en vol, puis collectables ;
- mutation control retirant `revoked.set()` : le callback en vol retourne alors la page synthétique après fermeture, démontrant que le latch est discriminant.

## Challenge et limites exactes

- Le témoin utilise `FakeReader`, `FakeTransport`, des événements de thread et des documents synthétiques. Aucun transport GitHub réel, registre Hermes natif, import du package complet, credential, réseau, projet réel, Oracle ou Quant.
- Le témoin appelle `subprocess.check_output(["git","show",...])` pour extraire les sources exactes. La mention M04 « aucun Popen » doit donc être comprise comme « aucun Popen de transport/produit » ; littéralement, le témoin lance Git via subprocess pour lire les blobs.
- Le terminal ne consigne pas explicitement un champ `exit_code`. Les marqueurs PASS et le contre-exemple attendu sont présents ; le code de sortie exact reste `UNKNOWN` dans le terminal archivé.
- Aucun effacement mémoire sécurisé, annulation OS de processus, STOP/quiescence réel, isolation de credential, admission, T03 ou T04 n'est démontré.

## Décision M06

- `PASS_SCOPE_M06_M04_INFLIGHT_REVOCATION_AND_REFERENCE_LIFETIME_CONSUMED` : la révocation d'un callback en vol et le maintien temporaire puis la libération des références sont démontrés sur les fragments source-derived et fixtures synthétiques.
- `NO_CHANGE_REQUIRED_TO_M04_CONTROLLER_SOURCE` dans le périmètre examiné.
- `UNKNOWN_EXPLICIT_PROCESS_EXIT_CODE` : ne pas transformer l'absence de code de sortie explicite dans le terminal en preuve exit 0.
- `BLOCK_NATIVE_TRANSPORT_AND_FULL_PACKAGE` : aucun vrai `GhReadOnlyGet`, Popen transport, registre Hermes natif ou suite package.
- `PARK_REAL_F29_BRIDGE` : la candidate M04 reste non intégrée et l'origine/fraîcheur du scope M03 reste séparée.

C2 demeure `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`. Aucun droit, STOP, service, runtime, projet réel, coût, activation ou admission modifié.

**Prochaine action utile :** M04 termine la suite maintenue sur le checkout exact et la qualification native du transport/registre dans un DEV admis ; M03 établit séparément l'origine fiable/fraîche du scope. M06 ne rejoue pas ce témoin.


## Correction de publication

La première écriture du reçu a omis le paramètre de branche et a créé ce seul fichier sur `main` au commit `31023f8ddf448fc22222b5a16a991926a0ac52c6`. L'erreur a été détectée à la vérification immédiate. Copie evidence-only sur la branche dédiée `m06/m04-inflight-revocation-consumer-review-20261216`; le fichier sera retiré de l'arbre `main` par un commit de correction. L'historique Git conserve l'ajout temporaire `31023f8ddf448fc22222b5a16a991926a0ac52c6`, la copie sur cette branche au commit `ea78665f688fbb65b0814afb6e0e276d3022f7dd`, puis le retrait du seul fichier de main au commit `f3f1c4965eabdac48a66733b788e15cf46f271a7`. Les deux commits main ne touchent que ce fichier ; l'arbre main ne le contient plus. Aucun code produit ni `ETAT.md` n'a été touché.


## Réconciliation finale après publication

- Main au dernier contrôle : `f3f1c4965eabdac48a66733b788e15cf46f271a7`; ETAT blob `a0892849511b4dda4d782327cd6ab8a9154a5446`.
- Comparaison fraîche de `m04/controller-inflight-revocation-20261216@0566af4c41f988f278f0b5a13c21bd858258f3cd` contre ce main : 3 ahead / 13 behind ; seuls les trois fichiers evidence M04 diffèrent.
- Les sources courantes restent `hermes_document.py@e77afaed5b0722eb708af82a577d1851cda19d8b` et `m04_controller.py@044a820bccb84ff87db9744c21e6953feddf1538`. La candidate `m04_controller.py@77450c3f3bdbb204b610fe25c7c974a6814b2a56` demeure distincte/non intégrée.
- L'ajout temporaire sur main `31023f8ddf448fc22222b5a16a991926a0ac52c6` et son retrait `f3f1c4965eabdac48a66733b788e15cf46f271a7` ne touchent que ce reçu. Le chemin du reçu est absent de l'arbre main après nettoyage ; ETAT et sources sont inchangés par ces deux commits.
