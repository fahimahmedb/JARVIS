# M02 — composition TI02 sur fonctions source complètes (16 décembre 2026)

**Verdict :** `PASS_SCOPE_M02_TI02_FULL_SOURCE_COMPOSITION_REPRODUCTION` / `FINDING_TI02_SOURCE_FALSE_PASS_BOOLEAN_BUDGET_CONFIRMED` / `PASS_SCOPE_COMPOSED_PREFLIGHT_FAIL_CLOSED` / `PASS_SCOPE_FULL_SOURCE_INVARIANTS_PRESERVED` / `PARK_PRODUCT_SOURCE_INTEGRATION` / `UNKNOWN_REAL_LEDGER_COST`.

## Sujet et sources exactes

- Base `main` à la création de cette branche evidence-only : `156b996879652f39193513b4ddfe17be36a52e8d`.
- Contrat TI02 synthétique : branche `m02/ti02-full-cost-ledger-contract-20261216`, HEAD `e9fa950ed6deedc376162b08376468345c5f4ff1`, fichier `challenge.py`, blob `5747a1a26a902e3fed55b94579002261f622943b`.
- Candidat préflight composé : branche `m02/ti02-composed-quality-cost-preflight-20261216`, HEAD `e7424cacd3715e98a570dcb8234a8b9e4aacae44`, fichier `challenge.py`, blob `2a46bc6b5e02643d4c547b8aef65751cb0abf2f4`.
- Revue distincte du candidat : branche `m02/ti02-preflight-distinct-source-review-20261216`, HEAD `d2056a661dcd4a1f2e21a6fbbc55195212922647`, reçu blob `d99cb534bd7ac90ed48fb85eb226bbab438a87bb`.
- Contre-épreuve résiduelle verdict : branche `m02/ti02-quality-verdict-shape-residual-challenge-20261216`, HEAD `b16e8032ac95016d185c083148513969c0cc9551`, reçu blob `126995ab7358f75b67ff402bcc54c65d516d19a1`.

Les corps complets de `make_run`, `check_run` et `check_pair` ont été copiés depuis le blob source exact ci-dessus ; le module complet n'a pas été importé byte-identiquement. Le préflight `composed_preflight` est recopié depuis le blob exact du candidat. Le test compose ce préflight avec le `check_pair` source complet, au lieu des deux fragments réduits du premier probe.

## Exécution réellement effectuée

- Environnement : CPython 3.13.5, Linux 6.18.64 x86_64.
- Commande : `python -I -S -B ti02_full_source_composition.py`.
- Résultat : exit 0, **25/25 assertions PASS**, stderr vide.
- Script : SHA-256 `62851092d307d79f8a2ca73f8050b9cc8b59c9d93268ffb22af3d6f34f0fc2fd`.
- Copie des fonctions source : SHA-256 `a08fc34a0cfa23d3ce98b2966e5213eba3245b500a95cef6f132ac3995f947b3`.
- Journal : SHA-256 `c52182b031156945957aebbe7fc27af3f2647e1b89b2e0569ffea1b476b60fb4`.

## Résultats discriminants

1. **Faux PASS source confirmé :** avec `budget.external_cost_eur = False`, le `check_pair` source complet retourne `PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM`, car `False == 0.0` et le test source ne vérifie pas le type de ce champ. Le préflight composé retourne `UNKNOWN_BUDGET_CAP`.
2. **Qualité malformée :** `verdict` ou `oracle_kind` sous forme de liste/dictionnaire fait lever `TypeError` au source complet ; le préflight retourne `UNKNOWN_INDEPENDENT_QUALITY_ORACLE`.
3. **Délégation au contrôleur complet préservée :** hash de reçu invalide, incohérence arithmétique, budget inégal, identité non appariée, composant absent, coût composant négatif, score compensatoire, composant non tenté avec coût, réseau interdit et forme de paire invalide gardent leurs dispositions source attendues.
4. Le coût externe numérique non nul conserve `BLOCK_NONZERO_EXTERNAL_COST`; NaN, infini, absence, texte et booléens sont refusés en `UNKNOWN_BUDGET_CAP`.

## Décision et limites

- Le témoin confirme que le préflight composé traite deux défauts du contrôleur synthétique et délègue ensuite au `check_pair` complet sans neutraliser les contrôles vérifiés.
- Il ne constitue pas un patch produit, une intégration, une admission runtime, une preuve de coût réel ou une qualification de méthode.
- `PARK_PRODUCT_SOURCE_INTEGRATION` : aucune source produit, branche candidate, PR ou `main` modifié ; aucune fusion ni adoption.
- Aucun modèle, Hermes/Qwen runtime, endpoint, réseau, Oracle, Quant, ledger réel, corpus final/holdout, projet réel, permission, service, seuil, coût, activation, C2 ou lot masqué/refusé exercé. **C2 reste STOP / NON_EXECUTED.**
- Aucun reviewer distinct ni APPROVE formel revendiqué.

**Prochain geste :** consigner cette preuve au canon M02 ; toute proposition de raccord au contrôleur réel reste un lot distinct, sans levée de STOP ni admission implicite.
