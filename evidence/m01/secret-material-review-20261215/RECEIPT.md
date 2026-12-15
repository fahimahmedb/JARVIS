# M01 — Revue défensive du stock de preuves

Date : 15 décembre 2026, 16:04 CET  
Rôle : M01 — Infrastructure  
Base vérifiée : `main` / `7ea4391b4970a1fa078ede3323545dc4ed4c8454`  
Dépôt : `fahimahmedb/JARVIS` (privé)  
Périmètre : inventaire des chemins suivis et scan heuristique des journaux/preuves textuels M01. Lecture seule.

## 1. Inventaire de l'arbre Git

Lecture GET de l'arbre récursif au commit exact ci-dessus :
- tree SHA : `7ea4391b4970a1fa078ede3323545dc4ed4c8454`
- `997` entrées, arbre `truncated=false`
- 830 blobs suivis au relevé.
- Recherche des noms/composants de chemin `.env*`, `id_rsa`, `id_ed25519`, `credentials*`, `service-account*`, `secrets*`, `private*`, `certs/`, `keys/`, et extensions `.pem`, `.key`, `.p12`, `.pfx`, `.keystore`, `.jks` : **0 correspondance**.

## 2. Contrôle du mécanisme d'exclusion

`.gitignore` blob `cd9422524dec32404545dd822deb7e9ed8ea749c` contient seulement :
```
__pycache__/
*.pyc
var/
```
Il n'exclut pas les noms courants de secrets. C'est une protection de confort pour l'ajout accidentel, pas une frontière de sécurité : elle ne bloque pas `git add -f`, une API de commit, ni la présence d'un secret dans un fichier ordinaire. Aucun changement de `.gitignore` n'a été fait : aucun fichier sensible correspondant n'a été observé et un simple ajout de motifs ne constituerait pas une garantie.

## 3. Scan heuristique des preuves M01

22 fichiers textuels/JSON, `151282` octets, récupérés à la même base. Motifs recherchés : marqueurs de clé privée, GitHub PAT, AWS access key, Slack token, bearer token, JWT, URL avec identifiants, et affectations de type password/passwd/secret/api-key/client-secret/access-token.

Résultat : **0 candidat** dans les 22 fichiers listés ci-dessous. Aucun contenu correspondant ni valeur secrète n'a été reproduit.

