# M02 — revue distincte du préflight composé TI02 qualité/coût

Date : 16 décembre 2026
Verdict : PASS_SCOPE_TI02_BUDGET_AND_QUALITY_PREFLIGHT / FINDING_TI02_TEST_HARNESS_IS_REDUCED_SOURCE_FRAGMENT / PARK_FULL_SOURCE_INTEGRATION

## Sujet et identités

Revue du candidat evidence-only qui compose le préflight coût et les contrôles de forme qualité. Aucun patch source ni changement de seuil.

- Main courant à la revue : `23c222c0f35469c5dc1853d95865d6403aeaaad7`.
- Candidat : branche `m02/ti02-composed-quality-cost-preflight-20261216`, HEAD `e7424cacd3715e98a570dcb8234a8b9e4aacae44`.
- Comparaison au main courant : 3 commits ahead / 6 behind, merge-base `6f1d6b37be4363049512345cc4faa652f3cef834`. Evidence-only, non fusionnée.
- Probe : blob `2a46bc6b5e02643d4c547b8aef65751cb0abf2f4`, SHA-256 `af0669981029a48e8dd508f09a07c6856767d012a8c83986300095933488fd6d`.
- Journal : blob `ecf5ac6e6cedda23d4829ffa37d9494e7ff7be42`, SHA-256 `ec65a312d6ab0926900689a0c223e2a18e09ca71b2cd97a2d7c0994e47c51213`.
- Reçu candidat : blob `796b3dcd13845e21f719aadbb7250640ab483475`.
- Source TI02 complète : branche `m02/ti02-full-cost-ledger-contract-20261216`, HEAD `e9fa950ed6deedc376162b08376468345c5f4ff1`, `challenge.py` blob `5747a1a26a902e3fed55b94579002261f622943b`.

## Revue du préflight

Le préflight composé est correctement strict sur `budget.external_cost_eur` : type exact int/float (bool exclu), valeur finie, zéro ; non-zéro conserve BLOCK, et valeurs absentes/mal typées/non finies deviennent UNKNOWN. Il vérifie aussi le type de `quality`, puis le type chaîne de `verdict` et `oracle_kind` avant l'appartenance aux vocabulaires.

Les contre-exemples source déjà consignés sont confirmés par lecture du prédicat complet :
- `budget.external_cost_eur=False` passe le test source `!= 0.0`, car `False == 0.0` ; le préflight composé retourne UNKNOWN_BUDGET_CAP.
- `verdict` ou `oracle_kind` non hashable peut provoquer TypeError dans le test source d'appartenance ; le préflight retourne UNKNOWN_INDEPENDENT_QUALITY_ORACLE.

## Finding de portée du harnais

Le script candidat ne copie pas les fonctions source complètes :
- `source_check_run` est un fragment de 11 lignes ; le `check_run` source comporte 45 lignes et vérifie aussi fallback/network, identités et hashes, composants, total, budgets, arithmétique et scores compensatoires.
- `source_check_pair` est un fragment de 7 lignes ; le `check_pair` source vérifie également conditions, stratégie, identité appariée et budgets égaux.
- Comparaison des blocs après renommage : `source_check_run` ≠ `check_run` et `source_check_pair` ≠ `check_pair`.

Le reçu indique bien que seuls deux fragments sont exercés et que le module complet n'est pas chargé byte-identiquement. Le résultat 20/20 est donc valide pour le préflight et ces fragments, mais ne constitue pas une qualification de l'intégration au contrôleur TI02 complet.

### Contre-exemple de portée vérifié

Une exécution locale des corps exacts des deux fragments présents dans le blob candidat montre :
- `total.external_cost_eur=False` : le fragment simplifié retourne PASS (égalité bool/int/float) ;
- `total` absent : le fragment simplifié lève KeyError ;
- `total=None` : le fragment simplifié lève TypeError.

Correction de précision : ce n'est pas un défaut du contrôleur TI02 complet. La source complète valide `total` et `budget` comme dictionnaires, puis exige pour `total.external_cost_eur` un type exact int/float, fini et non négatif ; elle retourne UNKNOWN_TOTAL_OR_BUDGET ou UNKNOWN_TOTAL_MEASURE pour ces formes. Le finding porte sur la fidélité/intégration du harnais réduit, pas sur un faux PASS du contrôleur complet.

## Preuves d'exécution relues

- Le journal rapporte CPython 3.13.5, 20/20 tests PASS, exit 0.
- Les tests couvrent les deux côtés baseline/candidate, coût booléen, absent, texte, NaN, infini, coûts non nuls, verdict/oracle non hashables, vocabulaires nominaux et paire invalide.
- Une erreur de warmup du composant spreadsheet apparaît sur stderr ; le processus du script a néanmoins retourné exit 0 et les 20 tests sont PASS. Cette erreur n'est pas un résultat de test.
- Le journal est relu au blob exact ; aucune suite n'a été rejouée par ce reviewer. Le probe local ci-dessus est une vérification ciblée des fragments, pas une exécution du module complet.

## Décision et prochaine action

- PASS scoped du préflight coût/qualité pour les fragments testés.
- Finding confirmé : le harnais n'exerce pas le `check_run`/`check_pair` complets ; ne pas assimiler 20/20 à une intégration source.
- PARK de l'intégration au contrôleur complet et de toute qualification d'un ledger réel.
- Prochain geste : réconcilier la branche au main courant, puis modifier le probe pour charger/vérifier le blob source exact ou recopier fidèlement les fonctions complètes ; ajouter les cas budget False, total False, total absent/null, composants manquants, arithmétique, stratégie et identité appariée. Revue distincte ensuite.
- Aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, ledger/coût réel, corpus final, holdout, Oracle, Quant, projet réel, permission, service, seuil, coût, activation ou C2 exercé. C2 reste STOP / NON_EXECUTED.
- Aucun source TI02, candidat, main ou ETAT.md modifié.

Revue menée dans un fil M02 distinct. Ce reçu n'est pas une review GitHub formelle ni un APPROVE ; l'identité GitHub du commit reste celle du compte connecté et ne prouve pas à elle seule une indépendance humaine.
