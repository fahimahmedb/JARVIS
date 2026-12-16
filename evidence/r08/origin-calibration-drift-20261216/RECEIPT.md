# R08 — calibration des signaux du routeur par origine, budget gelé

Date : 2026-12-16  
Statut : `PASS_SCOPE_ORIGIN_CALIBRATION_DRIFT_SYNTHETIC_REPRODUCTION`  
Hypothèses : H0 stable `PASS` · H1 dérive minoritaire masquée par agrégation `PASS` · H2 invariance d'ordre `PASS`.

## Préenregistrement et séparation

Le plan a été commité **avant l'exécution** : `cd27a68be792e8cc2c16e2369a9ef9d06980535c`. Les documents `PRE_REGISTERED.md` et `PRE_REGISTERED.json` sont conservés sans modification. Ce test suit le repli prévu par le handoff Astra III après le constat D01 `NEEDS_NATIVE_QUALIFICATION` : `turn.review` ne démontre qu'un `LocalTransaction` de fixture ; aucune transaction native n'est attestée ou admise. D01 reste `PARK`, sans accès ni intégration.

Le lot est distinct du F01/C11 en cours dans un autre fil R08. Aucun doublon de ce travail n'a été exécuté.

## Sources et exécution

Snapshot : `44661d5efa3892cd41492a4eeab87c9da9242ea4`.

- `evaluation.py`, blob `12b8d1c297594f691a1350aa58c685b1d6af3fb7`, `calibration` lignes 195–230.
- `reasoning.py`, blob `01077c32daca298831cd6ad26a8d795e6fe630c6`, `fits` lignes 128–136 et `route` lignes 139–188.
- `strategy.py`, blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`, helpers `require/natural/label` lignes 8–19.

Chaque fragment est hashé SHA-256, vérifié avant `ast.parse`, compilation et exécution. Le témoin appelle les fonctions exactes ; aucun double pour `calibration`, `route` ou `fits`.

Commande réellement exécutée depuis le répertoire du témoin : `python -I -B -S witness.py`.  
CPython `3.13.5` · exit `0` · stderr vide.

## Résultat

Chaque fenêtre contient 1 000 cas : 900 A, 100 B. Les fenêtres DEV et STABLE servent de contrôles ; SHIFT fait dériver B seulement. Les 3 000 cas sont synthétiques : `origin_id` vaut A ou B et est réutilisé entre fenêtres ; chaque `case_id` est unique et disjoint entre fenêtres. Les seeds sont préenregistrés par origine/fenêtre. Une ambiguïté de formulation du préenregistrement est clarifiée dans `PRE_REGISTERED_ERRATUM.md`, sans changement du plan.

| Fenêtre | Origine | n | Brier | Risque à 0,7 | Couverture à 0,7 |
|---|---:|---:|---:|---:|---:|
| STABLE | Pool | 1 000 | 0,160 | 0,200 | 50 % |
| STABLE | A | 900 | 0,160 | 0,200 | 50 % |
| STABLE | B | 100 | 0,160 | 0,200 | 50 % |
| SHIFT | Pool | 1 000 | 0,178 | 0,230 | 50 % |
| SHIFT | A | 900 | 0,160 | 0,200 | 50 % |
| SHIFT | B | 100 | 0,340 | 0,500 | 50 % |

Dérive STABLE → SHIFT :
- B : Brier `+0,180`, risque à 0,7 `+0,300`.
- A : Brier `0,000`.
- Pool : Brier `+0,018`, risque `+0,030`.

**Interprétation bornée :** avec un mélange 90/10, le score agrégé bouge peu alors que l'origine minoritaire B passe à un Brier de 0,34 et un risque de 0,50 sur les cas routés. La stratification par origine révèle ce que le pool atténue.

## Routage et budget gelé

Politique préenregistrée : `benefit_floor=8` si `p>=0.7`, sinon `2`; `cost_ceiling=5`; `stage=exploration`; coût `EXPLORE=(1,1,1)` ; budget par fenêtre `(500,500,500)`. Le harness décrémente le budget après chaque décision `EXPLORE`.

Pour chacune des trois fenêtres : 500 `EXPLORE`, 500 `ABSTAIN`, 0 `BLOCK`, dépense `(500,500,500)`, reste `(0,0,0)`. Les 500 abstentions portent sur des cas `answerable=True` et correspondent au seuil gelé ; elles ne sont pas interprétées comme une dérive. Les décisions sont consultées mais aucune exploration réelle n'est exécutée. Le contrôle par permutation inverse l'ordre des lignes sans changer métriques, décisions par origine ni dépense. Les contrôles de garde retournent respectivement `STOP`, `BLOCK` et `NO_PROGRESS`.

## Décision et limites

- **Décision :** conserver la stratification par origine au niveau caller ; ne pas promouvoir une calibration agrégée comme preuve suffisante de fiabilité d'une origine minoritaire.
- `evaluation.calibration` ne reçoit pas `origin_id` : la partition est caller-side. `reasoning.route` ne reçoit pas non plus de champ d'origine ; il ne peut pas vérifier l'indépendance ou la provenance. L'identifiant de signature synthétique est fourni par le caller.
- Le mapping `p → benefit_floor` est un signal amont synthétique, pas une mesure du routeur JARVIS réel. Le budget global est simulé par le harness autour de `route`, qui ne maintient pas lui-même un solde global.
- Les origines A/B, les proportions et la dérive sont synthétiques ; aucune indépendance de sources réelles n'est démontrée. Aucun modèle, corpus externe, holdout réel/masqué, Oracle, Quant, projet réel, runtime, transaction native ou intégration produit.
- Aucun changement de source, de `main`, d'`ETAT.md`, de permission, de coût, de STOP ou d'activation. Aucun bénéfice économique ni qualification produit revendiqué.

M06 peut consommer ce reçu comme preuve synthétique bornée. Aucun correctif de source n'est demandé à R08 dans ce lot ; tout changement au routeur ou au contrat d'origine appartient au titulaire correspondant et à une revue distincte.

## Empreintes

- `witness.py` SHA-256 : `72791fcb19de9163c01cd15b93539ddb8da0df3de67e83e469901396a114d81b`.
- `witness.py.gz.b64` SHA-256 : `0e7d1a9d9ffdb384a7b24b6a350bd2a3e03a34976b64388e8791438ead385d18` ; payload décompressé : `374bb3c4deca0b9f9ebc22fd7cbc0efcdf4cc653106b0215fd36d2407093767f`.
- `terminal.log` SHA-256 : `25a4ddfa12f2eae96a942153e70ea4e2fb6580d7d3327a471cce182aa3d4a932`.
- `RESULTS.json` SHA-256 : `1cce53c72c75a959a6ac3a1131e218193e2e3718dbd144db06f125bb819a9e81`.
- `source-pins.json` SHA-256 : `5a3a874d7587c35ea8ad733549e111daab693571dfe731f94b2ae14962468554`.
