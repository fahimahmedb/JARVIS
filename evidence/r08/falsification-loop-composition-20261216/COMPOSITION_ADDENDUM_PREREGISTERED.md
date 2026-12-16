# F01/C11 — addendum de composition après revue M06

**Statut :** `POST_REVIEW_ADDENDUM_PREREGISTERED_NOT_RUN`  
**Date :** 2026-12-16  
**Rôle :** R08 — Expérimentateur intellectuel  
**Base du lot existant :** `support/r08-falsification-loop-20261216@248e699f4486f89b4c6bd152b27617f813a536cb`  
**Main observé lors de la préparation :** `96195db35b1f5fdc9ee4fe76880913005af80ae5`  
**ETAT observé :** blob `f0d1c65e8bea6f7b142221b2251c470be22cd315`  
**Snapshot Astra :** `research/astra-intelligence-phase3@44661d5efa3892cd41492a4eeab87c9da9242ea4`.

## Nature de cet addendum

Réponse strictement au finding M06 #7755410987 : le témoin précédent appelait `discriminate`, `predict` et `falsifiers` séparément, mais le dictionnaire de prédictions donné à `falsifiers` était statique. Le nouveau témoin doit démontrer le lien de données `discriminate → selected design → predict → falsifiers`.

Cet addendum ne réécrit pas et ne modifie pas les critères du fichier original `PRE_REGISTERED.md`. Il ne transforme pas le terminal original en exécution confirmatoire : M06 #7755491589 a classé sa chronologie de pré-enregistrement `UNKNOWN`, car protocole, témoin et terminal sont arrivés dans le même changeset. Le présent lot est une réparation de composition post-revue, sur les mêmes fixtures synthétiques, et non une réplication indépendante ni une preuve de causalité réelle.

## Protocole gelé avant exécution

1. Vérifier les sources avant import : `science.py` blob Git `71a281f1179d338ce9fe873266b0b865b94824fa`; `strategy.pyfrag` blob Git `5b8fd8454c705130a9d716ef2e475f1df8c935d5`.
2. Appeler la fonction exacte `science.discriminate(models, observed, experiments, budget)`. Le témoin doit lire le nom du design depuis `result["designs"]`, ne pas coder `queue_cut` comme choix d'exécution.
3. Pour chaque modèle compatible, prendre l'intervention et la variable de lecture depuis `experiments[selected_design]`, appeler `science.predict`, puis construire les prédictions de `science.falsifiers` à partir de ces sorties. Les clés transmises à `falsifiers` doivent identifier le design réellement sélectionné.
4. Fournir l'issue primaire depuis l'oracle synthétique indépendant du témoin, jamais depuis `science.predict`. Pour les deux vérités préenregistrées (médiation et cause commune), un modèle doit être contredit et l'autre ne doit pas l'être.
5. Calculer aussi le placebo négatif depuis l'intervention placebo préenregistrée, avec `science.predict`, et transmettre cette prédiction dynamique à `science.falsifiers`. Une contradiction du placebo déclenche un veto agrégé explicite : `status="VETO"`, aucun survivant, même si le diagnostic primaire favorise un modèle.
6. Une issue primaire absente/non booléenne reste `UNKNOWN` pour les deux modèles et ne constitue jamais une confirmation.
7. Si le placebo est le seul design candidat, `discriminate` ne sélectionne aucun design : retourner `NO_WINNER`, sans fabriquer de prédiction primaire ni choisir arbitrairement.
8. Un baseline incompatible reste `MODEL_MISS`; budget nul signifie aucun design. Toutes les branches retournent `execution_authorized=False`.

## Cas de test fixés

- Médiation vraie : queue-cut prédit `False`, placebo `True`; seul le modèle cause commune est contredit.
- Cause commune vraie : queue-cut prédit `True`, placebo `True`; seul le modèle médiateur est contredit.
- Issue primaire inconnue : les deux modèles conservent la clé primaire dans `unknown`.
- Placebo négatif échoué : les deux modèles sont contredits par le placebo et le veto agrégé prévaut.
- Placebo seul : aucun design discriminant et `NO_WINNER`.
- Baseline incompatible : `MODEL_MISS`.
- Budget nul : aucun design.
- Non-autorité : `execution_authorized=False` dans chaque sortie.

L'oracle synthétique est codé séparément et n'appelle aucune fonction de science. Les sorties de `predict` sont uniquement celles des hypothèses épinglées ; elles ne sont jamais présentées comme observation vraie.

## Limites

Données et équations synthétiques inchangées ; aucune observation réelle, aucun holdout masqué, modèle, réseau, runtime, Oracle, Quant, projet réel, permission, dépense, activation ou modification source. L'oracle et le témoin restent de même auteur ; revue distincte nécessaire. Le résultat ne prouvera ni causalité réelle, ni qualité de modèle, ni gain F29, ni N4/N5, ni adoption.
