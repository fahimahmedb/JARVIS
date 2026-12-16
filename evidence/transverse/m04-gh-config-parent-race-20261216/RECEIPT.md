# Transverse — finding ciblé sur la stabilité du HOME / GH_CONFIG_DIR M04

Date : 2026-12-16  
Statut : `FINDING_SCOPE` / `BLOCK_GH_CONFIG_DIR_STABILITY_BEFORE_PROMOTION` / `UNKNOWN_REAL_CALLER_PATH`

## Cible exacte

- Candidat M04 : branche `m04/gh-elf-interpreter-guard-20261216` @ `689c27f893aaf23ccb89f950914f4cc6edf76825`.
- PR93 : OPEN / DRAFT, HEAD `6f42db654c533fe81f876b175b77271d8364305e`, base `90fedf852c8f2b9677f9e91a3e204f635601d000`.
- Source examinée : `jarvis/github_document.py`, blob `4c4e7fde47f6029841236c73cace84360a1e5df0`, notamment le constructeur `GhReadOnlyGet` et son `__call__`.
- Contrôleur : `jarvis/m04_controller.py`, blob `044a820bccb84ff87db9744c21e6953feddf1538` ; `guarded_document_controller` reçoit `home` en paramètre.
- Tests existants : `tests/test_m04_executable_integrity.py`, blob `9728490c4214f85fab2d6510e12675b7d601c1fa`.
- HEAD main lors de la création de ce reçu : `ba0e05b868fd31e590a2e0458db3c1aee9e4152f`.

Ce finding est distinct du contrôle ELF `PT_INTERP` déjà pris en charge par M04. Aucun changement n'est apporté à sa branche active.

## Fait observé dans le code

Le constructeur valide `root=Path(home)` et `cfg=root/"gh"` : chemins absolus, non-symlink au dernier composant, répertoires, `resolve()==path`, propriétaire UID courant, mode exact 0700, puis configuration vide. Il ne valide pas les permissions/propriétaires des répertoires ancêtres de `root`.

Il conserve ensuite `HOME=str(root)` et `GH_CONFIG_DIR=str(cfg)`. L'appel `__call__` démarre plus tard `subprocess.Popen(..., env=self._env)`, sans revalider ces chemins. `Path.resolve()==path` n'empêche pas un autre UID de renommer l'entrée dans un parent modifiable sans sticky bit.

## Contre-exemple exécuté

Le fichier `repro.py` de ce reçu reproduit uniquement les contrôles `root/cfg` ci-dessus et teste les permissions POSIX dans un conteneur Linux isolé. Il n'importe pas JARVIS, ne lance pas `gh`, ne transmet aucun token et ne touche aucun fichier du projet ou de l'utilisateur.

Exécution réelle : UID 0 pour préparer le fixture, enfant UID/GID 65534 (`nobody`) pour l'action étrangère. Code de retour final : 0.

Résultats :
- `ROOT_CFG_CHECKS_ON_NONSTICKY_PARENT=PASS`
- `FOREIGN_UID_REPLACED_STORED_GH_CONFIG_PATH=PASS`
- `STICKY_TMP_PARENT_PROTECTION=PASS`

Le test démontre qu'un parent 0777 sans sticky bit permet à UID 65534 de renommer le répertoire privé pourtant 0700, puis de le remplacer par un répertoire étranger contenant un `gh/hosts.yml`. La chaîne `GH_CONFIG_DIR` conservée par l'objet pointe alors vers ce nouveau répertoire. Le contrôle positif confirme qu'un parent sticky tel que `/tmp` protège l'entrée root-owned dans ce scénario.

Le test n'exécute pas le constructeur M04 ni GitHub CLI : il démontre la primitive POSIX et l'absence du contrôle d'ancêtres dans le code source. Le détournement effectif d'une requête `gh api`, une lecture de token ou une exfiltration ne sont pas démontrés et restent `UNKNOWN`.

## Pourquoi les tests actuels ne le couvrent pas

Le test M04 crée son scratch avec `tempfile.TemporaryDirectory` sous `/tmp`, puis `home` en enfant de ce scratch. Le parent est donc privé et l'ancêtre système `/tmp` est sticky. Aucun cas n'utilise un parent 0777 non sticky. Le contrôleur reçoit `home` en paramètre ; aucun appelant réel garantissant un parent sûr n'a été démontré dans ce lot.

## Correction minimale proposée au titulaire M04

Avant d'accepter `home`, parcourir et vérifier toute la chaîne des ancêtres selon une politique équivalente à celle de `_trusted_executable` : propriétaires root/UID courant, aucun ancêtre group/world-writable sans sticky bit, symlinks traités explicitement et sans course. Alternative plus restrictive : imposer et vérifier un parent précis déjà admis (par exemple scratch sous `/tmp` sticky ou parent privé non modifiable). Ajouter :
- RED : parent 0777 non sticky + home/cfg 0700 → refus ;
- GREEN : parent sticky sécurisé + home/cfg 0700 → accepté ;
- revalidation/stabilité avant `Popen` si la chaîne peut encore changer.

Ce contrôle ne prouve pas une fuite du token. Il invalide toutefois la garantie que le répertoire de configuration vide reste privé entre le constructeur et l'appel ultérieur ; il doit être corrigé ou la contrainte de parent doit être rendue explicite et imposée avant promotion.

## Autorité, effets et suite

M04 conserve le code, l'intégration et la qualification. Transverse n'a ni modifié sa branche, ni fusionné, ni rebased, ni exécuté le CLI. PR93 reste OPEN/DRAFT. `BLOCK_GH_CONFIG_DIR_STABILITY_BEFORE_PROMOTION` est local à cette garantie ; aucun STOP global n'est levé ou créé par ce reçu. M04 peut intégrer le correctif minimal sur sa branche puis demander un challenge ciblé du delta.

Aucun secret, token, réseau, Mac, service, runtime Hermes, Oracle, Quant-Trade, projet réel, dépense, permission, compte, STOP ou activation n'a été touché.


## Revalidation after main advanced

A subsequent canonical read confirms the same parent-path gap is also present on current `main` `85f3b6f1f16d060683faa5d1d4574de76206ca0e`:
- `jarvis/github_document.py` current-main blob `13b895e77c469aac565068a063cf4ee0d8c9cd27` retains the root/cfg-only validation at lines 206 onward, stores the path strings in `HOME` / `GH_CONFIG_DIR` at line 227, and later starts `Popen` at line 270.
- `jarvis/m04_controller.py` remains blob `044a820bccb84ff87db9744c21e6953feddf1538`; `guarded_document_controller` accepts `home` from its caller and does not constrain the parent.
- The ELF candidate remains `m04/gh-elf-interpreter-guard-20261216` @ `689c27f893aaf23ccb89f950914f4cc6edf76825`; its `github_document.py` blob is `4c4e7fde47f6029841236c73cace84360a1e5df0` and retains the same HOME/config parent gap.
- PR93 remains OPEN/DRAFT, HEAD `6f42db654c533fe81f876b175b77271d8364305e`.

Therefore the finding is not limited to the PT_INTERP support branch; it also exists in the current-main implementation. This still does not establish a real invocation path or credential disclosure. The caller's actual `home` parent remains UNKNOWN, so the correct disposition is to block any claim of stable private GH config until the parent is proven safe or validated in code.
