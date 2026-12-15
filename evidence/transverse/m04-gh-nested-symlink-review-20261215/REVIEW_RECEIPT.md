# TRANSVERSE — challenge de PR93 : chaîne de symlinks imbriquée / TOCTOU

Date : 15 décembre 2026  
Verdict : `FAIL_SCOPE_M04_GH_EXECUTABLE_NESTED_SYMLINK_TOCTOU`  
Décision : `BLOCK_PR93_REVIEW` — correction et régression ciblées requises avant toute revue favorable.

## Canon et candidat examiné

- Main courant à la création du reçu : `18377efba072ab86415e91659278559b4da1b136`.
- ETAT blob : `57b0f86af58830ff05d717a250481fc7dd9c2b6f`.
- PR93 : OPEN/DRAFT, branche `m04/gh-executable-integrity-20261215`, sans commentaire de revue au moment du contrôle.
- Source candidate `jarvis/github_document.py`, blob `201bf543f07f6ecaa1555d3f6cbc095ae30ecdda`; baseline blob `13b895e77c469aac565068a063cf4ee0d8c9cd27`.
- Test maintenu `tests/test_m04_executable_integrity.py`, blob `3abb6d982cbfcba47c031c055794cdc54477e0db`.
- Reçu M04 auteur : `evidence/oracle/m04/gh-executable-integrity-20261215/RECEIPT.md`, blob `e4e8e08d2d6400b74d18da86125d2a1645ccd4f5`.
- Branche candidate fondée sur `21bea668bde75ae85fdb42f1de5b0aac32fff471`; comparaison au main courant : 13 commits ahead / 4 behind, delta limité aux cinq fichiers de PR93. Aucun rebase/merge.

## Constat exact dans le code

Dans le blob candidat :

- L42–66 : `_trusted_executable`.
- L45 : `resolved = exe.resolve(strict=True)`.
- L50–54 : la vérification de propriété par `lstat` porte sur `supplied_path` et les parents de `supplied_path` et `resolved`. Elle ne parcourt pas les symlinks intermédiaires rencontrés dans la cible d'un symlink.
- L236–237 : le garde est appelé une seule fois dans le constructeur.
- L247 : `self._gh` reçoit `str(exe)`, donc le chemin fourni non résolu.
- L255–258 : l'environnement du fils contient `GH_TOKEN`.
- L288 et L298–299 : `Popen` reçoit `self._gh` et cet environnement.
- Le test L73–84 vérifie un symlink directement possédé par un autre UID dans le répertoire sticky ; L48–51 vérifie un symlink sûr direct. Aucun test ne couvre un symlink de confiance pointant vers un second symlink étranger.

## Contre-exemple exécuté

Environnement scratch Linux, Python 3.13.5, UID 0 pour le contrôleur de test, `/tmp` en mode 1777, `setpriv` disponible. UID 65534 crée et possède un symlink intermédiaire dans `/tmp`, initialement dirigé vers `/usr/bin/true`.

1. Un symlink extérieur, possédé par root, est placé dans un répertoire protégé et pointe vers le symlink intermédiaire étranger.
2. Le garde candidat résout l'ensemble vers `/usr/bin/true`, ne voit que le symlink extérieur et les parents du chemin fourni/résolu, puis retourne True. Le symlink intermédiaire UID 65534 n'est pas inspecté.
3. Le constructeur conserve le chemin extérieur non résolu (`str(exe)`).
4. UID 65534 remplace son propre symlink dans `/tmp` pour le faire pointer vers un exécutable synthétique possédé par UID 65534.
5. Le même argument de chemin que celui transmis à `Popen` se résout alors vers l'exécutable étranger ; le spawn synthétique imprime `FOREIGN_LINK_TARGET_EXECUTED`.

Le témoin n'utilise aucun GH_TOKEN, aucun credential réel, aucun réseau, aucune requête GitHub ni aucun projet. Il reproduit seulement le chemin d'exécution qui serait utilisé avant le handoff du token.

## Test de correction minimale

Le même test conserve aussi le chemin final résolu au moment du contrôle (`/usr/bin/true`) et le passe au spawn après remplacement du symlink intermédiaire. Ce chemin reste épinglé et le spawn se termine avec exit 0 sans marqueur étranger.

Correction minimale à examiner par M04 : utiliser pour l'exécution le chemin final résolu et validé, plutôt que `str(exe)`; alternativement, vérifier explicitement chaque symlink de la chaîne et ne jamais réutiliser un chemin non résolu. Conserver un test de régression qui remplace le symlink intermédiaire après validation et exige que le fils non fiable ne soit jamais lancé.

## Exécution et preuves

- Script archivé : `witness.py`, SHA256 `b1cb1714d60d28dff627a9ea37139d793f03c52fd41488f4498952491a2c383b`.
- Journal : `terminal.log`.
- Commande réellement exécutée dans le conteneur scratch : `python3 /tmp/m04_nested_symlink_witness.py`, exit 0.
- Le script contient le corps exact de `_trusted_executable` extrait du blob candidat ; il ne charge pas le package complet. Le spawn est synthétique et reproduit le même argument de chemin que le `Popen` du candidat, sans transmettre de token.

Résultat : `GUARD_ACCEPTS_BEFORE_SWAP=True`, symlink extérieur UID 0, symlink intermédiaire UID 65534, résolution initiale `/usr/bin/true`, résolution après remplacement `/tmp/m04-evil-gh-707`, spawn du chemin non résolu = `FOREIGN_LINK_TARGET_EXECUTED`, chemin résolu épinglé = exit 0. Le journal conserve la sortie exacte.

## Limites, gouvernance et prochaine action

- Défaut de chemin démontré sur le fragment épinglé ; pas une qualification du package complet, de la version/hash du binaire gh, du scope du token, de l'identité runtime read-only, du transport, de T03/T04 ou d'une mission.
- Aucun patch de `jarvis/github_document.py`, aucune PR, aucun merge/rebase, aucun credential réel, aucune permission, aucun coût, aucun modèle, aucune activation.
- Aucun STOP, refus, opération bloquée ou masquée rejoué.
- Même principal GitHub `fahimahmedb` que les autres rôles : challenge technique, pas APPROVE formelle par une identité distincte.

Prochaine action précise : M04 corrige la conservation du chemin exécutable, ajoute la régression imbriquée, exécute le test maintenu et les régressions transport en checkout complet, puis demande une revue distincte. PR93 reste DRAFT/non fusionnée ; T03 reste NON_EXECUTED et T04 reste BLOCK_REAL_M04_ADMISSION.
