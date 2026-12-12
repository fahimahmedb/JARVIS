# JARVIS — M02 / ASSISTANT — manifeste hors ligne Hermes + Qwen

Date : 2026-12-13 Europe/Paris. Livrable de préparation, non canonique, transmis au propriétaire. Aucun accès Oracle, téléchargement de dépendance, installation, activation, modification GitHub ou appel modèle par cet assistant. Le principal conserve l'admission, l'exécution, le choix et la recette. Ce dossier ne crée ni registre ni autorisation.

## 1. Entrées et critère de livraison

Base GitHub lue : `fahimahmedb/JARVIS@5b9af0957572e55c00fccb2de2a0c0839ed47820` (main au début de la mission). AGENTS `5d6ed5cbb51cf1859c4c7c60245e542998a2a5ce`, MANDAT `37469364e8facdc24522be4dfac351eefff8d8df`, ETAT `3bc6da3edbc186a1cb8173642ab687e4962dfa97`, ROADMAP `de18c86fd82be2656f432fe4256a8d1d84836682`, assistant `4a2323f93e6ce171b4756ae3d34fb0316133f4e3`. Skills autonomous-execution, project-recovery, zero-cost, security, delivery lus. CAPABILITES et REUSE consultés pour limiter le périmètre P0.

Besoin : établir une liste déterministe des distributions du profil Hermes de base, avec tailles, hashes, réemploi des pièces existantes et limites de fermeture. Critère : identités exactes dans les verrous, séparation D/T/B, aucun extra racine sans besoin, aucune disponibilité déduite d'un lock, méthode locale de rapprochement reproductible. Livraison d'entrées, pas de qualification de produit.

