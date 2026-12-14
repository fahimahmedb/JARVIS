# M05 — reprise stock local et compilation exacte R3 — 2026-12-14

Main vérifié 2ba2f9be47da8c557e71390984d9c3c3ffc5f2ab. Reprise reçus 7684116595, 7684133816, 7684038701, orientation OWNER 7684114011. Branche initiale 6b0f245aaa0e6b2d11518b9d566447c2c51ddbd8; HEAD avant publication c13385bcaa80fb027ccaec254fc0d364d1eb4ef3; évolution concurrente OWNER sur helper budget conservée, R3 inchangé. Pas de rejeu des 21 tests locaux antérieurs. Tampons PID836974 et837124 demandés en lecture seule : No session found, pas de réexécution.

## Preuves primaires nouvelles Oracle
Appareil quant-p0-targer, 8ceea4d9-4c05-4e47-8030-07f293642676.

PID847276 terminé : apt-cache show libatomic1 en lecture seule, caches désactivés. arm64 14.2.0-4ubuntu2~24.04.2, Filename pool/main/g/gcc-14/libatomic1_14.2.0-4ubuntu2~24.04.2_arm64.deb, Size 11602, SHA256 35d7ecdc48adf16588aaff2e502e1ad524adc122bdeb2a77671582b33f6ef5e6 = pin historique. Version .1, taille11604, SHA256 fdeab74e7ad8572cf69c7024e8040c7ac851f6e667d35f0d429e7a0352840f73 différente. OWNER #7684215955 a retrouvé ce pin parallèlement, reçu consommé sans nouveau test. URI issue de son index http://ports.ubuntu.com/ubuntu-ports/pool/main/g/gcc-14/libatomic1_14.2.0-4ubuntu2~24.04.2_arm64.deb ; HTTPS officiel préféré si disponible, rehash avant extraction privée. Aucun téléchargement, installation ou disponibilité du corps HTTP revendiquée.

PID847291 terminé : lecture réelle sous jarvis-qual par sudo -n -u existant, env -i, GIT_CONFIG_NOSYSTEM=1, GIT_CONFIG_GLOBAL=/dev/null, GIT_OPTIONAL_LOCKS=0, GIT_NO_LAZY_FETCH=1; git --no-replace-objects --no-optional-locks -C /var/lib/jarvis-qual/hermes-source. HEAD exigé 750c82d8c6ea29fe0d431cd71d4baef86692eb64. rev-parse/cat-file -t + ls-tree -r -l :
```
PIN apps/desktop 7a0d09b88755d402872742604ce4459c23914601 tree
PIN apps/shared 953dbcc9ef16361e51e30e06aa0fc8d01739e5f3 tree
PIN scripts/build 784882e606e7cd2ddadca1f37e45885a6e8fa7bc tree
PIN package.json ebc8b4c834a6e571a9fbb08f54ff124b31feeafd blob
PIN pnpm-lock.yaml 53bac5be9a3c0a489db78b92190923c03735937d blob
PIN pnpm-workspace.yaml 086ee1e91c0084de4e18b19b68dc02f825474655 blob
PIN .npmrc c1519f67911da01be2a4bc4d43dd74d17bf5e45e blob
PIN pm/lock.json aebdcea15058750a7eb82f92b0c16e479fe474ac blob
PIN scripts/vitest-worker-slots.mjs ea42a1a3611b5113f7d9138a7c8d5652605605b7 blob
PIN hermes_cli/web_server_dashboard.py d7f276a6d8c14988562025a7b43cce511faeead1 blob
GIT_METADATA_COUNT 6743 BYTES 81518297
PASS_SOURCE_OBJECT_METADATA_ONLY
```
Tous fichiers mode100644 exigés. Aucun checkout, copie, rehash intégral des contenus ni modification de droits. REUSE stock local, pas d'acquisition distante de source nécessaire sur ce constat. Sélection Git locale (archive sélective + source_slice a9c7c3ad08026dd35d0c023a43e39fdafccee2eb, ou extraction directe de blobs) dans scratch admis seulement, vérification des arbres et octets avant patches. Si échec/refus, préserver le refus, ne pas acquérir une archive massive par défaut.

