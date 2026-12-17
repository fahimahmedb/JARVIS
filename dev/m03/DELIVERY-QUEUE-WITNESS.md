# Témoin DEV : la remise survit à la file et au redémarrage

Ce témoin passe **un ticket synthétique expurgé** au vrai planificateur et au Store du dépôt. Le ticket ne contient que les empreintes d’une remise : la file ne reçoit ni document, ni citation, ni droit d’accès, ni demande de modèle. `DONE_VERIFIED` certifie les octets du ticket et seulement eux.

Deux bases temporaires isolent les cas :

1. **Tâche déjà prise au moment du STOP.** Sur le moteur DEV durci `140a8675c4dabe33fc54e55e479613f9bb9f902d`, elle est mise en quarantaine. Après redémarrage puis RESUME, aucune exécution ne repart et l’ancienne tentative ne peut toujours pas enregistrer un résultat. Le témoin strict a réussi. Le contre-test sur l’ancienne base de la branche remet au contraire cette tâche en attente ; le témoin maintient alors le STOP au lieu de la rejouer. Ce constat est la raison de ne pas confondre les deux versions.
2. **Tâche jamais prise au moment du STOP.** Après redémarrage, zéro exécution tant que STOP est actif. Après RESUME, une prise en charge, une preuve et une seule. Le redémarrage suivant ne rejoue rien. La restauration de la base reproduit la même preuve et le même identifiant de tâche.

Les trois tests sont passés sur chacun des deux moteurs. Reçus expurgés : [moteur durci](evidence/queue-witness-hardened.synthetic.json) et [ancien moteur](evidence/queue-witness-legacy.synthetic.json). La différence d’empreinte des témoins traduit la différence de comportement à l’arrêt, pas une différence de dossier ou de ticket.

## Reproduire sur la branche

```sh
python3 -B -m unittest -v dev.m03.test_delivery_queue_witness
python3 -B -m dev.m03.run_delivery_queue_witness \
  --delivery dev/m03/fixtures/historical-readback.synthetic.json \
  --expected-delivery-sha256 ce5cd449229cfce6b68440746b1ef39cd0d4a3607ee536a1eb0cf14210da60c7
```

Pour exiger la mise en quarantaine avec le moteur durci, placer dans une **copie DEV isolée** les huit fichiers `jarvis/{core,__main__,supervisor,daemon,memory,model,worker,pilot}.py` du commit `140a8675c4dabe33fc54e55e479613f9bb9f902d` et conserver les autres fichiers de cette branche. Lancer les mêmes tests avec `JARVIS_M03_REQUIRE_QUARANTINE=1` et le témoin avec `--require-ambiguous-quarantine`. Cette option doit échouer sur la base de la branche sans le moteur durci.

## Quelle preuve porte sur quoi ?

- **Dossier réel :** [preuve expurgée de la lecture manuelle](evidence/l06-manual-real-report.redacted.json), exécutée hors ligne sur sept blobs Git réels autorisés au commit `f4c015a`. Les identifiants Git et les SHA-256 des fichiers ont été vérifiés. `main` pointait vers le commit verrouillé lors des deux contrôles de constitution de la capture. Copie temporaire supprimée. Le code de lecture n’établit pas à lui seul la fraîcheur distante ou le sens métier.
- **Restitution et affichage :** [sortie synthétique exacte de M03](fixtures/historical-readback.synthetic.json) lue par [la vue DEV de M05](https://github.com/fahimahmedb/JARVIS/blob/e3ecbe43b141ab6a26106d57050f02d2d8818ecf/dev/m05/PREVIEW.md#relire-une-remise-documentaire-m03-sur-la-vue-mobile-dev). [M06](https://github.com/fahimahmedb/JARVIS/blob/962e09aad0de71be9ee3cdc90378013c7540f09a/dev/m06/run_dossier_readback_check.py) a vérifié indépendamment que deux demandes sur le même rapport ne partagent pas leur empreinte de remise, et que STOP refuse la restitution.
- **File :** uniquement le témoin fictif décrit plus haut. La lecture manuelle du vrai dossier n’a déclenché ni persistance, ni cartes sur corpus réel, ni file native, ni appel d’outil ou de modèle.

Aucun service n’est installé ou déployé. Ce lot ne qualifie ni la boucle d’outils Hermes ni une demande documentaire en production.
