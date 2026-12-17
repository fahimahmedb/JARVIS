# Mise à niveau du Store : ne pas rejouer le travail arrêté par l’ancien moteur

L’ancien Store pouvait laisser une tâche déjà prise en charge en `PENDING / STOP_REVOKED`. Le nouveau statut signifie que le résultat précédent est inconnu, pas qu’il faut retenter la tâche. Au RESUME, ou à la première prise de travail si RESUME avait déjà eu lieu dans l’ancien système, le Store place donc cette tâche en `BLOCK / STOP_EFFECT_OUTCOME_UNKNOWN`, avant sélection ou mise en attente de capacité. Le journal conserve la cause héritée. Il n’efface ni la tâche ni son historique.

- Une lecture, l’ouverture du Store ou sa sauvegarde ne transforme rien.
- La portée d’un RESUME projet ou d’un worker limité reste limitée ; la file continue à traiter les tâches qui n’avaient pas été prises.
- L’ancien bail est refusé. Cette quarantaine n’est pas levée par RESUME ou par le rétablissement de la capacité.
- Pour toute migration : arrêter tous les anciens workers, conserver l’original, vérifier une copie dans un environnement isolé. Si le marqueur `STOP_REVOKED` a été effacé ou si un ancien worker a déjà rejoué l’effet, cette correction ne le détecte pas automatiquement et n’annule rien. Un examen d’historique est alors nécessaire. Aucune base réelle n’a été modifiée.

## Recette DEV

```sh
python3 -B -m unittest -v tests.test_legacy_stop_upgrade tests.test_core tests.test_daemon tests.test_supervisor
```

Pour inclure le test de bout en bout avec **l’ancien moteur exact**, définir `JARVIS_M03_TEST_LEGACY_CORE` vers la copie locale de `jarvis/core.py` du commit `1522bd2b055469c90395b4f1723b6ea2e8894d07` (blob Git `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`). Le test refuse un fichier différent. Ce module n'est chargé que pour créer une **base fictive temporaire** dans un processus isolé.

**66 tests réussis, avec le test de l’ancien moteur activé.** La vraie opération de STOP de cet ancien moteur a créé la ligne ambiguë. La correction a été exécutée sur une copie : aucun nouveau reçu pour cette ligne, un seul reçu pour la tâche intacte et aucun changement de l’original. Les autres cas couvrent notamment une base déjà reprise, la portée projet, la capacité absente, la restauration et l’expiration normale sans STOP.

Le [diagnostic de M01](https://github.com/fahimahmedb/JARVIS/blob/329e5835973a37a8d26ab051c3a3f6ce87fc4f0b/dev/m01/legacy-stop-snapshot-dev-receipt.json) explique le défaut avant correction. Rien n'est déployé.
