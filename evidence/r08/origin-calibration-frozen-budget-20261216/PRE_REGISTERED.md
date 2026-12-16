# R08 — origine et dérive du gate de bénéfice net à budget gelé

Date : 2026-12-16  
Statut : PRÉ-ENREGISTRÉ AVANT EXÉCUTION — lot DEV synthétique, evidence-only.  
Branche support : `support/r08-origin-calibration-frozen-budget-20261216`.  
Base de code : `research/astra-intelligence-phase3` @ `44661d5efa3892cd41492a4eeab87c9da9242ea4`.

## Motif et non-duplication

Le handoff Astra III demande de confronter les signaux du routeur à des données d'origines distinctes et d'observer la dérive à budget gelé lorsque D01 natif n'est pas admissible. D01 reste `NEEDS_NATIVE_QUALIFICATION` ; PR23/M02 conserve une consommation simulée, pas une primitive native admise.

Ce lot prolonge E03/D04 sans rejouer ses 256 cas de calibration et 256 cas de transfert : il isole une variable absente du contrat de preuve, l'origine des parents de calibration. Il ne rejoue pas le contrôle `team.corroborate` déjà testé sur 2 401 graphes ; il cible spécifiquement `team.Evidence.rows` consommé par `astra2.reasoning.effort`. B/E, F29 et les reçus R08 antérieurs ne sont pas rejoués.

## Sources primaires gelées

- Astra III branche : `research/astra-intelligence-phase3` @ `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- `astra3/team.py` : blob `e473156d8d909c3ccc307eb9da928b2ab7ab143e` ; `Evidence` lignes 10–18, `choose` lignes 27–84, `corroborate` lignes 88+.
- `astra2/reasoning.py` : blob `01077c32daca298831cd6ad26a8d795e6fe630c6` ; `fits` lignes 128–136, `effort` lignes 224–285.
- `astra2/strategy.py` : blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e` ; `require` lignes 8–10, `label` lignes 17–18.
- `astra3/direction.py` : blob `61d6eabbecff8162b8d200904ca722630c398f1a` ; `delayed` est post-hoc descriptif et reçoit aussi un booléen `independent`.
- `LEARNING.md` : blob `b5f3148e1ada840e91f304f68c9958d967e27c85` ; E03/D04 déjà exécuté, 256 calibration + 256 transfert, sans origine dans les observations.
- `README.md` : blob `c3cfa86c5ea69a28a3b3d7f060290bf3ba80ad2d` ; `corroborate` a déjà un contrôle d'origines disjointes.

## Hypothèses falsifiables

- H0 : le gate `effort` refuse une preuve de 256 parents si les 256 labels proviennent d'une seule origine, même lorsque les labels de parents sont uniques et que le booléen `independent=True` est fourni.
- H1 : le gate accepte la preuve, car son tuple d'observation ne contient pas `origin_id`, ne reçoit pas de graphe de provenance et ne contrôle que l'unicité des labels `parent` ainsi que les booléens `independent` et `frozen`.

Hypothèse secondaire : un agrégat de 256 observations peut rester `CONSIDER` alors qu'une origine représentée dans cet agrégat a un bénéfice net négatif et serait `KEEP_BASELINE` évaluée séparément.

## Matrice fixe et budget

Nombre total d'observations : 256 dans chaque bras. Même cible, stratum, seuil, alpha et enveloppe :
- `target = "team-policy"`, `signature = "heldout"` ;
- `minimum_net = 0.01`, `alpha = 0.05` ;
- `remaining = (100, 100, 100)`, `reserve = (10, 10, 10)`, `cap = (50, 50, 50)` ;
- `independent = True`, `frozen = True`.

Bras A — quatre origines, 64 parents uniques par origine. Trois origines ont un bénéfice net `+0.5` par observation ; la quatrième a `−0.5`. Moyenne poolée `+0.25`.

Bras B — une seule origine, 256 parents uniques, bénéfice net `+0.25` par observation. Même budget, même nombre de lignes et même moyenne poolée que A.

Diagnostic préspécifié : exécuter le même gate séparément sur chacun des quatre groupes de 64 du bras A, sans changer l'enveloppe, pour rendre visible l'origine adverse. Ce diagnostic ne remplace pas le résultat poolé.

## Mesure et critères de décision

Exécuter le corps exact de `effort` et les helpers exacts `fits`, `require`, `label` extraits des blobs gelés, dans un harnais isolé sans import du produit. Vérifier également les champs de `Evidence` et le site d'appel de `team.choose`.

H1 est retenue si A poolé et B mono-origine produisent le même statut, le même `n` et la même borne basse, et si A contient au moins une origine `KEEP_BASELINE` alors que le pool reste `CONSIDER`. Mesurer `n`, moyenne nette, borne basse, statut, nombre d'origines, budget exact et dispersion entre origines.

Aucune probabilité prédite n'existe dans ce primitive : la mesure est une dérive du bénéfice net / gate, pas une calibration probabiliste Brier/ECE. Aucune conclusion de transfert réel, d'indépendance réelle ou de productivité.

## Contre-exemple et correction minimale envisagés

Contre-exemple matériel : 256 labels de parent uniques provenant d'une seule origine, passés avec `independent=True`, sont indiscernables pour `effort` de 256 parents réellement indépendants. Une origine défavorable peut aussi être masquée par l'agrégat.

Correction à soumettre au titulaire, sans modifier Astra ici : chaque ligne de preuve doit porter un `origin_id`/`lineage_ref` vérifié par le contrôleur ; l'admission doit exiger des origines disjointes selon un minimum préspécifié et rapporter les bornes par origine ou une borne conservatrice sur le pire groupe. Origine absente ou inconnue = `UNKNOWN`, pas `CONSIDER`. Le contrôle `corroborate` existant reste réutilisé ; pas de second registre.

## Limites, sécurité et exécution

Harnais isolé, données artificielles, aucune inférence, aucun modèle, aucun réseau, aucun accès hôte, aucun corpus réel/masqué, aucun projet réel, aucun coût, aucun changement de code Astra, aucune activation et aucune modification de `main`/`ETAT.md`. `execution_authorized=False` demeure.

Commande prévue : `python3 -I -B -S origin_calibration_probe.py`. Un seul lancement après commit du plan et du script. Ne pas rejouer en cas d'incertitude d'effet ; consigner `UNKNOWN` si la preuve de sortie manque. R08 ne s'auto-approuve pas ; M02/M03/M06 restent propriétaires du contrat et de l'intégration.