- `evidence/oracle/M01_COMPACT_TERMINAL_20261213.log` — `71b3ddb6af1c861f323b6a55f359fa9f8dcd2e63` (10068 B)
- `evidence/oracle/M01_CONTEXT_FIXTURE_TESTS_20261213.log` — `58f768e8cf10703c70a8b194c2b3fd1516fbf850` (3369 B)
- `evidence/oracle/M01_COPY_WITNESS_20261213.log` — `31dc3c9bdb5292294c174fec75bd64795667894e` (1231 B)
- `evidence/oracle/M01_GGUF_METADATA_20261213.json` — `14bff060785f531a4ed6d3d93ea60c16986f04bb` (1235 B)
- `evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl` — `ce22ad50dd12de6dc63dbd58715d82857f94c5cd` (54807 B)
- `evidence/oracle/M01_MAC_OFFLOAD_DEDICATED_20261213.log` — `e9e42ee0bf6e662756f1d08138d57c67ac4e4762` (3726 B)
- `evidence/oracle/M01_OWNER_ARM_CUTOVER_20261213.log` — `9f2f9a48a9c1c39d17c76572c913bd57a564aed0` (7251 B)
- `evidence/oracle/M01_PARTIAL_FAILED_MISSION_20261213.json` — `332936f33ab189cd1a859aed7b79b1ab2397fcb0` (2122 B)
- `evidence/oracle/M01_PARTIAL_MISSION_TESTS_20261213.log` — `519ffccad1a69aa277e5dcc78fa07bb824e29082` (1701 B)
- `evidence/oracle/M01_TECHNICAL_TESTS_20261213.log` — `6b1e0021a615d33b107d382bdb8df51b80443eed` (29787 B)
- `evidence/oracle/M01_VOCAB_META_TERMINAL_20261213.log` — `a03b476715d730962fc23fa5e27aff4f44c46dd6` (17521 B)
- `evidence/oracle/m01/count-wire-pin-20261214/contrast.log` — `c7f42c9210f67ad2816ea3885b16d92b21b83e42` (231 B)
- `evidence/oracle/m01/count-wire-pin-20261214/stdlib-terminal.log` — `fddd0380bcec99c5b2ec4a24f1fbc5f104ae9407` (681 B)
- `evidence/oracle/m01/count-wire-pin-20261214/terminal.log` — `83464c95ddf9bb7b3633917d07fdead1b7c97801` (1206 B)
- `evidence/oracle/m01/phase-identity-20261214/supplement/resource-challenge.log` — `fa6612c08617ba541261222cde7addded3c0ce17` (230 B)
- `evidence/oracle/m01/phase-identity-20261214/supplement/resource-report.json` — `a4afd29f3ce60140d82ab236395055c24ce564e2` (7433 B)
- `evidence/oracle/m01/phase-identity-20261214/terminal.log` — `064e854120d2f9ffb007b3e0cc05c524b7a48520` (535 B)
- `evidence/oracle/m01/relay-mission-economy-20261213/io-completeness-20261214/green.log` — `fce3178b1f04a8e2c068f57bb12892d81f87b29c` (1789 B)
- `evidence/oracle/m01/relay-mission-economy-20261213/io-completeness-20261214/red.log` — `4ced4b6805d9784fc5d9a9e586df45b254a877c5` (1699 B)
- `evidence/oracle/m01/relay-mission-economy-20261213/overlimit-20261214/green.log` — `6aaba97a696ce8eba95397f0a9f5febe28835dbd` (1481 B)
- `evidence/oracle/m01/relay-mission-economy-20261213/overlimit-20261214/red.log` — `ff85d18aa2fed673ea6bea309317c1b4fefc9a83` (2850 B)
- `evidence/oracle/m01/relay-mission-economy-20261213/post-merge-native-multisample-20261214/full-terminal.log` — `7e0989fa5ae976cb726ea70efd9f0fb440d27417` (329 B)

### Contrôle de l'outil de détection

Tests synthétiques exécutés en mémoire :
- positifs : faux GitHub token, faux bearer token, marqueur PEM de clé privée — **3/3 détectés** ;
- négatifs : placeholder redacted et texte ordinaire de journal — **2/2 non détectés**.

## 4. Verdict et limites

- `PASS_SCOPE_M01_TRACKED_PATH_INVENTORY` — inventaire complet et non tronqué des chemins suivis à cette base.
- `PASS_SCOPE_M01_EVIDENCE_PATTERN_SCAN` — aucun motif candidat dans les 22 journaux/JSON textuels M01 examinés.
- `PARK_FULL_REPO_SECRET_CONTENT_SCAN` — ce lot ne scanne pas le contenu de tous les 830 blobs ; les archives `.gz.b64`, reçus Markdown, sources et fichiers des autres jalons sont hors périmètre. Les motifs heuristiques ne remplacent pas un scanner spécialisé ni les alertes GitHub Secret Scanning.
- `PARK_GITIGNORE_HARDENING` — les motifs d'exclusion seuls ne constituent pas une protection effective et aucun défaut de chemin suivi n'a été observé.
- Tests du projet : NON_APPLICABLE (aucun code ni configuration produit modifié). Tests exécutés : filtres de chemins et de motifs sur les données récupérées ; contrôles synthétiques 3/3 positifs et 2/2 négatifs.
- Effets : aucun droit, service, compte, fichier de production, quota, coût ou configuration de runtime modifié. Aucun secret ni contenu sensible affiché.

## 5. Reprise

Ne pas rejouer le recontrôle Quant déjà reçu. Le point Hermes déjà identifié reste UNKNOWN : retrouver uniquement le reçu terminal OWNER existant ou l'étape exacte déjà exécutée, sans bootstrap, lecture protégée ni contournement. L'activité de l'ancien chat M01 reste UNKNOWN ; ce reçu est un lot distinct et ne prétend pas établir sa cessation.