Recontrôle en clôture : `main` a avancé à [`ee843909a6bb2ca5ffccd8ef9bcbe66770f4c80c`](https://github.com/fahimahmedb/JARVIS/commit/ee843909a6bb2ca5ffccd8ef9bcbe66770f4c80c), ETAT blob `e07072931bfe0929b78e751e3f93e0e1a2e678d4`. Comparaison GitHub : 3 commits, seuls ETAT.md et le reçu `COORD_DC_SUDO_SETTING_20261213.md` diffèrent ; les entrées de ce livrable restent valides. Le coordinateur a consolidé le retrait de sudo de blockedCommands sur ordre OWNER, sans test sudo ni nouvelle admission native. Ce réglage global ne confère aucune autorisation au présent assistant et ne ferme aucun gate d’isolation ou de dépendances. Aucun changement de réglage par cet assistant.

Source exacte : [NousResearch/hermes-agent v1.0.2 @ 750c82d8c6ea29fe0d431cd71d4baef86692eb64](https://github.com/NousResearch/hermes-agent/tree/750c82d8c6ea29fe0d431cd71d4baef86692eb64). Fichiers lus :

| Fichier | Blob Git |
|---|---|
| `pyproject.toml` | `8eeec941399dffb987df30cbb8ada7cd7b6cdabf` |
| `uv.lock` | `274f123cf618acc6ca87aaa55376dfb6f7abda34` |
| `pm/lock.json` | `aebdcea15058750a7eb82f92b0c16e479fe474ac` |
| `pm/pyproject.toml` | `dfb68a98918cd4a8e61b5dff8481fd489e92fd33` |
| `pm/uv.lock` | `f0a7de5f4feaa3dfba68864d11f1ab613c11d88f` |
| `setup.py` | `4da2257063c61f12c4453f2ff044a930740597f4` |
| `hermes_bootstrap.py` | `bbe2bd619f1ceab2f166cf4e0060b1f728dd0898` |
| `hermes_cli/venv_sync.py` | `ea977e7aa06e98edf3dc42ee058bc09572aeac53` |
| `apps/docs/content/en/user-guide/local-models.md` | `ba475864817e12b139558bea8275be1182287636` |

## 2. Déjà acquis — ne pas rejouer

- Compte `jarvis-qual` UID/GID 994/987 sans groupe supplémentaire ; source privée `/var/lib/jarvis-qual/hermes-source`, HEAD exact ci-dessus, arbre propre et sans remote/alternates à l'observation. [Reçu du contrôle PID 789809](https://github.com/fahimahmedb/JARVIS/blob/76662818fe0eacde57841d87b13735d97ce8b69d/evidence/oracle/reuse/COORD_HERMES_VERIFY_L09A_CHAIN_20261212.md), blob `83bc21aafb6c97a03e960848c97f95a60faae427`. Cela ne démontre pas une sandbox complète.
- [Reçu acquisition PID 809038](https://github.com/fahimahmedb/JARVIS/blob/7c9781ffd6616a460ef696e2a31a7197ff63d11c/evidence/oracle/reuse/COORD_PIN_ARCHIVES_STAGED_20261213.md), blob `18b91aa66841d82f7e5423d337ecc193ba4e958e`, exit 0. Répertoire `/var/lib/jarvis-qual/toolchain-pins-20261212` :

| Archive | Octets | SHA256 |
|---|---:|---|
| `cpython-3.14.9+20261021-aarch64-unknown-linux-gnu-install_only.tar.gz` | 58711403 | `847895ba727440b012207bb0192282d7e182eb991ae5c7bb5c35c6a12a99e732` |
| `uv-aarch64-unknown-linux-gnu.tar.gz` (0.13.5) | 15914298 | `4bb69cf95ed13f23713bb7bc09f241896ea0c75b7c557e615a20604b82f9c403` |

- [Reçu préparation PID 809211](https://github.com/fahimahmedb/JARVIS/blob/5b9af0957572e55c00fccb2de2a0c0839ed47820/evidence/oracle/reuse/COORD_PIN_PREPARATION_RESULT_20261213.md), blob `43b0dc1b86b0ba2003226c75e7375b40d252b4b2`, exit 0. `PASS_SCOPE_PINNED_TOOLCHAIN_EXTRACTED_NOT_EXECUTED`. Sous `/var/lib/jarvis-qual/toolchain-prepared-20261213` :

| Binaire relatif | Octets | SHA256 |
|---|---:|---|
| `python/python/bin/python3.14` | 70558608 | `9d9e7b954f88f8c1acba21bdefce6689ddcdd9004cb2f6870ef968994d747571` |
| `uv/uv-aarch64-unknown-linux-gnu/uv` | 31968952 | `2914576f11ea3e2f66145703b8e15acc4a9bf0c2409f6b699cd3914966f26460` |

ELF ARM64 identifié, 209391808 octets réguliers extraits ; pas de test des exécutables, ni PM store publié. Quant modèle PID 786136, timer/service actifs et timestamps identiques avant/après, selon ces reçus seulement. L'attestation Always Free ne couvre que les deux archives ; facture et quotas globaux UNKNOWN. Ne pas substituer l'ancien uv 0.13.15 ou Python système 3.12.3.

- [QWEN_P0_GREEN](https://github.com/fahimahmedb/JARVIS/blob/14f663062c3fbe3deb01330ad0488bdfccf958cc/evidence/oracle/reuse/QWEN_P0_GREEN.md), blob `5854d362bf607ea868c661609a564bab38633327` : modèle alias `jarvis-qwen35-4b`, slot 65536, 3/3 cas, 5 requêtes, médiane 48.411 s. Unité temporaire arrêtée et Quant restauré. Ne présumer ni endpoint encore actif ni nouveau droit d'accès aux poids. Le témoin P0 n'est pas Hermes, contexte réellement rempli non démontré.
- [Archive QA M02 retrouvée](https://github.com/fahimahmedb/JARVIS/blob/82c3d6151d2e9ed27da6bff165bddd5cf40b3262/evidence/oracle/reuse/M02_ARCHIVE_RECOVERY_REVIEW_20261212.md), blob `bfba7f98aa7c85a09ea90d5be2a10e3e0daeba2f` : ZIP 42566 octets SHA256 `7571a852cb84775908a3362a8ceb4ce0aa11493432fad2cc5c06dd3ee099af9e`. `qa_m02.py` SHA256 `2ad4ba3dcf4ee6c3aea8e4ffc9ffb0c00c01a2ee45253390d7a5480c7d4c6bec`, `capture_first_real.py` `af356571bfe003a0d3e3a5202c78520a3055c4b7efcfbe684d4427d6d0acf43e`. Réutiliser la passation originale et REAL_EXECUTION.md, pas reconstruire un corpus. Le collecteur réel ne couvre que C2/proof et le chemin HTTPX synchrone. Origine historique globale limitée ; 0 requête runtime observée dans l'archive.

## 3. Manifeste de préparation : candidat sans extra racine

`manifest.tsv` : nom normalisé du package, version verrouillée, classe (`D` direct, `T` transitif, `B` build seulement), taille compressée, SHA256 exact du wheel candidat. Aucune ligne n'est un fichier déclaré installé/acquis. Toutes les lignes de wheels sont des métadonnées des verrous, pas des octets de distributions récupérés.

- 333 entrées dans le verrou universel, mais 76 distributions de base sélectionnées : 39 directes + 37 transitives, 107 arêtes retenues (racine incluse). Hypothèse CPython 3.14 standard (non free-threaded), Linux GNU aarch64 non Android. Marqueurs Windows/Android/PyPy exclus selon leur vérité sur cette cible. Les extras transverses `httpx[socks]` (socksio) et `PyJWT[crypto]` font partie de la base. Aucun extra Hermes, aucun groupe dev/test. `urllib3`, FastAPI, uvicorn et autres ranges suivent les versions du verrou, jamais une résolution latest.
- 76/76 ont au moins un wheel candidat par filtrage statique de nom/tags : 55 universels et 21 manylinux aarch64. Choix reproductible : premier wheel compatible par ce filtre dans l'ordre du lock, une seule variante par package. Cas à variantes multiples (aiohttp, charset-normalizer, cryptography, frozenlist, multidict, propcache, wcwidth, yarl) : le principal peut retenir une variante déjà présente dont le hash est dans le verrou, après contrôle des tags et mise à jour explicite de la liste de préparation (pas du verrou). Pas de sdist ni compilation de dépendances en repli.
- Payload sélectionné 48 691 423 octets (46,44 Mio), avant extraction/cache ; ne mesure ni taille disque finale ni trafic/facture. Ce n'est pas la taille restante à transférer : disponibilité des wheels UNKNOWN, ni absence ni présence démontrée. Priorité au stock admissible existant, sans réutiliser de cache d'un autre projet sans autorisation.
- PM : `pm/pyproject.toml` et `pm/uv.lock` définissent 4 dépendances séparées, packaging 26.3, ruamel-yaml 0.18.16, tomli-w 1.2.0, truststore 0.10.5. Les 4 hashes de wheels candidats sont identiques à ceux de la fermeture base : pas de payload supplémentaire pour ces quatre fichiers si PM retenu. Venv PM et venv app restent distincts ; réutilisation d'octets, pas fusion des environnements ou publication d'un store.
- Build source : `pyproject.toml` impose `setuptools==84.1.0` et `wheel==0.48.0`. Setuptools présent dans `uv.lock` (ligne B, 819380 octets) ; **wheel 0.48.0 absent du verrou racine**, hash/URL/taille UNKNOWN. Total base + setuptools = 49 510 803 octets, sans wheel. Si installation editable retenue, obtenir une preuve exacte du wheel de build (et de sa fermeture éventuelle) via une admission distincte. Ne pas enlever cette exigence, ne pas autoriser automatiquement build isolation en ligne. `setup.py` bloque le wheel/sdist Hermes classique hors Nix ; privilégier le checkout existant. Ne pas forcer `HERMES_NIX_BUILD=1`.
- Point ABI : Pillow annonce manylinux_2_27/2_28, pillow-heif 2_26/2_28 ; confirmer tags acceptés, glibc réelle, mode CPython, dépendances ELF, compatibilité des imports. `nemo-relay==0.11.0` est dans la base sur ARM64 GNU ; son wheel candidat 10390006 octets, pas une preuve de fonctionnement ni de codec Qwen.

### PARK pour ce parcours

Extras `all`, messaging, web search, mcp, voice, TTS, documents enrichis, uvloop, dev/test, moteurs modèles PM, Node/npm/pnpm, navigateur/headless, skills marketplace et services : pas justifiés pour C2/proof. Les paquets de base browser-harness, FastAPI, firecrawl-anydoc, etc. restent dans le verrou mais leurs fonctionnalités ne sont pas admises. `ripgrep` 15.2.0 dans PM lock, à envisager uniquement si le tool réellement choisi exige search_files et qu'aucune version admissible n'est déjà disponible ; non obligatoire pour C2/proof. Aucun nouveau runtime llama.cpp ou poids modèle pour le parcours proposé : réutiliser le candidat Qwen sous admission du principal.

## 4. Mode d'emploi réutilisable (pour le principal, après admission appropriée)

### A — Inventaire sans installation

Reprendre le checkout local épinglé, ne pas le recloner. Le helper `resolve_manifest.py` utilise uniquement la bibliothèque standard Python 3.11+, ne lance aucun sous-processus, ne télécharge rien et ne change aucun fichier. Il vérifie les cinq blobs Git exacts, fait correspondre nom/version/hash/taille des 77 lignes au verrou, et re-vérifie les quatre correspondances PM. Il restitue les noms de fichiers et URL exactes depuis le lock, sans jamais les ouvrir. Exécuter uniquement dans l'environnement de travail autorisé du principal, avec un interpréteur déjà admissible ; exemple générique (non exécuté sur Oracle) :

```sh
python3 -B resolve_manifest.py /chemin/checkout-hermes-exact > candidats.tsv
python3 -B resolve_manifest.py /chemin/checkout-hermes-exact --wheelhouse /chemin/stock-admis > inventaire.tsv
```

Le premier mode fournit `UNKNOWN_NOT_INVENTORIED`. Le second compare uniquement les fichiers candidats du dossier explicitement fourni, par taille et SHA256 (symlinks refusés), sans balayer d'autres projets. Exit 0 = correspondances métadonnées et, si stock fourni, 77 fichiers candidats présents ; 2 = au moins un fichier absent/invalide, 3 = entrée/lock/manifest non conforme. **Même exit 0 n'est pas fermeture complète** : wheel de build non verrouillé, tags, ABI, fermeture native et PM non qualifiés. Le script ne prétend pas résoudre un autre commit ou une autre plateforme. Le rapport est une aide de préparation, pas un reçu d'installation.

### B — Préparer seulement les manquants réellement nécessaires

Le principal valide d'abord la compatibilité effective ARM64 GNU et Python/uv épinglés, l'enveloppe d'isolation, les droits et le coût. Réutiliser les fichiers qui correspondent ; obtenir une admission distincte pour les seuls manquants, avec URL, SHA256, taille, volume total et quota/coût. Aucun téléchargement implicite, index de fallback, source Git distante, build sdist ou nouvelle permission. Si aucun stock complet admissible et pas d'autorisation d'acquisition, BLOCK local. Si un autre wheel verrouillé convient mieux à la cible, enregistrer le choix exact avant toute installation.

### C — Fermeture native dans un testenv jetable (choix du principal)

Séparer testenv privé, home Hermes, cache uv, scratch et éventuellement store PM, sous compte dédié. Ne pas toucher le Python système, les venvs existants ou le source canonique. Pour un premier essai des dépendances seules, envisager `uv sync --frozen --offline --no-default-groups --no-install-project --no-build` avec interpréteur absolu épinglé et cache/stock local préparé ; confirmer syntaxe et mode de fourniture du stock sur le binaire 0.13.5 réellement admis. Un simple `--find-links` ne garantit pas que uv puisse substituer son cache aux URLs de lock : vérifier le mécanisme local avant choix. Ne pas lancer un sync si les fichiers nécessaires ne sont pas présents ; ne pas passer à `--all-extras`. Cette commande indicative ne construit pas le package ni les launchers et ne constitue pas un témoin CLI. Le principal arbitre entre une exécution depuis le checkout dans son environnement de test et l'installation editable (build requirements supplémentaires). Aucun contournement de PM, aucun faux stamp ; si le lancement natif exige une préparation PM supplémentaire, la documenter comme manquant et utiliser le chemin natif admis.

Le code `hermes_cli/venv_sync.py:529+` montre que le lancement peut adopter/réparer et synchroniser un checkout. `HERMES_DISABLE_LAZY_INSTALLS=1` est testé dans `prepare_launch` et évite ce chemin ; ce n'est pas une garantie globale d'absence de téléchargement. `hermes_bootstrap.py:697+` appelle encore récupération et activation de dépendances. Donc pas de `hermes --help`, `hermes update`, `hermes pm repair/install` ou `hermes model` aveugle ; aucune mutation du compte principal. Exiger une vraie interdiction OS d'egress/metadata et des accès hors périmètre, pas seulement des variables d'environnement, avant toute exécution de code Hermes. Les canaris de refus sont à la charge du principal.

### D — Premier parcours modèle sans auto-installation

La doc source `local-models.md:137+` autorise un serveur llama-server externe compatible OpenAI. Exemple conceptuel, non activé : `local_runtime.enabled: false`, `model.provider: llamacpp`, `providers.llamacpp.base_url: http://127.0.0.1:<port-admis>/v1`, `providers.llamacpp.model: jarvis-qwen35-4b`. Port, chemin de serveur, poids et alias réellement servis doivent venir du lot du principal. Ne pas pointer vers Quant ni démarrer le moteur PM ; pas de clé distante, aucune chaîne de fallback, allowlist OS limitée à la fixture loopback et refus effectif du reste. Contrôler réellement les providers et outils admis ; la config n'est pas un contrôle d'accès. Aucune transmission privée, aucun service permanent.

Ordre proposé des gates du principal : (1) identité et compatibilité runtime des deux binaires préparés ; (2) fermeture de dépendances dans testenv et imports natifs ; (3) canaris d'isolation, refus et absence de fallback ; (4) témoin CLI/Hermes dans cette enveloppe ; (5) admission séparée du chemin Qwen dédié et C2/proof seul, vrai dispatch/callback, capture détachée conforme à l'archive originale. Ne pas relancer Qwen P0 ni les 53 tests historiques. Un --help, un import ou un modèle HTTP joignable ne vaut pas C2/proof. Pas de modification des critères QA. La suite C2/C1/contexte et verdict M02 relève du principal et de la recette indépendante.

### E — STOP/reprise

En cas de manque, conserver les pièces déjà vérifiées et identifier la ligne précise ; aucun nettoyage global, remplacement de cache, relance aveugle, changement de permission, fallback réseau ou re-résolution. Le testenv est jetable ; ne supprimer que ses propres artefacts identifiés et après décision du principal. Garder source et archives initiales intactes. Journaliser les versions/binaires/hashes, profils/flags, preuves d'isolation, logs et décision dans la passation du principal ; coordinateur seul consolide ETAT. Ne jamais confondre préparation, installation, qualification, intégration et activation.

## 5. Verdict et limites

`DELIVERED_SCOPE_OFFLINE_DEPENDENCY_INPUTS` : liste statique de candidats et mode d'emploi livrés, non revue indépendante. `BLOCK_BUILD_WHEEL_PIN` (nom assistant, descriptif, non inscrit au canon) si build editable requis et wheel 0.48.0 non prouvé. `UNKNOWN_WHEELHOUSE_AVAILABILITY`, `UNKNOWN_NATIVE_TAGS_AND_IMPORTS`, `BLOCK_TOOLCHAIN_PINNED_NOT_DEMONSTRATED`, `BLOCK_REAL_M02` restent. La disponibilité réelle des 77 fichiers, le mécanisme uv offline/PM et les gates restent à démontrer. Pas de nouveau téléchargement, d'accès projet réel ou service. Aucune mutation du canon ; le propriétaire reçoit ce dossier dans le chat et choisit la suite.

Vérification de production du livrable : extraction statique des arêtes du verrou exact via outil GitHub, variantes sélectionnées et SHA/tailles relevés ; comparaison de la liste reproduite avec le TSV (6974 octets, FNV-1a 64 `8f62b9840f45dc2e`, contrôle de transcription non cryptographique) ; SHA256 du livrable dans SHA256SUMS. Tests locaux du helper sur fixtures synthétiques uniquement, voir `VERIFICATION.txt`. Le helper n'a pas été exécuté sur le checkout Hermes réel ; aucun import, build, test natif, modèle ou appel Oracle. Le contre-exemple du build wheel absent du lock et les risques de lancement automatique ont modifié la procédure : aucune déclaration de fermeture complète.