PID847337 terminé, UID1001 Python3.12.3 : source GitHub exacte c7fb8a25d051887cf08191c817a42bfc5a8bf65f fournie comme donnée, hash Git recalculé, ast.parse puis compile du wrapper et de son seul littéral runner. Aucun exec/eval/import du candidat, aucune écriture de fichier, aucun sudo ni lancement du builder.
```
PID 847337 UID 1001 PYTHON 3.12.3
OUTER 27636 6828ebfb04aeaa357bd1e08354575e70d7af5675 67015501be4f9c320a1f8135bbf36b93460ee2cecc2b1e066ad30a926b9dbca6
RUNNER 8114 54e5215ad0ace1299b5375b535bd7c0a1d37907f 699010688cd7eaa080d72e72c07dd1b728fce174207f4a05d312480a88ffe3bb
PASS_M05_R3_EXACT_COMPILE_ONLY_NO_EXECUTION
```
Compilation 2/2; ni test système réel du wrapper, ni build, ni DOM.

## Budget et prochaine étape
Quatre archives toolchain historiques exactes : Node33053712, pnpm natif22823456, pnpm JS1054122, libatomic11602 = 56942892 B, solde arithmétique38057108 B sous cap acquisition95000000 B, non mesure d'ingress actuel. Le volume source local et une éventuelle archive intermédiaire comptent dans le cap global tmpfs, pas comme corps réseau. OWNER #7684225240 traite le helper budget; ne pas dupliquer. Transmission M05 #7684236515. Gardes racine24156209421 B, MemAvailable4500000KiB, cap global tmpfs1879048192 B, deps350000000 B, limites enfants inchangées.

Séquence au prochain lot admissible : réconcilier exclusivité réelle et droits effectifs (préflight frais uniquement à lancement admis), parent privé neuf; extraire sélectivement le stock local et vérifier arbres/blobs, acquisition bornée des quatre archives absentes avec SHA256 exacts avant extraction privée, réemploi patches pagination/consultation exacts et fixture M04/test DOM avant sourceHash, vérifier versions et pins attendus par R3, terminal stage/cleanup ou preuve d'une génération scratch propre; seulement alors deps, build offline, ARTIFACT_PASS natif, DOM ciblé et suite HTTP/recette. Pas de STAGE_PASS fabriqué à partir de métadonnées.

OWNER #7684189279, M02 #7684201003, M01 #7684203272 : deux transports SSH/DC mais même principal ubuntu privilégié; contrôle indépendant de la voie OWNER et cessation réelle/limite commune des anciennes voies incompatibles non démontrés. Ne pas ajouter C2 comme préalable M05. Pour le lancement partagé M05, premier geste discriminant : préciser la provenance du terminal SSH personnel et sa capacité administrative indépendante, sans clé ni secret, puis établir une fenêtre effectivement exclusive selon les voies applicables. Aucune exigence de cession administrative redondante, aucun nouveau verrou coopératif. Ne fermer aucune session, ne modifier ni droits, comptes, services, montages, protections ou accès. Ne pas traiter la compilation ou l'accès lecture sous identité dédiée comme une permission de lancer le stage partagé.

Verdict PASS_SCOPE_LOCAL_SOURCE_OBJECT_METADATA_ONLY, PASS_SCOPE_LIBATOMIC_PIN_METADATA_ONLY, PASS_M05_R3_EXACT_COMPILE_ONLY_NO_EXECUTION. BLOCK_M05_SHARED_STAGE_AUTHORITY ; staging complet, deps, build, DOM, iPhone NON_EXECUTED. M05 ouvert. Aucun coût supplémentaire engagé, aucune promotion, main/ETAT, automation ou travail asynchrone.
