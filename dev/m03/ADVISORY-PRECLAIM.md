# M03 → M02 : projection de préclaim sans autorité

Cette interface ne touche pas à la file et ne démarre aucune tâche. Elle observe une réservation D04 **déjà inscrite** par le contrôleur DEV. Elle compare, dans **la même transaction de lecture**, le marqueur de réservation, la provenance, la génération, le nombre de tentatives et les deux STOP (global et projet). Un ordre ordinaire n'est pas réinterprété comme un ordre D04.

Le contrôleur fournit son `FixtureMission` vérifié et le SHA-256 du manifeste obtenu séparément. Le manifeste lie la demande à son propre `task_id`, `request_digest`, projet, commit, version, origine et marqueur de réservation. Il fixe le budget maximum de travail et la réserve de vérification en **unités d’observation**, pas en tokens ni en coût. La mesure d’observation du contrôleur doit tenir dans le budget total **moins** la réserve ; ces unités réservées ne deviennent jamais disponibles pour le conseil. Une mise en attente avec au moins une tentative antérieure n’est pas un préclaim initial. Un ancien rapport à comparer est désigné par `basis_task_id` et `basis_report_sha256` (tous deux présents ou tous deux absents) ; ce rattachement ne valide pas l’ancien rapport et ne remplace jamais l’identité de la demande courante.

```python
prior = project(store, fixture_order, manifest_bytes, expected_manifest_sha256=manifest_pin)
advice_input = for_m02(prior)  # exactement les quinze champs du contrat M02
# Le calcul M02 reste hors contrôle d'exécution.
fresh = project(store, fixture_order, manifest_bytes, expected_manifest_sha256=manifest_pin)
if same_controller_context(prior, fresh):
    # Comparer aussi l'avis, le rapport source et les choix M02.
    # Même conclusions de part et d'autre : conseil seulement, jamais un bail.
    pass
```

Le contrôle supplémentaire après calcul est nécessaire : **STOP → RESUME peut laisser les quinze champs identiques** si la tâche n’a jamais été prise. Le marqueur du snapshot M03 détecte tout événement intervenu depuis la première lecture et refuse la réutilisation, même si STOP a déjà été levé. Ce refus est volontairement conservateur. Un appel de modèle, un effet, une réservation et une reprise sont hors de portée de la projection. Un nouveau contrôleur (réouverture de la base, redémarrage ou restauration) reçoit aussi une identité éphémère différente. Même si la copie restaurée présente les mêmes quinze champs **et** le même nombre d’événements, un conseil de l’ancienne instance est refusé. Ne restaure pas cette identité et n’extrapole pas ce contrôle à une modification en place hors du contrôleur. Le contrôleur doit toujours refaire ses propres vérifications au moment d’une action ; un snapshot ne bloque pas la file.

```sh
python3 -B -m unittest -v tests.test_m03_advisory_preclaim
```

**7 tests réussis** sur le vrai Store DEV durci avec un dépôt fictif, dont STOP déclenché depuis une autre connexion, STOP→RESUME, réouverture de la même base sans événement supplémentaire, réserve correctement retranchée, tentative déjà entamée, budget non mesuré, origine incorrecte et tentative d’utiliser une admission ordinaire. Le code a produit une projection stable à quinze champs ; aucun dossier réel ni modèle n’a été exécuté et aucune autorisation n’a été accordée.
