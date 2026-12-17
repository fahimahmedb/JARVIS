# M05 + R07 · Un résultat non confirmé ne devient pas un écran vide

**Avant :** le composant R3 « état seul », même avec la correction de relecture, déclarait la source indisponible pour le code renvoyé par M03. **Après dans l’essai :** il affiche seulement la demande sélectionnée, son état brut `BLOCK` et « La relecture n’a pas confirmé le résultat de cette demande. Aucun document présenté, aucune reprise déduite. » Le statut ne prétend ni avoir lu un document, ni avoir un zéro, ni que tout s’est arrêté.

La [capture](r3-block-fixture.json) provient d’un seul passage du [candidat autonome M03 exact](https://github.com/fahimahmedb/JARVIS/blob/a52236482b2e79ab9a423cbcebd28e3cd0aa0b01/evidence/dot/m03-autonomy-20261217/README.md), indépendant de la [page de compte rendu antérieure](autonomy.html). Le premier dossier Intégration reste bloqué, sans reçu terminal. Le deuxième, distinct, produit un contrôle local relu. Le test ne conserve pour la remise que **le** document choisi de ce second dossier fictif. Il compare le retour à l’ancre conservée par le contrôleur après réouverture et vérifie que la lecture n’ajoute aucun événement. Aucun contenu n’est gardé ou réaffiché pour le dossier bloqué. Pas d’autre document, utilisateur ou projet adressé dans l’enveloppe.

## Résultat de la composition

- [Adaptateur DEV](r3_blocked.py) : exige le projet et la tâche choisis indépendamment, un enregistrement M03 de relecture inconnue, et une ligne réellement bloquée du Store avec les mêmes identifiants. Il retourne seulement une ligne brute et une indication d’absence de document. Il n’est ni lecteur du stockage ni contrôle d’accès ; le contrôleur conserve cette responsabilité.
- [Correctif de présentation](r3-block-reviewed.patch) : accepte cette indication **uniquement** pour une enveloppe sans document et la ligne de la tâche sélectionnée. Rejette l’ajout d’un flux, une tâche tierce, le mélange de lignes, une génération différente et un faux succès. Les états `UNKNOWN` de la vue ne sont pas promus. Aucun nouveau GET, endpoint, opération d’authentification ou contournement de STOP.
- [Journal](r3-block.log) : deux méthodes Git/SQLite, neuf variantes de liaison refusées dans l’adaptateur. Sur le harnais R3 : avant le correctif, indisponibilité générique ; après, blocage explicite sans ancien détail, 11 variantes de réponse refusées, retour au document indépendant exigeant un nouveau geste. Huit groupes de vérification « état seul » existants repassent. Trois GET et trois corps lus pour le scénario d’intégration simulé ; aucun accès réel.
- Le passage de l’adaptateur vers JSX est démontré sur capture **fictive et épinglée**, pas dans le renderer natif. Horodatages d’enveloppe et sentinelles simulés, comme les événements, les réponses, les hooks et le DOM du harnais. Les deux états de tâche proviennent du Store synthétique ; le chemin de lecture privé et la fraîcheur d’un résultat réel ne sont pas attestés.

## Remise reproductible

Dans une copie isolée du [candidat M03 au commit exact](https://github.com/fahimahmedb/JARVIS/tree/a52236482b2e79ab9a423cbcebd28e3cd0aa0b01), ajouter [dev/m05/r3_blocked.py](r3_blocked.py) au même chemin et [test_m05_r3_blocked.py](test_m05_r3_blocked.py) à la racine. [25 objets de source](r3-block-pins.json). Avec le wrapper Git/Python `essai` du [README](README.md), `essai -m unittest -v test_m05_r3_blocked`. `essai test_m05_r3_blocked.py --fixture` produit le même cas avec un nouvel identifiant de tentative et un nouvel avis. Ne pas substituer cette capture variable au [cas figé](r3-block-fixture.json) du test épinglé.

Pour le harnais, utiliser les fichiers locaux exacts : [overlay R3](https://github.com/fahimahmedb/JARVIS/blob/5e52ea2e7686931e79387cba057901ba9ac86a31/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/overlay-input.patch), [diff état seul](https://github.com/fahimahmedb/JARVIS/blob/9685e7946727abdf57d4bdf087a078af5ee32f42/evidence/dot/m05-render-continuation-20261217/status-only-proposal.patch.txt), [harnais état seul](https://github.com/fahimahmedb/JARVIS/blob/9685e7946727abdf57d4bdf087a078af5ee32f42/evidence/dot/m05-render-continuation-20261217/status-only-witness.mjs), [fixture du harnais](https://github.com/fahimahmedb/JARVIS/blob/9685e7946727abdf57d4bdf087a078af5ee32f42/evidence/dot/m05-render-continuation-20261217/status-only-fixture.json), [diff de relecture](r3-refresh.patch), [diff du motif de revue inconnue](r3-block-reviewed.patch). Le [rejeu](replay_r3_block.py) vérifie leurs SHA-256 avant la compilation Babel locale. Les trois diffs complets, appliqués dans la copie jetable, ont aussi produit les quatre fichiers aux empreintes attendues.

```sh
for phase in BEFORE AFTER HISTORICAL_AFTER; do
  python3 -ISB replay_r3_block.py "$phase" "$OVERLAY_R3" "$ETAT_SEUL_PATCH" \
    "$ETAT_SEUL_HARNAIS" "$ETAT_SEUL_FIXTURE" r3-refresh.patch r3-block-reviewed.patch \
    < r3-block-fixture.json || exit
done
```

**Premier seuil restant :** reçu d’un renderer produit et admis pour cet assemblage puis test de lecture authentifiée, rejet des réponses révoquées et recette iPhone. Aucune activation, fusion ou installation par cette livraison.
