# Revue transverse — M04 liaison du mode LIVE au dépôt canonique

Date : 16 décembre 2026  
Statut : `PASS_SCOPE_LIVE_MODE_REPO_BINDING_FRAGMENT` / `FINDING_M04_LIVE_MODE_REPO_NOT_BOUND` / `PARK_M04_CANDIDATE_PENDING_REPO_BINDING_GUARD_AND_DISTINCT_REVIEW`

## Pins vérifiés

- Base de cette branche evidence-only : `main` @ `be18420565b20fa26b6f952dfcc16f303dd96dfd` (ref relue avant création).
- Candidat M04 : `m04/owner-document-live-mode-binding-20261216` HEAD `0c7d04340f4d7fab00f3270316c36449fec48432`.
- Candidat `jarvis/owner_document.py` blob `10e6a0f0b7c88a60cfd190b66230a43121e104a7`; test `tests/test_m04_owner_document.py` blob `45af0ac5915700a45b8aa2e80db405a901761386`; reçu M04 blob `04510ec7d6238dfc7450e46820c384cc4891d549`.
- `jarvis/github_document.py` main blob `13b895e77c469aac565068a063cf4ee0d8c9cd27`; `jarvis/memory.py` main blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`; `jarvis/owner_document.py` main blob `d799b845013d5b5e3c98d4a777f6da9523e5ee24`.
- Le candidat M04 rapporte 5/5 assertions sur fragment avec stubs ; suite package NON_EXECUTED. Cette revue ne rejoue pas ces tests et ne modifie aucun fichier M04.

## Finding source-level

Le garde ajouté dans `inspect_documents(..., mode="LIVE_GITHUB_GET_ONLY")` vérifie uniquement les types `GitHubDocumentReader` et `GhReadOnlyGet`. Il ne lie pas leur dépôt à `REPOSITORY`.

Constats dans les sources exactes :

- `GitHubDocumentReader.__init__(repo, project, get_json)` accepte tout dépôt satisfaisant `_repo_valid`, puis stocke `self.repo`, `self.project`, `self._get`.
- `GitHubDocumentReader._object()` construit les endpoints depuis `self.repo`.
- `GitHubDocumentReader.read_document()` vérifie `grant.project == self.project` et le chemin accordé, mais ne vérifie pas `self.repo == REPOSITORY`.
- `GhReadOnlyGet.__init__(repo, ...)` stocke son propre `_repo`; `__call__()` autorise les endpoints préfixés par ce `_repo`. Il ne lie pas ce dépôt à `REPOSITORY`.
- `DocumentGrant` valide le nom logique du projet et les SHA/chemins, sans relation entre `project` et un dépôt GitHub.
- Le garde LIVE candidat n'exige ni `reader.repo == REPOSITORY`, ni `reader._get._repo == REPOSITORY`.

Contre-exemple borné : un `GitHubDocumentReader` et un `GhReadOnlyGet` configurés tous deux pour `fahimahmedb/JARVIS-fork`, avec `project="JARVIS"` et le même commit (un fork peut conserver les mêmes objets Git), satisfont le garde par type. Le rapport est ensuite étiqueté `project="JARVIS"` et `PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY`, alors que la source lue provient du fork, si le credential a accès à ce dépôt.

Le témoin synthétique `probe.py` reproduit le garde et le lien dépôt/transport : 4/4 contrôles PASS. Log `run.log`, SHA-256 `3613fcc24c440491cb450b0ac9f51cee1aeaccd2e0e2fa07b413583ff5bb27e5`; probe SHA-256 `4feda22629700490d1c5310b2e6ba85fb84319a3b686db1eb2e2d926d31136b8`.

## Limite importante

`inspect_live()` dans le chemin CLI actuel construit explicitement `GitHubDocumentReader(REPOSITORY, grant.project, transport)` et `GhReadOnlyGet(REPOSITORY, ...)`. Aucun contournement du chemin CLI pris en charge n'est démontré ici. Le finding porte sur la fonction directe `inspect_documents()` et sur une future/mauvaise configuration interne ; il ne prouve ni accès réseau, ni accès effectif au fork, ni exposition de credential. Le scope réel du token reste non vérifié indépendamment.

## Correction minimale proposée — non appliquée

Pour le mode LIVE, refuser avant `head()` si l'un des invariants suivants échoue :

- `reader.repo == REPOSITORY`
- `reader.project == grant.project`
- `getattr(reader._get, "_repo", None) == REPOSITORY`

Ajouter un cas négatif avec `reader.repo` et `reader._get._repo` tous deux égaux au dépôt fork, plus un cas où seul le dépôt du transport diverge. Garder M04 propriétaire du patch et de sa qualification.

## Décision et limites

- `FINDING_M04_LIVE_MODE_REPO_NOT_BOUND` — garde source-level incomplet pour les appels directs LIVE.
- `PARK_M04_CANDIDATE_PENDING_REPO_BINDING_GUARD_AND_DISTINCT_REVIEW`.
- Identité reviewer distincte : non démontrée ; challenge transverse source-level, pas d'APPROVE formel.
- Aucun code M04/main modifié, aucun PR/merge, aucun ETAT modifié.
- Aucun binaire `/usr/bin/gh`, token, endpoint, réseau, service, Oracle, Quant, runtime ou projet réel utilisé.
- C2 reste `STOP / NON_EXECUTED`. Aucun corpus final, lot masqué ou refusé consulté ou rejoué.
