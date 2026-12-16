# Revue transverse — candidats M02 TI06/TI07

Date : 16 décembre 2026  
Statut : `PASS_SCOPE_TI06_CANDIDATE_RECHECK` / `NO_CHANGE_REQUIRED_TO_TI06_SINGLE_MECHANISM_PREDICATE` / `PASS_SCOPE_TI07_CANDIDATE_RECHECK` / `FINDING_TI07_UNHASHABLE_IDENTIFIERS_RAISE` / `UNKNOWN_TI07_PEER_NOTE_BLINDNESS_SCOPE` / `PARK_ADOPTION_PENDING_M02_CORRECTION_AND_DISTINCT_REVIEW`

## Base et périmètre

- Base de cette branche evidence-only : `main` @ `99b29376b902c1147fd6bcb895f0be6ec7b02d4c` (ref `refs/heads/main` relue avant création).
- TI06 candidat : branche `m02/ti06-context-cache-memory-evidence-contract-fix-20261216` HEAD `2254ae63e6e04b4ccd680af2bfdc7b525932c390`, script `corrected_predicates.py` blob `de94a8383aa10b004d9c5cb83ece31eed2e4124c`, reçu blob `471c914a212580edbbfaaec60b8d6ba82883d903`.
- TI07 candidat : branche `m02/ti07-domain-scope-claim-evidence-gate-fix-20261216` HEAD `0d8b9899a16308bdb3fe651042f6f2618592cb1f`, script `corrected_predicates.py` blob `cb840b19d6f8656ac654b4240ea089568acba37b`, reçu blob `305d252d6332dfcd2d2762cdd79aa60d66e4c1c3`.
- TI07 original : branche `m02/ti07-domain-scope-claim-evidence-gate-20261216` HEAD `380e310eaf4b98c0ed91dac7ad642176bcb8e3a3`, `challenge.py` blob `079714c2f8ec08310618782478ffa3f857bc25f4`.
- Critères : `docs/oracle/m02/04_STRATEGIE_TESTS.md` blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0` ; SFD `docs/oracle/m02/03_SFD.md` blob `1cadef94e86a5cd04505f11bfc88dbaf8e52b72f`.
- Revue limitée aux prédicats synthétiques et à leur robustesse d'entrée. Aucun patch sur les branches M02, aucun code produit, PR, merge ou ETAT modifié.

## TI06 — résultat borné

Le fichier exact du candidat (blob `de94a8383aa10b004d9c5cb83ece31eed2e4124c`) a été reconstitué et son Git blob SHA vérifié avant exécution. Résultat : 9/9 cas PASS ; baseline propre, cache seul et mémoire seule acceptés ; combinaisons cache+mémoire, mémoire+cache et baseline avec mécanisme actif rejetées.

Dans le périmètre précis du prédicat d'isolation des mécanismes : `NO_CHANGE_REQUIRED`. Cela ne prouve ni le contexte réellement servi, ni les performances, ni le backend/cache/mémoire réels, ni la qualification runtime. Reçu de recontrôle `ti06-recheck.log`, SHA-256 `caceda0f224ca6824ce0b3dae9f0456519f9a6f18a399b5161fc0efa8191d715`.

## TI07 — challenge supplémentaire du candidat

Le fichier exact du candidat (blob `cb840b19d6f8656ac654b4240ea089568acba37b`) a été reconstitué ; le Git blob SHA calculé correspond exactement. Son jeu existant s'exécute : 26/26 cas attendus PASS. Log `ti07-26-case-recheck.log`, SHA-256 `193cb90a79d733c60d60d201b4ca790401c3f99aadbc3d4721da70a4057748be`.

### Finding confirmé

`rater_guard()` construit `ids`, puis exécute `set(ids)` avant de valider que chaque identifiant est une chaîne. Il exécute ensuite `set(author_ids)` sans valider le type des éléments. Deux entrées JSON-compatibles reproduisent un `TypeError` non converti en verdict `UNKNOWN` :

- identifiant d'évaluateur `id=[]` → `TypeError: unhashable type: 'list'` ;
- `author_ids=[[]]` → `TypeError: unhashable type: 'list'`.

Le défaut existe déjà dans le prédicat d'origine et subsiste dans le candidat corrigé. Il ne démontre pas un faux PASS, mais empêche le garde de retourner son verdict structuré fail-closed sur ces formes d'entrée.

Correction minimale testée, non appliquée : valider d'abord que `author_ids` est une liste non vide de chaînes non vides ; vérifier chaque évaluateur comme dictionnaire et chaque `id` comme chaîne non vide ; seulement ensuite construire les ensembles pour unicité et chevauchement. Les six contrôles locaux du garde minimal passent (nominal, identifiant évaluateur non hashable, auteur non hashable/non chaîne, doublon, chevauchement auteur) : 6/6 PASS. Probe `probe.py`, SHA-256 `b0bd7de3484137b0344377997512077760dd36cbde649388e0d652f9bf9a4236` ; journal `run.log`, SHA-256 `1c427cb26ab7e52126c29595a7e4117724a0f9deb8b48dc15aef5f1b3afdcbe9`.

### Ambiguïté à résoudre, pas un finding confirmé

Le contrat de test demande des évaluateurs aveugles aux notes des autres. Le candidat vérifie `blind`, `identity_hidden` et `variant_order_hidden`, mais ne donne pas de champ distinct pour l'aveuglement aux notes des pairs. Une entrée `peer_notes_hidden=False` est ignorée et retourne `PASS`. `blind=True` pourrait être défini comme assertion composite couvrant aussi les notes des pairs ; cette sémantique n'est pas explicitée dans le candidat ni le SFD consulté. Décision : `UNKNOWN_TI07_PEER_NOTE_BLINDNESS_SCOPE`. M02 doit soit documenter précisément la portée de `blind`, soit ajouter un champ explicite et un cas négatif.

Le SHA de qualification est contrôlé au format seulement : une valeur synthétique de 64 zéros retourne `PASS`. Le reçu M02 précise lui-même qu'un SHA ne prouve pas la réalité de la qualification ; ce point reste donc une limite déclarée, pas un finding nouveau. `UNKNOWN_REAL_REFERENCE_AND_RATER_QUALITY` reste inchangé.

## Décision, limites et handoff

- TI06 : `NO_CHANGE_REQUIRED` dans le périmètre étroit du prédicat d'isolation.
- TI07 : `FINDING_TI07_UNHASHABLE_IDENTIFIERS_RAISE` ; `UNKNOWN_TI07_PEER_NOTE_BLINDNESS_SCOPE` ; `PARK_ADOPTION_PENDING_M02_CORRECTION_AND_DISTINCT_REVIEW`.
- Prochaine action M02 : corriger son candidat TI07 à la source, ajouter les cas de régression et clarifier la dimension « notes des autres ». La revue ici ne modifie ni ne remplace le code M02.
- Identité reviewer distincte : non démontrée ; cette preuve est un challenge transverse source-level, pas un APPROVE formel ni une revue indépendante par un autre compte.
- Aucun humain réel, évaluateur, référence senior/expert, final/holdout, modèle, Qwen, Hermes, runtime, endpoint, réseau, Oracle, Quant, service, permission, dépense ou activation exercé/modifié.
- C2 reste `STOP / NON_EXECUTED`. Aucun corpus final, lot masqué ou refusé consulté ou rejoué. Aucun seuil ni critère produit modifié.

## Empreintes des artefacts de ce reçu

- `probe.py` SHA-256 : `b0bd7de3484137b0344377997512077760dd36cbde649388e0d652f9bf9a4236`
- `run.log` SHA-256 : `1c427cb26ab7e52126c29595a7e4117724a0f9deb8b48dc15aef5f1b3afdcbe9`
- `ti06-recheck.log` SHA-256 : `caceda0f224ca6824ce0b3dae9f0456519f9a6f18a399b5161fc0efa8191d715`
- `ti07-26-case-recheck.log` SHA-256 : `193cb90a79d733c60d60d201b4ca790401c3f99aadbc3d4721da70a4057748be`
