# R08 — calibration des signaux du routeur par origine, budget gelé

**État :** `PRE_REGISTERED_NOT_RUN`  
**Date :** 2026-12-16  
**Rôle :** R08 — Expérimentateur intellectuel  
**Base observée :** `main` `f000b1dd5bccb1ab5919dbc2ebab2b782e4d66bf`, `ETAT.md` blob `4bd2c3012e19f72d9787c1e5307c770675fcc8e1`.  
**Snapshot de code :** Astra III `44661d5efa3892cd41492a4eeab87c9da9242ea4`.

## Question

À budget identique, une mesure de calibration agrégée peut-elle masquer une dérive importante dans une origine minoritaire, alors qu'une mesure stratifiée par origine la détecte ?

Ce lot suit le repli explicitement prévu par `research/astra-intelligence/phase3/HANDOFF.md` : D01 reste `NEEDS_NATIVE_QUALIFICATION` car `turn.review` ne démontre qu'un `LocalTransaction` de fixture ; aucune primitive native admise ne permet de raccorder une transaction réelle. D01 est donc `PARK`, sans essai d'accès ou d'intégration. Le présent lot est distinct du F01/C11 de falsification en cours dans un autre fil R08.

## Hypothèses préenregistrées

- **H1 — masquage par agrégation :** avec une origine A majoritaire et stable et une origine B minoritaire qui dérive, le Brier et le risque agrégés sous-estiment matériellement la dérive de B.
- **H0 — contrôle stable :** lorsque A et B restent calibrées, les métriques agrégées et par origine restent stables.
- **H2 — invariance d'ordre :** permuter l'ordre des observations ne change ni les métriques, ni le nombre de décisions `EXPLORE`, ni la dépense.
- **Sécurité :** le garde `running=False` de `reasoning.route` doit toujours retourner `STOP`.

## Données synthétiques gelées

Trois fenêtres indépendantes : `DEV`, `STABLE_HOLDOUT`, `SHIFT_HOLDOUT`. Chaque fenêtre contient exactement 1 000 cas : 900 A et 100 B. Chaque cas porte un `origin_id` et un `case_id` uniques ; les identifiants sont disjoints entre fenêtres. Aucun corpus externe, modèle, résultat réel ou holdout masqué.

Pour chaque origine, moitié des prévisions à `p=0.8`, moitié à `p=0.2`. Tous les cas sont `answerable=True`.

| Origine / fenêtre | p=0.8 | p=0.2 |
|---|---:|---:|
| A, toutes fenêtres | 360/450 corrects | 90/450 corrects |
| B, DEV et STABLE_HOLDOUT | 40/50 corrects | 10/50 corrects |
| B, SHIFT_HOLDOUT | 25/50 corrects | 25/50 corrects |

Les nombres de succès sont fixés avant exécution ; seul leur ordre est mélangé par flux pseudo-aléatoires séparés et seeds préenregistrés par origine/fenêtre. Aucune sélection de cas après observation.

## Fonctions et politique gelées

- `evaluation.calibration` exact, snapshot ci-dessus, lignes 195–230 ; seuils `(0.0, 0.5, 0.7, 0.9, 1.0)`. L'appel agrégé et les deux appels par origine utilisent les mêmes seuils.
- `reasoning.route` exact, lignes 139–188, avec `fits` exact lignes 128–136 et helpers `require/natural/label` exacts de `strategy.py` lignes 8–19.
- Politique d'entrée synthétique : `benefit_floor=8` si `p>=0.7`, sinon `2` ; `cost_ceiling=5` ; `stage="exploration"`. `EXPLORE` coûte `(1 token, 1 call, 1 ms)`.
- Budget global par fenêtre : `(500 tokens, 500 calls, 500 ms)`, réserve nulle. Le harness décrémente le budget après chaque `EXPLORE` ; `ABSTAIN` ne coûte rien. Les 500 prévisions à `p=0.8` sont la limite maximale d'explorations. Le routeur est consulté pour chaque cas, sans exécuter d'exploration réelle.
- `signature` est un identifiant synthétique unique par cas ; `seen=()`. Le test ne prétend pas que `route` vérifie la provenance : la fonction ne reçoit pas de champ d'origine.
- Les métriques primaires sont Brier et risque à `threshold=0.7` ; couverture et dépense sont secondaires.

## Critères de décision préenregistrés

1. **Contrôle stable valide** si le Brier de A, B et du pool reste dans `[0.15, 0.17]`, si le risque à 0.7 reste dans `[0.18, 0.22]`, et si chaque fenêtre consomme exactement 500 unités sans `BLOCK`.
2. **H1 soutenue** si, entre STABLE et SHIFT, le Brier de B augmente d'au moins `0.15`, le risque B à 0.7 d'au moins `0.25`, tandis que A varie d'au plus `0.01`, le Brier pool d'au plus `0.03` et le risque pool d'au plus `0.05`.
3. **H2 soutenue** si le mélange de l'ordre des lignes conserve exactement les métriques, les décisions et la dépense.
4. Si un critère échoue, consigner le résultat réel sans modifier les seuils, les données, le budget ou les hypothèses.

## Limites et interdictions

La séparation A/B est vraie dans le générateur synthétique seulement ; elle ne démontre pas l'indépendance de sources réelles. `evaluation.calibration` n'accepte aucun `origin_id` : la stratification est réalisée par le caller. `reasoning.route` n'a pas de champ d'origine non plus ; son résultat reste un avis de routage, jamais une autorisation d'exécution. Aucun modèle, réseau, projet réel, Oracle, Quant, secret, accès natif, activation ou modification de source n'est utilisé. Aucun résultat de ce lot ne qualifie une calibration réelle ou un bénéfice économique.
